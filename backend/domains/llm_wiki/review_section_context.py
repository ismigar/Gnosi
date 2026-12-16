"""Section-wide navigation in the existing, individually grounded review requests."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.review_section_plan import Section, Span
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.ingestion import ReviewRuntime
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.domains.llm_wiki.semantic_review_execution import Target

Row = dict[str, Any]


def _links(targets: list[Target]) -> list[list[int]]:
    """Only matching physical originals with literal overlapping anchors nominate a link."""
    quotes: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, t in enumerate(targets, 1):
        for citation in records(t[2].get("citations")):
            text = citation.get("quote")
            if not isinstance(text, str) or not text.strip():
                continue
            matches = {segment_source_key(s) for s in t[4]
                       if s.get("id") == citation.get("segment_id") and text in str(s.get("text", ""))}
            if len(matches) == 1:
                quotes[matches.pop(), text].append(i)
    return [list(group) for group in sorted({tuple(dict.fromkeys(ns)) for ns in quotes.values() if len(set(ns)) > 1})]


def outline(unit: Section, targets: list[Target]) -> Row:
    members = targets[unit.start:unit.end]
    return {"start": unit.start, "end": unit.end, "path": list(unit.titles),
            "titles": [str(t[2]["title"]) for t in members], "links": _links(members),
            "sources": list(unit.sources) or list(dict.fromkeys(segment_source_key(t[3]) for t in members))}


def guides(outlines: list[Row], span: Span) -> list[Row]:
    a, b = span
    result = []
    for unit in outlines:
        start, end = unit["start"], unit["end"]
        if end <= a or b <= start or a <= start and end <= b:
            continue
        ordered = [i - a + 1 if a <= i < b else title for i, title in enumerate(unit["titles"], start)]
        guide = {"path": unit["path"], "order": ordered}
        links = [group for group in unit["links"] if any(a <= start + n - 1 < b for n in group)
                 and any(not a <= start + n - 1 < b for n in group)]
        if links:
            guide["shared_quotes"] = links
        result.append(guide)
    return result


def include(payload: Row, context: list[Row]) -> Row:
    if not context:
        return payload
    instruction = (
        " Check each section_guide as one argument against the global map. In order, numbers point to local"
        " notes (1-based), strings are other batches' draft titles for navigation only. shared_quotes groups"
        " positions in that order (1-based), a lead only. Check links across batches: distinguish principle,"
        " example and qualifications from independently applicable claims. Explain relevant links in assessment."
        " Correct only local notes from originals. Keep independent ideas, flag unresolved conflicts and never"
        " omit a claim because of a title.")
    return {**payload, "instruction": str(payload["instruction"]) + instruction, "section_guide": context}


def reviewed_sections(outlines: list[Row], reviewed: list[tuple[Row, Row]], findings: list[Row]) -> list[Row]:
    """Rebuild the order *after* accepted corrections, without reviving omitted drafts."""
    if not outlines:
        return []
    accepted: dict[str, list[str]] = {}
    for chunk, plan in reviewed:
        for s in records(chunk.get("segments")):
            key = segment_source_key({**s, "origin_label": chunk.get("origin_label")})
            accepted[key] = [str(n["title"]) for n in records(plan.get("notes")) if n["source_segment_id"] == s["id"]]
    positions = {segment_source_key(s): i for i, s in enumerate(findings, 1)}
    checks = []
    for group in outlines:
        if not all(key in accepted for key in group["sources"]):
            return []
        titles = [t for key in group["sources"] for t in accepted[key]]
        indices = [positions[key] for key in group["sources"] if key in positions]
        if titles:
            checks.append({"path": group["path"], "titles": titles, "findings": indices})
    return checks


def reconcile(engine: SemanticReader, reader: ContextualReader, reviewer: ReviewRuntime,
              payload: Row, checks: list[Row]) -> Row:
    """Never displace selected pairs, force reduction, or cause a second synthesis."""
    from decimal import Decimal
    from backend.services.reading_budget import fits_remaining, ReadingBudgetError
    from backend.services.reading_review_boundary import eligible, synthesis_price
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
    if not checks or not eligible(reviewer):
        return payload
    instruction = (
        " Before concluding, check every section_review as one argument across batches. Titles are navigation,"
        " not evidence. Reconcile principles, examples, limits and contradictions against accepted evidence and"
        " both maps. Keep independent criteria separate. Explain material discrepancies in the synthesis."
        " Decide edits only for offered pairs.")
    if "findings" in payload:
        instruction += " Finding numbers are 1-based."
    else:
        checks = [{k: v for k, v in check.items() if k != "findings"} for check in checks]
    candidate = {**payload, "instruction": str(payload["instruction"]) + instruction, "section_review": checks}
    # A worker may have a paid answer before its parent records the receipt.
    # Pin the prompt variant before asking, even if the balance later falls.
    binding = fingerprint([reviewer.identity, reader.title, reader.language, candidate])
    saved = engine.state.get("review_section_synthesis", {})
    if saved.get("key") == binding:
        return candidate if saved["included"] else payload
    budget = Decimal(engine.state.get("review_section_budget", "0"))
    try:
        prior = synthesis_price(reader, reviewer, payload)
        amount = synthesis_price(reader, reviewer, candidate)
        # A synthesis operation can use two model calls. Allow for both.
        include = amount <= prior or (2 * (amount - prior) <= budget and fits_remaining(amount))
    except (ReadingInputTooLarge, ReadingBudgetError, ValueError):
        include = False
    engine.state["review_section_synthesis"] = {"key": binding, "included": include}
    engine.save()
    return candidate if include else payload
