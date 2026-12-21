"""Escalate grounded semantic risks and spot-check lower-risk drafts."""
from __future__ import annotations

from collections import Counter, defaultdict
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint

# Check the source too. A dropped negation may have left no trace in the draft.
_SIGNAL = re.compile(
    r"\b(?:not|no|never|neither|nor|without|unless|except\w*|only if|according to|claims?|argues?|"
    r"contradic\w*|disput\w*|attribut\w*|uncertain\w*|implies|infer\w*|might|"
    r"propos\w*|reject\w*|oppos\w*|disagree\w*|denies|denied|argued|suggest\w*|hypothe\w*|"
    r"whereas|while|rather than|can still|could still|even though|provided that|"
    r"rebutj\w*|nega\w*|s.opos\w*|plante\w*|mentre que|hipòtes\w*|malgrat|"
    r"propon\w*|rechaz\w*|niega\w*|se opone|mientras que|hipótes\w*|a pesar de|"
    r"rejett?\w*|refus\w*|conteste\w*|alors que|hypothè\w*|malgré|"
    r"mai|ni|sense|llevat|tret que|només si|segons|afirma\w*|sosté|atribueix\w*|"
    r"nunca|sin|salvo|a menos que|según|sostiene|atribu\w*|incert\w*|excep\w*|"
    r"pas|jamais|sans|sauf|selon|affirme\w*|soutient)\b|n['’]t\b", re.IGNORECASE,
)


def high_risk(text: str, note: dict[str, object]) -> bool:
    evidence = note.get("citations", note.get("quotes"))
    return (not isinstance(evidence, list) or len(evidence) != 1
            or bool(_SIGNAL.search(text) or _SIGNAL.search(f"{note.get('title', '')} {note.get('body_md', '')}")))


def missing_limits(text: str, notes: list[dict[str, object]]) -> bool:
    from backend.domains.llm_wiki.claim_alignment import CONDITION, conditional_frames, semantic_conflict
    from backend.domains.llm_wiki.quantity_checks import _NUMBER, _DATE, _WRITTEN_DATE

    def limits(value: str) -> Counter[str]:
        found = Counter(m[0].casefold() for regex in (CONDITION, _DATE, _WRITTEN_DATE)
                        for m in regex.finditer(value))
        found.update(" ".join(m[0].split()) for m in _NUMBER.finditer(value) if m[2] or notes)
        return found

    from backend.domains.llm_wiki.measurement_guard import same_measurement, math_conflict

    bodies = [str(n.get("body_md", "")) for n in notes]
    if len(bodies) == 1 and same_measurement(bodies[0], text):
        return False
    if any(semantic_conflict(body, [text]) or math_conflict(body, [text]) for body in bodies):
        return True
    expected = limits(text)
    if not expected:
        return False
    prose = " ".join(bodies)
    if not expected <= limits(prose):
        return True
    if not CONDITION.search(text):
        return False
    frames = conditional_frames(text)
    return not (frames <= conditional_frames(prose) or frames <= conditional_frames("\n".join(bodies)))


def classify(chunks: list[dict[str, object]], plans: dict[str, Any]) -> tuple[set[str], set[str]]:
    from backend.domains.llm_wiki.review_selection import passage_key
    risks: set[str] = set()
    eligible: set[str] = set()
    for chunk in chunks:
        owner = str(chunk["id"])
        by_source: dict[str, list[dict[str, object]]] = defaultdict(list)
        for note in records(plans.get(owner, {}).get("notes")):
            by_source[str(note.get("source_segment_id"))].append(note)
        for source in records(chunk.get("segments")):
            notes = by_source[str(source["id"])]
            text = str(source.get("text", ""))
            key = passage_key(source)
            if missing_limits(text, notes):
                risks.add(key)
            elif not notes:  # Source signals must survive complete omission as well as preflight.
                (risks if _SIGNAL.search(text) else eligible).add(key)
            else:
                (risks if any(high_risk(text, n) for n in notes) else eligible).add(key)
    return risks, eligible - risks


def sampling(chunks: list[dict[str, object]], state: dict[str, Any], mandatory: set[str],
             interval: int) -> tuple[set[str], set[str], set[str]]:
    """One extra control per two structural intervals, doubled once after any defect."""
    risks, eligible = classify(chunks, state.get("plans", {}))
    risks.update(state.get("review_risks", []))
    candidates = eligible - risks - mandatory
    # Rank by a versioned digest, independent of process hash seed or task completion order.
    ranked = sorted(candidates, key=lambda key: fingerprint(["reading-control-v1", key]))
    width = 2 * interval
    count = (len(ranked) + width - 1) // width
    return risks, set(ranked[:count]), set(ranked[count:2 * count])


def simple_scan(state: dict[str, Any], entries: list[dict[str, object]], offset: int) -> bool:
    """Only unplanned clean singletons can move to the reader after local OCR corroboration."""
    from backend.domains.llm_wiki.chunking import record
    if (state.get("risk_sampling") != 1 or len(entries) != 1 or str(offset) in state.get("review_pool", {})
            or any(state.get(field) for field in ("pending_review_groups", "evidence_round_findings",
                                                   "resolved_review_findings", "review_boundaries"))):
        return False
    entry = entries[0]
    return not (entry.get("validation_issues") or entry.get("prior_observations")
                or high_risk(str(record(entry.get("primary")).get("text", "")), record(entry.get("note"))))


def mark_scan(answer: dict[str, object], candidate: bool, executor: object,
              payload: dict[str, object]) -> dict[str, object]:
    if candidate and executor is None and payload.get("corroborated_scan"):
        return {**answer, "_reader_scan": True}
    return answer


def save_revision(engine: Any, batch: Any, answer: dict[str, object], proofs: dict[str, object]) -> None:
    if answer.get("_reader_scan") and not proofs.get("assessment"):
        engine.state.setdefault("pdf_review_revisions", {})[batch.key] = {
            "reader": engine.state["identity_parts"]["execution"]}
    elif batch.pdf_reviewer or proofs.get("assessment"):
        reviewer = engine.deps.reviewer
        assert reviewer is not None
        engine.state.setdefault("pdf_review_revisions", {})[batch.key] = reviewer.identity
