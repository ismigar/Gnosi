"""Check claims against the verified source projection, including the tagged thesis."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.claim_alignment import disconnected, incompatible, terms
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.independent_review import fits_review
from backend.domains.llm_wiki.repair_limits import UnsupportedSentence, bounded_sentence
from backend.domains.llm_wiki.quantity_checks import _values
from backend.domains.llm_wiki.measurement_guard import math_conflict, converted_statement
from backend.domains.llm_wiki.semantic_contracts import MAP_SCHEMA, obj, validate_schema
from backend.domains.llm_wiki.technical_terms import retrieval_terms

if TYPE_CHECKING:
    from backend.domains.llm_wiki.ingestion import ReviewRuntime

_INDEX = {"type": "integer", "minimum": 1}
_SUPPORT = {"type": "array", "items": obj({"sentence": _INDEX, "finding": _INDEX})}
_BOUNDARY = re.compile(r"(\n+|(?<=[.!?])[^\S\n]+)")
_OPPONENT = re.compile(r"\b(?:opponent|oponent|opositor|adversari|adversario|adversaire|opposant)\w*\b", re.I)
_AUTHOR = re.compile(r"\b(?:author|autor|autora|auteur|autrice)\b", re.I)
_DENIAL = re.compile(r"\b(?:not|no|never|mai|nunca|pas|jamais|reject\w*|refut\w*|contradi\w*|nega|denies|"
                     r"rebutj\w*|rechaz\w*|rejett\w*|niega|nie)\b|n['’]t\b", re.I)
_AGREEMENT = re.compile(
    r"\b(?:endorse\w*|support\w*|accept\w*|agree\w*|back[s]?|defens\w*|avala?\w*|"
    r"comparteix\w*|comparte\w*|apoya\w*|acepta\w*|approuv\w*|soutient|adhère)\b", re.I)
_VOICE = re.compile(r"\b(?:claim\w*|argue\w*|prove\w*|establish\w*|says?|hold[s]?|assert\w*|affirms?|"
                    r"endorse\w*|support\w*|believe\w*|afirma\w*|demostr\w*|sost\w*|defens\w*|démontr\w*|"
                    r"affirme\w*|soutient|concl\w*|accept\w*|accepta|acepta)\b", re.I)


def with_support(payload: dict[str, Any]) -> dict[str, Any]:
    """Use one-based indices into findings already carried in the final request."""
    base = payload["output_schema"]
    schema = obj({**base["properties"], "support": _SUPPORT})
    return {**payload, "output_schema": schema, "instruction": payload["instruction"] +
            " In support, link each central claim including thesis lines to its supporting findings. Use 1-based "
            "sentence numbers across the summary (skip tag lines) and 1-based findings indices. Match the actor, "
            "action, recipient, direction and conditions to the exact original for each link. Omit links "
            "when the source is available only in the maps. Use empty arrays for unused fields."}


def _pieces(summary: str) -> tuple[list[str], list[int]]:
    parts = _BOUNDARY.split(summary.strip())
    indices = [i for i in range(0, len(parts), 2)
               if parts[i].strip() not in ("", "<resource-thesis>", "</resource-thesis>")]
    return parts, indices


def links(answer: dict[str, Any], count: int) -> dict[int, list[int]]:
    _, indices = _pieces(answer["summary"])
    selected: dict[int, list[int]] = {}
    for pair in records(answer.get("support")):
        sentence, finding = pair["sentence"], pair["finding"]
        if (type(sentence) is not int or type(finding) is not int
                or not 1 <= sentence <= len(indices) or not 1 <= finding <= count):
            raise ValueError("Use valid sentence and finding numbers for synthesis support")
        selected.setdefault(sentence, []).append(finding - 1)
    return selected


def _conflict(claim: str, quotes: list[str], index: dict[str, set[str]],
              bridges: set[str] | None = None) -> bool:
    if claim in quotes or converted_statement(claim, quotes):
        return False
    if math_conflict(claim, quotes):
        return True
    values = _values(claim)
    if values:
        missing = values.copy()
        for quote in quotes:
            missing.difference_update(_values(quote))
            if not missing:
                break
        if missing:
            return True
    if incompatible(claim, quotes):
        return True
    words = retrieval_terms(claim)
    if not words:
        return False
    scores = [len(words & index[q]) for q in quotes]
    peak = max(scores, default=0)
    if peak < 1:
        return disconnected(claim, quotes, bridges or set())
    best = [q for q, score in zip(quotes, scores) if score == peak]
    if any(claim.strip() == q.strip() for q in best):
        return False
    if (_AUTHOR.search(claim) and _OPPONENT.search(claim) and _AGREEMENT.search(claim)
            and not _DENIAL.search(claim) and all(_OPPONENT.search(q) and _DENIAL.search(q) for q in best)):
        return True
    if peak >= 2 and _VOICE.search(claim) and not _DENIAL.search(claim):
        for speaker, other in ((_AUTHOR, _OPPONENT), (_OPPONENT, _AUTHOR)):
            if (speaker.search(claim) and not other.search(claim)
                    and all(other.search(q) and (not speaker.search(q) or _DENIAL.search(q)) for q in best)):
                return True
    # Compare polarity only for close restatements, never a whole paragraph of opposing views.
    return all(not _OPPONENT.search(q) and len(words ^ index[q]) <= min(2, peak - 1)
               and bool(_DENIAL.search(q)) != bool(_DENIAL.search(claim)) for q in best)


def supported_saved(summary: str, notes: list[dict[str, object]]) -> bool:
    """Offline publication and direct reduced-plan resume cannot ask for a correction."""
    quotes = {str(c["quote"]) for note in notes for c in records(note.get("citations")) if c.get("quote")}
    if not quotes:
        return not summary or not _values(summary)
    index = {q: retrieval_terms(q) for q in quotes}
    bridges = {w for note in notes if note.get("citations") for w in terms(str(note.get("body_md", "")))}
    parts, indices = _pieces(summary)
    return not any(_conflict(parts[i], list(index), index, bridges) for i in indices)


def relink_exact(answer: dict[str, Any], findings: list[dict[str, object]]) -> dict[str, Any]:
    """Only substitute a unique, verbatim whole finding for a wrong single link."""
    selected = links(answer, len(findings))
    if not selected:
        return answer
    parts, indices = _pieces(answer["summary"])
    support = [dict(pair) for pair in answer["support"]]
    for pair in support:
        number = pair["sentence"]
        claim = parts[indices[number-1]].strip()
        matches = [i for i, f in enumerate(findings, 1) if f.get("quote") == claim]
        if len(selected[number]) == len(matches) == 1:
            pair["finding"] = matches[0]
    return {**answer, "support": support}


def grounded(answer: dict[str, Any], findings: list[dict[str, object]],
             reviewed: list[tuple[dict[str, object], dict[str, object]]] | None,
             worker: ContextualReader, reviewer: ReviewRuntime) -> dict[str, Any]:
    """Repair only a disputed sentence. Keep the paid original intact on interruption."""
    answer = relink_exact(answer, findings)
    problems = disputes(answer, findings, reviewed)
    if problems and reviewed and "support" not in answer:
        from .synthesis_locators import compact
        candidate = {**answer, "summary": compact(answer["summary"], reviewed)}
        if candidate != answer and not disputes(candidate, findings, reviewed):
            return candidate
    parts, _ = _pieces(answer["summary"])
    for _, i, nearby in problems:
        parts[i] = _repair(worker, reviewer, parts[i], nearby)
    return {**answer, "summary": "".join(parts)}


def disputes(answer: dict[str, Any], findings: list[dict[str, object]],
             reviewed: list[tuple[dict[str, object], dict[str, object]]] | None,
             ) -> list[tuple[int, int, list[str]]]:
    """Collect disputed sentences with their evidence before any provider action."""
    result: list[tuple[int, int, list[str]]] = []
    selections = links(answer, len(findings))
    originals = [str(f.get("quote") or "") for f in findings]
    evidence = dict.fromkeys(originals)
    bridges: set[str] = set()
    for _, plan in reviewed or []:
        for note in records(plan.get("notes")):
            if note.get("citations"):
                bridges.update(terms(str(note.get("body_md", ""))))
            evidence.update(dict.fromkeys(str(c.get("quote") or "") for c in records(note.get("citations"))))
    evidence.pop("", None)
    if not evidence:
        if _values(answer["summary"]):
            raise RuntimeError("reading_quality_unresolved: no source for numeric synthesis")
        return result
    index = {q: retrieval_terms(q) for q in evidence}
    parts, indices = _pieces(answer["summary"])
    for number, i in enumerate(indices, 1):
        claim = parts[i]
        quotes = [originals[k] for k in selections.get(number, []) if originals[k]] or list(evidence)
        # A supplied link must not hide a better source matching the named subject.
        if (number in selections and _values(claim) and not converted_statement(claim, quotes)
                and incompatible(claim, list(evidence))):
            quotes = list(evidence)
        elif not _conflict(claim, quotes, index, bridges):
            continue
        keywords = retrieval_terms(claim)
        nearby = sorted(quotes, key=lambda q: len(keywords & index[q]), reverse=True)[:3]
        result.append((number, i, nearby))
    return result


def _repair(worker: ContextualReader, reviewer: ReviewRuntime, claim: str, quotes: list[str]) -> str:
    prompt: dict[str, object] = {"reading_engine": "semantic", "output_schema": MAP_SCHEMA, "disputed_sentence": claim,
              "quotes": quotes, "instruction": "Correct this single synthesis sentence using only the supplied "
              "quotations. Preserve attribution, polarity, numbers and units. Return one supported sentence "
              "in summary, without tags. If unsupported return UNRESOLVED."}
    if not fits_review(reviewer, "source-synthesis", worker.title, worker.language, prompt):
        raise RuntimeError("reading_quality_unresolved: insufficient context to ground synthesis")

    def validate(raw: dict[str, object]) -> None:
        validate_schema(raw, MAP_SCHEMA)
        sentence = str(raw["summary"]).strip()
        if (not sentence or sentence == "UNRESOLVED" or "\n" in sentence or "<resource-thesis" in sentence or "</resource-thesis" in sentence
                or len(_pieces(sentence)[1]) != 1 or _conflict(sentence, quotes, {q: retrieval_terms(q) for q in quotes})
                or not any(retrieval_terms(sentence) & retrieval_terms(q) for q in quotes)):
            raise UnsupportedSentence("Unresolved synthesis claim. Check the original numbers, attribution and polarity.")

    result = bounded_sentence(worker, reviewer.identity, prompt, lambda: worker.ask(
        "synthesis-claim-" + fingerprint(prompt)[:24], "source-synthesis", prompt, validate, MAP_SCHEMA, executor=reviewer))
    return str(result["summary"]).strip()


def supported_note(text: str, notes: list[dict[str, object]], language: str) -> bool:
    """Apply the same scoped language rules as check_final_notes to saved prose."""
    from .note_language import _code
    from .parallel_contrast import bilingual_trial, trial_active

    if _code(language) == "ca" and not trial_active():
        with bilingual_trial():
            return supported_saved(text, notes)
    return supported_saved(text, notes)
