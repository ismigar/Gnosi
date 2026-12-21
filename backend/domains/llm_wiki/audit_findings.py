"""Keep each outstanding observation attached to its original until Sol accounts for it."""
from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj, validate_schema


class ReportedAuditIssues(PassageReviewIssue):
    """Keep separate model objections even if a later correction is rejected."""

    def __init__(self, issues: list[str], diagnostic: str = "") -> None:
        self.issues = list(dict.fromkeys(issues))
        message = "The independent reviewer must resolve outstanding source issues: " + " ".join(self.issues)
        super().__init__(" ".join(filter(None, (message, diagnostic))))


def issue_texts(value: object) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return [item.strip() for item in values if isinstance(item, str) and item.strip()]


def saved_findings(state: dict[str, Any]) -> list[str]:
    # Older receipts have only the group finding or the most recent individual reason.
    reasons = issue_texts(state.get("audit_findings")) or issue_texts(state.get("reason"))
    return list(dict.fromkeys([*issue_texts(state.get("batch_finding")), *reasons]))


def finding_coverage(findings: list[str]) -> list[object]:
    return [{"finding_id": f"issue_{i}", "independent_finding": text} for i, text in enumerate(findings, 1)]


def named_findings(coverage: list[object]) -> dict[str, str]:
    return {str(item["finding_id"]): str(item["independent_finding"]) for item in coverage
            if isinstance(item, dict) and "finding_id" in item and "independent_finding" in item}


def resolution_schema(findings: dict[str, str]) -> dict[str, Any]:
    disposition = obj({"status": {"type": "string", "enum": ["addressed", "source_limitation", "unresolved"]},
                       "reason": TEXT})
    return obj({key: disposition for key in findings})


def check_resolutions(answer: dict[str, object], findings: dict[str, str]) -> None:
    # Retain fresh semantic objections even when another field is malformed.
    open_issues = issue_texts(answer.get("unresolved_issues"))
    if open_issues:
        raise ReportedAuditIssues(open_issues)
    if not findings:
        return
    decisions = record(answer.get("finding_resolutions"))
    try:
        validate_schema(decisions, resolution_schema(findings))
    except ValueError as error:
        raise PassageReviewIssue(str(error)) from error
    for key, issue in findings.items():
        decision = record(decisions[key])
        if decision["status"] == "unresolved":
            raise PassageReviewIssue(f"{issue} — {decision['reason']}")
        if not str(decision["reason"]).strip():
            raise PassageReviewIssue(f"Explain the disposition of the finding: {issue}")


def without_resolutions(answer: dict[str, object]) -> dict[str, object]:
    return {key: value for key, value in answer.items() if key != "finding_resolutions"}


class UnresolvedPriorFindings(PassageReviewIssue):
    """A resumed decision still lacks evidence addressing an earlier finding."""


_NAMED_NOTE = re.compile(r"\b(?:note|nota)[ _]+([1-9]\d*)\b", re.I)
_MULTI_PROOF = (" When a finding explicitly names several notes, its resolution_proofs entry must"
                " contain an array with one complete decision for each listed note.")


def _required_positions(finding: str, positions: list[int]) -> set[int]:
    named = {int(label) for label in _NAMED_NOTE.findall(finding)}
    return set(positions) or named if len(named) > 1 else set()


def add_resolution_proofs(payload: dict[str, object], schema: dict[str, Any],
                          findings: dict[str, list[int]], *, note_count: int | None = None) -> None:
    """Request a finding-by-finding decision without changing first-pass contracts."""
    has_instructions = "prior_findings" in payload
    payload["prior_findings"] = {f"issue_{i}": {"finding": text, "notes": positions}
                                 for i, (text, positions) in enumerate(findings.items(), 1)}
    count_limit = {"maximum": note_count} if note_count is not None else {}
    disposition = obj({"note": {"type": "integer", "minimum": 0, **count_limit},
                       "evidence_quote": TEXT, "reason": TEXT})
    if note_count is not None:
        from backend.domains.llm_wiki.semantic_attribution import source_report_decision_schema
        disposition = {"anyOf": [disposition, source_report_decision_schema(note_count)]}
    decisions = {}
    for key, (text, positions) in zip(record(payload["prior_findings"]), findings.items(), strict=True):
        expected = _required_positions(text, positions)
        decisions[key] = ({"type": "array", "items": disposition, "minItems": len(expected), "maxItems": len(expected)}
                          if len(expected) > 1 else disposition)
    proofs = obj(decisions)
    schema["properties"]["resolution_proofs"] = {"anyOf": [proofs, {"type": "null"}]}
    schema["required"].append("resolution_proofs")
    if any(schema.get("type") == "array" for schema in decisions.values()) and _MULTI_PROOF not in str(payload["instruction"]):
        payload["instruction"] = str(payload["instruction"]) + _MULTI_PROOF
    if has_instructions:
        return
    payload["instruction"] = str(payload["instruction"]) + (
        " Address each named prior_findings item against its original source. For each issue provide"
        " resolution_proofs with the one-based position of a note whose claim, attribution, or"
        " original evidence changed to address the issue. Quote the complete bound source segment"
        " exactly, including its punctuation, questions, qualifications and surrounding sentences."
        " Keep that full text together with its supplied adjoining same-document segments in source order"
        " in the corrected body, and bind all of those complete segments. If the saved finding identifies the title,"
        " keep the body unchanged and use a complete standalone source statement as the title."
        " Do not resolve a change of title from an isolated segment when same-document context is supplied."
        " When the saved finding quotes a disputed body assertion, replace only that assertion."
        " Otherwise both title and body must be fully source-verifiable. Retain unrelated evidence."
        " For a missing citation, bind a separate supplied source for the same complete statement."
        " If the available evidence cannot settle the finding, keep it in unresolved_issues,"
        " or request the missing evidence when permitted. Return null resolution_proofs if evidence"
        " is still missing or an issue remains unresolved.")
    if note_count is not None:
        from backend.domains.llm_wiki.semantic_attribution import source_report_instructions

        instructions = source_report_instructions()
        if instructions not in str(payload["instruction"]):
            payload["instruction"] = str(payload["instruction"]) + instructions


_NOTE_PREFIX = re.compile(r"^(?:note|nota)[_ ]\d+\s*:\s*", re.IGNORECASE)
_TITLE_ONLY = re.compile(r"^(?:title\s*:|the title (?!page\b)|el títol |el título |le titre )", re.IGNORECASE)
_BODY_WORD = re.compile(r"\b(body|cos|cuerpo|corps)\b", re.IGNORECASE)
_BODY_TARGET = re.compile(
    r'^(?:body|cos|cuerpo|corps)\s*:\s*(?:"([^"]+)"|“([^”]+)”|«([^»]+)»)\s*[.!?]?$', re.IGNORECASE,
)
_EVIDENCE_GAP = re.compile(
    r"\b(missing evidence|missing a source citation|needs? (an? )?(citation|original source)|"
    r"lacks? (an? )?(citation|source)|falta (la |una )?(cita|font|fuente)|"
    r"manque (de |une )?(citation|source))\b", re.IGNORECASE,
)


_SENTENCE_END = re.compile(r"[.!?](?=\s|$)|[\r\n]")
_SEGMENT_ORIGIN = re.compile(r"^(.+)-s(\d+)-[a-f0-9]+$")


def _bound_segments(note: dict[str, object], sources: list[dict[str, object]]) -> dict[str, set[object]]:
    from backend.domains.llm_wiki.chunking import records
    from backend.domains.llm_wiki.semantic_repairs import original_spans

    citations = records(note.get("citations"))
    segments: dict[str, set[object]] = {}
    for source in sources:
        text = str(source["text"]).strip()
        excerpts = {str(c["quote"]).strip() for c in citations if c["segment_id"] == source["id"]}
        if not text or not excerpts:
            continue
        # The numeric quote transport can cite the whole segment in its
        # canonical pieces. Every distinct piece must be present. If pieces
        # repeat, only a whole-segment citation has unambiguous coverage.
        parts = [part.strip() for part in original_spans(text)]
        if text in excerpts or (len(parts) == len(set(parts)) and set(parts) <= excerpts):
            segments.setdefault(text, set()).add(source["id"])
    return segments


def _standalone_title(title: object, attested: dict[str, set[object]]) -> bool:
    text = str(title).strip()
    return text in attested and "?" not in text and not _SENTENCE_END.search(text[:-1])


def _document_identity(source: dict[str, object]) -> str:
    segment_origin = _SEGMENT_ORIGIN.match(str(source["id"]))
    return str(source.get("origin_id") or (segment_origin[1] if segment_origin else source.get("origin_label", "")))


def _title_needs_context(title: str, primary_id: object, attested: dict[str, set[object]],
                         sources: list[dict[str, object]]) -> bool:
    anchors = {primary_id, *attested.get(title, set())}
    supplied: dict[str, set[tuple[object, str]]] = {}
    relevant_documents = set()
    for source in sources:
        document = _document_identity(source)
        if not document:
            continue
        supplied.setdefault(document, set()).add((source["id"], str(source["text"]).strip()))
        if source["id"] in anchors:
            relevant_documents.add(document)
    return any(len(supplied[document]) > 1 for document in relevant_documents)


def _segment_position(source: dict[str, object]) -> tuple[int, int] | None:
    match = _SEGMENT_ORIGIN.match(str(source["id"]))
    order = source.get("order")
    if not isinstance(order, int):
        if match is None:
            return None
        order = int(match[2])
    start = record(source.get("locator")).get("char_start")
    return order, int(start) if isinstance(start, int) else 0


def _body_context(original: str, attested: dict[str, set[object]], sources: list[dict[str, object]],
                  page_pairs: tuple[tuple[str, str], ...]) -> tuple[str, ...] | None:
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    contexts: set[tuple[str, ...]] = set()
    for source in sources:
        if source["id"] not in attested[original] or str(source["text"]).strip() != original:
            continue
        document, position = _document_identity(source), _segment_position(source)
        if not document:
            contexts.add((original,))
            continue
        key = segment_source_key(source) if page_pairs else ""
        across_break = {end for pair in page_pairs if key in pair for end in pair if end != key}
        adjacent = _adjoining_source_texts(sources, document, position, attested, across_break,
                                           record(source.get("locator")).get("page"))
        if adjacent is None:
            return None
        contexts.add(adjacent)
    return next(iter(contexts)) if len(contexts) == 1 else None


def _adjoining_source_texts(sources: list[dict[str, object]], document: str, anchor: tuple[int, int] | None,
                             attested: dict[str, set[object]], across_break: set[str],
                             anchor_page: object) -> tuple[str, ...] | None:
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    adjacent: dict[tuple[int, int], str] = {}
    unknown: set[str] = set()
    for source in sources:
        if _document_identity(source) != document:
            continue
        position = _segment_position(source)
        if (anchor is not None and position is not None and abs(position[0] - anchor[0]) > 1
                and (not across_break or segment_source_key(source) not in across_break)):
            continue
        page = record(source.get("locator")).get("page")
        # A passage after a missing page is separate evidence, not adjoining context.
        if type(page) is int and type(anchor_page) is int and abs(page - anchor_page) > 1:
            continue
        text = str(source["text"]).strip()
        if source["id"] not in attested.get(text, set()):
            return None
        if position is None:
            unknown.add(text)
            continue
        if adjacent.setdefault(position, text) != text:
            return None
    if unknown and adjacent or len(unknown) > 1:
        return None
    return tuple(adjacent[position] for position in sorted(adjacent)) if adjacent else tuple(unknown)


def _context_pattern(context: tuple[str, ...]) -> str:
    return r"\s+".join(re.escape(text) for text in context)


def _verbatim_body(body: str, attested: dict[str, set[object]]) -> list[str] | None:
    """Partition only on boundaries between complete bound source segments."""
    remaining = body.strip()
    parts = []
    segments = sorted(attested, key=len, reverse=True)
    while remaining:
        matched = next((text for text in segments if remaining.startswith(text)
                        and (len(text) == len(remaining) or remaining[len(text)].isspace())), None)
        if matched is None:
            return None
        parts.append(matched)
        remaining = remaining[len(matched):].lstrip()
    return parts


def _explicit_body_replacement(old: dict[str, object], note: dict[str, object], target: str, original: str,
                               attested: dict[str, set[object]], context: tuple[str, ...]) -> bool:
    body = str(old.get("body_md", ""))
    # An exact saved target must be the entire original assertion, including
    # its punctuation. Replace precisely that span without rewriting neighbors.
    start, end = r"(?:\A|(?<=\n))[ \t]*", r"(?=[ \t]*(?:[\r\n]|\Z))"
    if target.endswith((".", "!", "?")):
        start, end = r"(?:\A|(?<=[.!?])\s+|(?<=\n)[ \t]*)", r"(?=\s|\Z)"
    bounded_target = re.compile(start + re.escape(target) + end)
    if target == original or body.count(target) != 1 or not bounded_target.search(body):
        return False
    before, after = body.split(target)
    corrected = re.escape(before) + _context_pattern(context) + re.escape(after)
    return (note.get("title") == old.get("title") and _standalone_title(note.get("title"), attested)
            and bool(re.fullmatch(corrected, str(note.get("body_md", "")))))


def _whole_literal_resolution(old: dict[str, object], note: dict[str, object], original: str,
                              attested: dict[str, set[object]], finding: str,
                              sources: list[dict[str, object]]) -> bool:
    from backend.domains.llm_wiki.chunking import records

    title = str(note.get("title", "")).strip()
    body = str(note.get("body_md", "")).strip()
    current = _verbatim_body(body, attested)
    if not _standalone_title(title, attested) or not current:
        return False
    old_title, old_body = str(old.get("title", "")).strip(), str(old.get("body_md", "")).strip()
    if title == old_title and body == old_body:
        earlier = {c["segment_id"] for c in records(old.get("citations"))}
        return (_EVIDENCE_GAP.search(finding) is not None and original in (title, *current)
                and len(attested[original] - earlier) == 1)
    prior_bound = {text for text in _bound_segments(old, sources) if text in old_body}
    return prior_bound <= set(current) and ((original == title and title != old_title)
                                            or (original in current and body != old_body))


def _material_resolution(note: dict[str, object], old: dict[str, object], finding: str, quote: str,
                          sources: list[dict[str, object]], page_pairs: tuple[tuple[str, str], ...]) -> bool:
    attested = _bound_segments(note, sources)
    if quote not in attested:
        return False
    title = str(note.get("title", "")).strip()
    title_changed = title != str(old.get("title", "")).strip()
    if title_changed and _title_needs_context(title, note["source_segment_id"], attested, sources):
        return False
    scope = _NOTE_PREFIX.sub("", finding)
    if _TITLE_ONLY.match(scope) and not _BODY_WORD.search(scope) and not _SENTENCE_END.search(scope[:-1]):
        return (title_changed and title == quote
                and _standalone_title(title, attested) and note.get("body_md") == old.get("body_md"))
    context = _body_context(quote, attested, sources, page_pairs)
    if not context:
        return False
    if match := _BODY_TARGET.match(scope):
        target = next(value for value in match.groups() if value)
        return _explicit_body_replacement(old, note, target, quote, attested, context)
    body = str(note.get("body_md", "")).strip()
    if len(context) > 1 and not re.search(r"(?<!\S)" + _context_pattern(context) + r"(?!\S)", body):
        return False
    return _whole_literal_resolution(old, note, quote, attested, scope, sources)


def preserves_source_evidence(notes: list[dict[str, object]], old: dict[str, object],
                              sources: list[dict[str, object]], *,
                              page_pairs: tuple[tuple[str, str], ...] = ()) -> bool:
    from backend.domains.llm_wiki.citation_continuity import body_quote_has_linked_citations

    current = [citation for note in notes for citation in records(note.get("citations"))]
    full_sources = _bound_segments({"citations": current}, sources)
    old_body = str(old.get("body_md", ""))
    new_bodies = [str(note["body_md"]) for note in notes]
    for citation in records(old.get("citations")):
        segment, quote = citation["segment_id"], str(citation["quote"])
        if (quote in old_body and not any(quote in body for body in new_bodies)
                and not body_quote_has_linked_citations(citation, notes, sources, page_pairs)):
            return False
        if not (any(c["segment_id"] == segment and quote in str(c["quote"]) for c in current)
                or any(segment in identifiers and quote in literal for literal, identifiers in full_sources.items())):
            return False
    return True


def _joins_missing_pdf_pages(body: str, sources: list[dict[str, object]]) -> bool:
    pages: dict[str, set[tuple[str, int]]] = {}
    for source in sources:
        page = record(source.get("locator")).get("page")
        text = str(source["text"]).strip()
        if type(page) is int and text and text in body and (document := _document_identity(source)):
            pages.setdefault(text, set()).add((document, page))
    for left, left_pages in pages.items():
        for right, right_pages in pages.items():
            if not any(a == b and abs(x - y) > 1 for a, x in left_pages for b, y in right_pages):
                continue
            joined = re.compile(r"(?<!\S)" + re.escape(left) + r"(\s+)" + re.escape(right) + r"(?!\S)")
            complete = left.endswith((".", "!", "?", "…"))
            if any(not complete or match[1].count("\n") < 2 for match in joined.finditer(body)):
                return True
    return False


def valid_draft_repair(note: dict[str, object], sources: list[dict[str, object]],
                         page_pairs: tuple[tuple[str, str], ...]) -> bool:
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    body = str(note["body_md"]).strip()
    attested = _bound_segments(note, sources)
    parts = _verbatim_body(body, attested)
    bound_sources = [source for source in sources
                     if source["id"] in attested.get(str(source["text"]).strip(), set())]
    title = str(note["title"]).strip()
    if parts and title in parts[:-1]:
        if not title.endswith((".", "!", "?", "…")):
            return False
        by_key = {segment_source_key(source): str(source["text"]).strip() for source in bound_sources}
        following = parts[parts.index(title) + 1]
        if any(by_key.get(left) == title and by_key.get(right) == following for left, right in page_pairs):
            return False
    from backend.domains.llm_wiki.citation_continuity import has_synthetic_boundary_quote
    return (not _joins_missing_pdf_pages(body, bound_sources)
            and not has_synthetic_boundary_quote(note, sources, page_pairs))


def _supported_reconstruction(note: dict[str, object], primary: dict[str, object], old: dict[str, object] | None,
                              finding: str, quote: str, sources: list[dict[str, object]],
                              page_pairs: tuple[tuple[str, str], ...]) -> bool:
    """Reconstruct a rejected draft from complete, ordered originals."""
    scope = _NOTE_PREFIX.sub("", finding)
    if old is not None and (note["body_md"] == old["body_md"] or _BODY_TARGET.match(scope) or _TITLE_ONLY.match(scope)):
        return False
    attested = _bound_segments(note, sources)
    original = str(primary["text"]).strip()
    if primary["id"] not in attested.get(original, set()):
        return False
    context = _body_context(original, attested, sources, page_pairs)
    body = str(note["body_md"]).strip()
    current = _verbatim_body(body, attested)
    if not (context and current and quote in current and re.search(r"(?<!\S)" + _context_pattern(context) + r"(?!\S)", body)):
        return False
    title = str(note["title"]).strip()
    excerpt = re.fullmatch(r'(?:"([^"\n]+)"|“([^”\n]+)”|«([^»\n]+)»)', title)
    if not _standalone_title(title, attested) or len(context) > 1:
        if excerpt is None:
            return False
        text = next(value.strip() for value in excerpt.groups() if value is not None)
        if not text or not any(text in segment for segment in current):
            return False
    return True


def _valid_disposition(decision: dict[str, object], allowed: set[int], issue: str,
                       notes: list[dict[str, object]], primaries: list[dict[str, object]],
                       prior_notes: Sequence[dict[str, object] | None], sources: list[dict[str, object]],
                       *, draft_repair: bool, reconstruct_positions: set[int],
                       page_pairs: tuple[tuple[str, str], ...]) -> bool:
    position = decision.get("note")
    if type(position) is not int or not 0 < position <= len(notes) or (allowed and position not in allowed):
        return False
    selected, primary = notes[position - 1], primaries[position - 1]
    old = prior_notes[position - 1] if position <= len(prior_notes) else None
    quote, reason = str(decision.get("evidence_quote", "")).strip(), str(decision.get("reason", "")).strip()
    if selected.get("source_segment_id") != primary["id"] or "_review_omission" in selected or not quote or not reason:
        return False
    if old is not None and old.get("source_segment_id") != primary["id"]:
        return False
    if draft_repair and not valid_draft_repair(selected, sources, page_pairs):
        return False
    if not draft_repair and "source_report" in decision:
        from backend.domains.llm_wiki.semantic_attribution import valid_source_report

        return valid_source_report(decision, selected, primary, sources, issue=issue, previous=old)
    if old is not None and _material_resolution(selected, old, issue, quote, sources, page_pairs):
        return True
    if (not draft_repair and old is not None
            and {k: v for k, v in old.items() if k != "citations"} == {k: v for k, v in selected.items() if k != "citations"}):
        from backend.domains.llm_wiki.citation_continuity import preserves_continuity_citations, supports_linked_citation_finding

        if (preserves_continuity_citations(old, selected)
                and supports_linked_citation_finding(selected, primary, issue, quote, sources, page_pairs)):
            return True
    return draft_repair and (old is not None or not any(prior_notes) or position in reconstruct_positions) and (
        _supported_reconstruction(selected, primary, old, issue, quote, sources, page_pairs))


def _draft_finding_scope(named: set[int], covered: set[int], draft_positions: Sequence[int | None],
                         unsupported: set[int]) -> tuple[bool, set[int]]:
    if len(covered) != len(named) or any(not 0 < number <= len(draft_positions) for number in covered):
        return False, set()
    reconstructed = {number for number in covered if draft_positions[number - 1] is None}
    resolved = {draft for number in covered if (draft := draft_positions[number - 1]) is not None}
    remaining = named - resolved
    return resolved <= named and remaining <= unsupported and len(remaining) == len(reconstructed), reconstructed


def covers_draft_finding(finding: str, covered: set[int], positions: Sequence[int | None], unsupported: set[int],
                         identified_originals: dict[int, set[int]]) -> bool:
    named = {int(number) for number in _NAMED_NOTE.findall(finding)}
    if not named:
        return True
    resolved: set[int] = set()
    for number in covered - {0}:
        if not 1 <= number <= len(positions):
            return False
        mapped = positions[number - 1]
        originals = {mapped} if mapped is not None else identified_originals.get(number, set())
        if not originals and len(unsupported) == 1:
            originals = unsupported
        if len(originals) != 1 or resolved & originals:
            return False
        resolved.update(originals)
    if 0 in covered:
        omitted = identified_originals.get(0, set())
        if not omitted and len(unsupported) == 1:
            omitted = (named - resolved) & unsupported
        if omitted - unsupported or resolved & omitted:
            return False
        resolved.update(omitted)
    return resolved == named


def validate_resolution_proofs(answer: dict[str, object], findings: dict[str, object],
                               notes: list[dict[str, object]], primaries: list[dict[str, object]],
                               prior_notes: Sequence[dict[str, object] | None], sources: list[dict[str, object]], *,
                               draft_positions: Sequence[int | None] | None = None,
                               unsupported_draft_notes: set[int] | None = None,
                               page_pairs: tuple[tuple[str, str], ...] = ()) -> None:
    proof = record(answer.get("resolution_proofs"))
    for key, binding in findings.items():
        finding = record(binding)
        issue = str(finding.get("finding", ""))
        allowed = finding.get("notes")
        positions = [i for i in allowed if type(i) is int] if isinstance(allowed, list) else []
        expected = _required_positions(issue, positions)
        decisions = records(proof.get(key)) if len(expected) > 1 else [record(proof.get(key))]
        covered = {number for item in decisions if type(number := item.get("note")) is int}
        valid_scope = not expected or (len(decisions) == len(expected) and covered == expected)
        reconstructed: set[int] = set()
        if draft_positions is not None:
            named = expected or ({int(number) for number in _NAMED_NOTE.findall(issue)} if _NOTE_PREFIX.match(issue) else set())
            if named:
                valid_scope, reconstructed = _draft_finding_scope(named, covered, draft_positions, unsupported_draft_notes or set())
                valid_scope = valid_scope and len(decisions) == len(named)
        if valid_scope and all(
            _valid_disposition(item, set(positions), issue, notes, primaries, prior_notes, sources,
                               draft_repair=draft_positions is not None, reconstruct_positions=reconstructed,
                               page_pairs=page_pairs) for item in decisions
        ):
            continue
        raise UnresolvedPriorFindings(
            f"Substantiate {key} for every affected note, with a changed claim or newly bound original evidence: {issue}")


def active_prior_findings(prior: dict[str, Any]) -> tuple[str, ...] | None:
    rejected = prior.get("rejected_proposal")
    if isinstance(rejected, dict):
        latest = issue_texts(rejected.get("findings"))
        if latest:
            return tuple(latest)
    return tuple(issue_texts(prior["prior_findings"])) if "prior_findings" in prior else None
