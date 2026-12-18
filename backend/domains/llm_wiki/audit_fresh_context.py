"""Recheck a stalled consolidation from actual originals, not expired batch slots."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.semantic_context import terms
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

_INSTRUCTION = (
    "Recheck the primary from scratch. Historical consolidation is not proof of coverage. "
    "Compare the supplied current candidate notes against the primary. These candidates are "
    "read-only, not draft positions. If there is no candidate, or it does not preserve the "
    "distinct important claim or qualification, propose a note at position zero grounded in "
    "the primary. Do not revive earlier batch slot labels. Do not invent a heading or claim "
    "that a note is supported without evidence. If a surviving note needs a correction that "
    "cannot be applied here, report that defect explicitly; do not mark it verified. "
    "Do not add a second note for a difference that is merely editorial phrasing."
)
_CONSOLIDATION = re.compile(r"\b(consolidat\w*|consolida\w*|covered by|passage[_ ]\d+|pasaje\s+\d+)\b", re.I)


def recheck_required(prior: dict[str, Any], row: dict[str, Any], drafts: list[dict[str, object]]) -> bool:
    # A true draft has its own correction workflow. Only replace the replay of
    # a failed omission/consolidation claim, after independent jobs tried it.
    return (not drafts and len(set(prior.get("review_jobs") or [])) >= 2
            and bool(row.get("unit_anchor") or _CONSOLIDATION.search(str(row.get("reason", "")))))


def candidate_context(
    primary: dict[str, object], owner: dict[str, object], row: dict[str, Any],
    reviewed: list[tuple[dict[str, object], dict[str, object]]],
) -> tuple[str, list[dict[str, object]]]:
    """Supply only same-origin surviving notes with unambiguous exact citations."""
    origin = owner.get("origin_id")
    if not origin:
        return _INSTRUCTION + " No candidate note is available.", []
    related = [(c, p) for c, p in reviewed if c.get("origin_id") == origin]
    originals = [(str(c["id"]), s) for c, _ in related for s in records(c.get("segments"))]
    counts = Counter(str(s["id"]) for _, s in originals)
    by_id = {str(s["id"]): s for _, s in originals if counts[str(s["id"])] == 1}
    anchor = row.get("unit_anchor")
    candidates = []
    query = terms(str(primary["text"]))
    for chunk, plan in related:
        for note in records(plan["notes"]):
            if note.get("review_status") == "pending" or note.get("source_limitations") or "_review_omission" in note:
                continue
            sid = str(note["source_segment_id"])
            source = by_id.get(sid)
            if source is None or segment_source_key(primary) == segment_source_key(source):
                continue
            citations = records(note.get("citations"))
            attested = [(q, by_id.get(str(q["segment_id"]))) for q in citations]
            if not any(s is source for _, s in attested) or not all(
                s is not None and q.get("source_locator", s.get("locator")) == s.get("locator")
                and bool(str(q["quote"]).strip()) and str(q["quote"]) in str(s["text"]) for q, s in attested
            ):
                continue
            anchored = anchor == [str(chunk["id"]), source["id"], source.get("locator")]
            overlap = len(query & terms(str(note.get("title", "")) + " " + str(note.get("body_md", ""))))
            if anchored or overlap >= 3:
                candidates.append((anchored, overlap, sid, note, [s for _, s in attested if s is not None]))
    candidates.sort(key=lambda c: (not c[0], -c[1], c[2], str(c[3].get("title", ""))))
    selected = candidates[:3]
    absent = isinstance(anchor, list) and not any(c[0] for c in selected)
    intro = _INSTRUCTION + (" The recorded target has no surviving, source-bound note." if absent else "")
    evidence = {segment_source_key(s): s for _, _, _, _, sources in selected for s in sources}
    output = [intro]
    for anchored, _, _, note, _ in selected:
        output.append(("Recorded target" if anchored else "Related candidate (not a confirmed duplicate)")
                      + ": " + str(note.get("title", "")) + "\n" + str(note.get("body_md", "")))
    if not selected:
        output.append("No candidate note is available.")
    return "\n\n".join(output), list(evidence.values())


def record_recheck(state: dict[str, Any], occurrence: str, prior: dict[str, Any]) -> None:
    history = state.setdefault("source_rechecks", {})
    if occurrence not in history:
        history[occurrence] = {"initial": deepcopy(prior), "binding": fingerprint([occurrence, prior])}
