"""Persistent PDF highlights generated from grounded LLM Wiki citations."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path
from typing import Callable, Optional, Protocol, TypedDict

from sqlalchemy.orm import Session

from backend.domains.llm_wiki.pdf_ocr_geometry import REASONS, Scan, scan_page
from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK
from backend.config.logger_config import get_logger
from backend.data.db import get_engine_for_path
from backend.models.pdf_annotation import PdfAnnotation
from backend.services.context_vars import get_active_vault_path
from backend.utils.metadata_io import MetadataUnavailable, vault_file_snapshot
from backend.utils.open_values import iterable_values
from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, compact, flagged_hyphen_span, inferred_paragraph, index_page, occurrences, paragraph_span, plain_span_agrees_with_page_edge, reconcile_page_layout
from backend.domains.llm_wiki.pdf_highlight_selection import (
    MAX_HIGHLIGHTS_PER_PAGE,
    MAX_HIGHLIGHT_TEXT_FRACTION,
    highlight_priority,
)

logger = get_logger(__name__)

_ANNOTATION_COLOR = "#ffd400"
_MANAGED_PREFIX = "llm-wiki"
_ZOTERO_BLOB_PREFIX = "__ZOTERO_JSON__"


class _PdfTextPage(Protocol):

    def count_rects(self, start: int, count: int) -> int: ...

    def get_rect(self, index: int) -> tuple[float, float, float, float]: ...

    def close(self) -> object: ...

    def count_chars(self) -> int: ...

    def get_text_range(self, index: int = 0, count: int = -1) -> str: ...


class _PdfPage(Protocol):
    def get_textpage(self) -> _PdfTextPage: ...

    def get_height(self) -> float: ...

    def close(self) -> object: ...


class _PdfDocument(Protocol):
    def __len__(self) -> int: ...

    def __getitem__(self, page_index: int) -> _PdfPage: ...

    def close(self) -> object: ...


class _PdfiumModule(Protocol):
    def open_document(self, path: str) -> _PdfDocument: ...


class _PdfiumAdapter:
    def __init__(self, document_factory: Callable[[str], _PdfDocument]) -> None:
        self._document_factory = document_factory

    def open_document(self, path: str) -> _PdfDocument:
        return self._document_factory(path)


class _CitationCandidate(TypedDict):
    managed_key: str
    source_uri: str
    pdf_path: Path
    page: int
    quote: str
    context: str
    paragraph: int
    segment_id: str
    priority: float


PositionResolver = Callable[[Path, int, str], Optional[dict[str, object]]]


def _load_pdfium() -> _PdfiumModule:
    """Load the optional PDF adapter at the one untyped vendor boundary."""
    import pypdfium2  # type: ignore[import-untyped]

    return _PdfiumAdapter(pypdfium2.PdfDocument)


def _normalized_text(value: object) -> str:
    return " ".join(str(value or "").split()).strip()


def _search_queries(quote: str) -> list[str]:
    normalized = _normalized_text(quote)
    return [normalized] if normalized else []


def _managed_key(resource_id: str, citation: dict[str, object]) -> str:
    stable_value = "|".join(
        (
            str(citation.get("origin_id") or ""),
            str(citation.get("segment_id") or ""),
            _normalized_text(citation.get("quote")).casefold(),
        )
    )
    digest = hashlib.sha256(stable_value.encode("utf-8")).hexdigest()[:32]
    return f"{_MANAGED_PREFIX}:{resource_id}:{digest}"


def _page_span(page: _PdfTextPage, index: PageTextIndex, page_index: int, ordinal: int,
               context: str, quote: str, original: Callable[[int], str] | None) -> tuple[int, int] | None:
    if "\x02" in quote:
        from backend.domains.llm_wiki.pdf_quote_matching import control_hyphen_span
        from pypdfium2 import raw

        native = getattr(page, "raw", None)
        if native is None:
            return None
        return control_hyphen_span(index_page(page), quote, lambda pos: (
            raw.FPDFText_IsHyphen(native, pos) == 1 and raw.FPDFText_GetUnicode(native, pos) == 2))
    uncertain = "\ufffe" in index.text
    explicit_hyphen = "\u00ad" in quote
    raw_page = getattr(page, "raw", None)
    if (explicit_hyphen or (uncertain and "\u00ad" in context)) and original is not None and raw_page is not None:
        extracted = original(page_index)
        located = (ordinal, context) if ordinal else inferred_paragraph(extracted, context, quote)
        if located is not None:
            from pypdfium2 import raw
            match = flagged_hyphen_span(page, extracted, *located, quote,
                                        lambda position: raw.FPDFText_IsHyphen(raw_page, position) == 1)
            if match is not None:
                return match
    # An explicit marker must be verified at its exact native position. A
    # plain quote can still use the independently checked page index below.
    if explicit_hyphen:
        return None
    match = index.find(quote, context)
    if (original is not None and not ordinal and raw_page is not None
            and ((uncertain and "-" in quote) or (".sc" in quote and (uncertain or match is None)))):
        from backend.domains.llm_wiki.pdf_quote_matching import verified_layout_span
        from pypdfium2 import raw

        layout_span = verified_layout_span(index, original(page_index), context, quote,
                                           lambda pos: raw.FPDFText_IsHyphen(raw_page, pos) == 1)
        if layout_span is not None:
            return layout_span
    if uncertain and original is not None:
        extracted = original(page_index)
        spans = []
        for first, last in occurrences(index.text, compact(quote)):
            start = index.indices[first]
            span = (start, index.indices[last - 1] - start + 1)
            if plain_span_agrees_with_page_edge(page, extracted, quote, span, ordinal, context):
                spans.append(span)
        match = spans[0] if len(spans) == 1 else None
    if match is None and ordinal > 0 and original is not None:
        return paragraph_span(index, original(page_index), ordinal, context, quote)
    return match


def _find_quote_position_in_document(
    document: _PdfDocument,
    page_number: int,
    quote: str,
    context: str = "",
    page_indexes: dict[int, PageTextIndex] | None = None,
    original_page_text: Callable[[int], str] | None = None,
    paragraph: int = 0,
    scans: dict[int, Scan] | None = None,
    failures: dict[str, str] | None = None,
    candidate_key: str = "",
) -> Optional[dict[str, object]]:
    page_index = page_number - 1
    def fail(code: str) -> None:
        if failures is not None:
            failures[candidate_key] = code

    if page_index < 0 or page_index >= len(document):
        fail("page")
        return None
    page = document[page_index]
    text_page = page.get_textpage()
    try:
        for query in _search_queries(quote):
            cached = page_indexes.get(page_index) if page_indexes is not None else None
            if cached is None:
                cached = index_page(text_page)
                if "\ufffe" in cached.text and original_page_text is not None:
                    cached = reconcile_page_layout(text_page, cached, original_page_text(page_index))
                if page_indexes is not None:
                    page_indexes[page_index] = cached
            match = _page_span(text_page, cached, page_index, paragraph, context, quote, original_page_text)
            if not match:
                hits = occurrences(cached.text, compact(quote))
                if len(hits) > 1:
                    fail("ambiguous")
                elif not hits and len(cached.text) < 30:
                    # Same sparse-text threshold and raster as source extraction.
                    scan = scans.get(page_index) if scans is not None else None
                    if scan is None:
                        scan = scan_page(page)
                        if scans is not None:
                            scans[page_index] = scan
                    position, reason = scan.locate(page, page_index, query, context)
                    if reason:
                        fail(reason)
                    return position
                else:
                    fail("geometry" if hits else "missing")
                continue
            start, count = match
            rect_count = text_page.count_rects(start, count)
            rects = [
                [round(float(value), 3) for value in text_page.get_rect(index)]
                for index in range(rect_count)
            ]
            rects = [rect for rect in rects if rect[2] > rect[0] and rect[3] > rect[1]]
            if not rects:
                fail("geometry")
                continue
            page_height = float(page.get_height())
            top = max(0, int(page_height - max(rect[3] for rect in rects)))
            sort_index = "|".join(
                (
                    str(page_index)[:5].zfill(5),
                    str(start)[:6].zfill(6),
                    str(top)[:5].zfill(5),
                )
            )
            return {
                "page_index": page_index,
                "rects": rects,
                "sort_index": sort_index,
                "matched_text": query,
                "start": start,
                "count": count,
                "page_text_length": text_page.count_chars(),
            }
    finally:
        text_page.close()
        page.close()
    return None


def _original_page_reader(pdf_path: Path) -> Callable[[int], str]:
    from pypdf import PdfReader
    reader: PdfReader | None = None
    def read(page_index: int) -> str:
        nonlocal reader
        if reader is None:
            reader = PdfReader(str(pdf_path))
        return str(reader.pages[page_index].extract_text() or "")
    return read


def _find_quote_position(pdf_path: Path, page_number: int, quote: str) -> Optional[dict[str, object]]:
    """Resolve one citation to Zotero-compatible PDF coordinates."""
    pypdfium2 = _load_pdfium()
    with PDFIUM_LOCK, vault_file_snapshot(pdf_path, root=pdf_path.parent) as source:
        document = pypdfium2.open_document(str(source.path))
        try:
            return _find_quote_position_in_document(document, page_number, quote,
                                                    original_page_text=_original_page_reader(source.path))
        finally:
            document.close()


def _citation_candidates(
    notes: list[dict[str, object]],
    origins: list[dict[str, object]],
    resource_id: str,
) -> dict[str, _CitationCandidate]:
    origins_by_id = {
        str(origin.get("origin_id") or ""): origin
        for origin in origins
        if str(origin.get("kind") or "").lower() == "pdf"
    }
    candidates: dict[str, _CitationCandidate] = {}
    for note in notes:
        for citation in iterable_values(note.get("citations") or []):
            if not isinstance(citation, dict):
                continue
            origin = origins_by_id.get(str(citation.get("origin_id") or ""))
            locator = citation.get("locator") or {}
            quote = _normalized_text(citation.get("quote"))
            try:
                page_number = int(locator.get("page") or 0)
            except (TypeError, ValueError):
                page_number = 0
            # Page references for diagrams have no literal text to highlight.
            if not origin or not quote or page_number < 1 or locator.get("block") == "diagram":
                continue
            key = _managed_key(resource_id, citation)
            priority = highlight_priority(
                quote,
                str(note.get("title") or ""),
                str(note.get("body_md") or ""),
                primary=citation.get("segment_id") == note.get("source_segment_id"),
            )
            if key in candidates:
                candidates[key]["priority"] = max(candidates[key]["priority"], priority)
                continue
            original = next((segment for segment in iterable_values(origin.get("segments") or [])
                             if isinstance(segment, dict) and segment.get("id") == citation.get("segment_id")), {})
            origin_locator = original.get("locator")
            ordinal = locator.get("paragraph") if locator == origin_locator else None
            candidates[key] = {
                "managed_key": key,
                "source_uri": str(origin.get("_annotation_source_uri") or ""),
                "pdf_path": Path(str(origin.get("_annotation_pdf_path") or "")),
                "page": page_number,
                "quote": quote,
                "segment_id": str(citation.get("segment_id") or ""),
                "priority": priority,
                "context": str(original.get("text") or ""),
                "paragraph": ordinal if type(ordinal) is int else 0,
            }
    return candidates


def _zotero_annotation(
    candidate: _CitationCandidate,
    position: dict[str, object],
    *,
    created_at: Optional[dt.datetime] = None,
) -> dict[str, object]:
    now = dt.datetime.now(dt.timezone.utc)
    created = created_at or now
    if created.tzinfo is None:
        created = created.replace(tzinfo=dt.timezone.utc)
    return {
        "id": candidate["managed_key"],
        "type": "highlight",
        "color": _ANNOTATION_COLOR,
        "sortIndex": position["sort_index"],
        "pageLabel": str(candidate["page"]),
        "dateCreated": created.isoformat(),
        "dateModified": now.isoformat(),
        "authorName": "Gnosi Brain",
        "isAuthorNameAuthoritative": True,
        "text": candidate["quote"],
        "comment": "",
        "tags": [{"name": "Brain citation"}],
        "position": {
            "pageIndex": position["page_index"],
            "rects": position["rects"],
        },
    }


def _resolve_annotation_candidates(
    candidates: dict[str, _CitationCandidate],
    position_resolver: Optional[PositionResolver],
    failures: dict[str, str] | None = None,
) -> tuple[dict[str, tuple[_CitationCandidate, dict[str, object]]], list[str], set[str]]:
    """Resolve PDF geometry while reusing opened documents per attachment."""
    resolved: dict[str, tuple[_CitationCandidate, dict[str, object]]] = {}
    confirmed_misses: set[str] = set()
    reasons = failures if failures is not None else {}
    scans: dict[str, dict[int, Scan]] = {}
    warnings: list[str] = []
    documents: dict[str, _PdfDocument] = {}
    indexes: dict[str, dict[int, PageTextIndex]] = {}
    original_readers: dict[str, Callable[[int], str]] = {}
    sources = ExitStack()
    resolver: PositionResolver
    if position_resolver is None:
        pypdfium2 = _load_pdfium()

        def cached_resolver(
            pdf_path: Path, page_number: int, quote: str
        ) -> Optional[dict[str, object]]:
            path_key = str(pdf_path)
            document = documents.get(path_key)
            if document is None:
                source = sources.enter_context(vault_file_snapshot(pdf_path, root=pdf_path.parent))
                document = pypdfium2.open_document(str(source.path))
                sources.callback(document.close)
                documents[path_key] = document
                original_readers[path_key] = _original_page_reader(source.path)
            return _find_quote_position_in_document(document, page_number, quote, candidate["context"],
                                                    indexes.setdefault(path_key, {}), original_readers[path_key],
                                                    candidate["paragraph"], scans.setdefault(path_key, {}), reasons, key)

        resolver = cached_resolver
    else:
        resolver = position_resolver

    try:
        for key, candidate in candidates.items():
            pdf_path = candidate["pdf_path"]
            if not candidate["source_uri"] or not pdf_path.is_file():
                reasons[key] = "unavailable"
                warnings.append(f"[pdf:unavailable] {REASONS['unavailable']} · {candidate['page']} · {candidate['quote'][:80]}")
                continue
            try:
                position = resolver(pdf_path, candidate["page"], candidate["quote"])
            except MetadataUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("llm_wiki PDF citation geometry failed: %s", exc)
                reasons[key] = "geometry"
                position = None
            else:
                if position is None and reasons.get(key, "missing") in {"page", "missing", "ambiguous", "ocr_missing", "ocr_ambiguous"}:
                    confirmed_misses.add(key)
            if position:
                resolved[key] = (candidate, position)
            else:
                code = reasons.setdefault(key, "missing")
                warnings.append(f"[pdf:{code}] {REASONS[code]} · {candidate['page']} · {candidate['quote'][:80]}")
    finally:
        sources.close()
    return resolved, warnings, confirmed_misses


def _select_annotation_highlights(
    resolved: dict[str, tuple[_CitationCandidate, dict[str, object]]],
) -> dict[str, tuple[_CitationCandidate, dict[str, object]]]:
    """Choose a few relevant spans without equating evidence coverage to ink.

    Limits are ceilings, never quotas. A page can have no suitable highlight.
    Coordinates eliminate overlaps even when two notes cite the same passage
    under different segment identities. Whole quotations and caveats survive.
    """
    pages: dict[tuple[str, int], list[tuple[str, _CitationCandidate, dict[str, object]]]] = {}
    for key, (candidate, position) in resolved.items():
        pages.setdefault((candidate["source_uri"], candidate["page"]), []).append(
            (key, candidate, position)
        )
    selected: dict[str, tuple[_CitationCandidate, dict[str, object]]] = {}
    for items in pages.values():
        lengths = [position.get("page_text_length") for _, _, position in items]
        page_length = max((length for length in lengths if isinstance(length, int)), default=0)
        if not page_length:
            # Injected geometry adapters may only provide rectangles. Original
            # contexts and distinct evidence give a conservative lower bound.
            page_length = max(
                max(len(candidate["context"]) for _, candidate, _ in items),
                sum(len(quote) for quote in {candidate["quote"] for _, candidate, _ in items}),
            )
        budget = int(page_length * MAX_HIGHLIGHT_TEXT_FRACTION)
        kept: list[tuple[_CitationCandidate, dict[str, object]]] = []
        used = 0
        for key, candidate, position in sorted(
            items, key=lambda item: (-item[1]["priority"], str(item[2]["sort_index"]), item[0])
        ):
            if candidate["priority"] <= 0 or used + len(candidate["quote"]) > budget:
                continue
            if any(
                candidate["segment_id"] == previous["segment_id"]
                or _positions_overlap(position, previous_position)
                for previous, previous_position in kept
            ):
                continue
            selected[key] = (candidate, position)
            kept.append((candidate, position))
            used += len(candidate["quote"])
            if len(kept) == MAX_HIGHLIGHTS_PER_PAGE:
                break
    return selected


def _positions_overlap(left: dict[str, object], right: dict[str, object]) -> bool:
    for a in iterable_values(left.get("rects") or []):
        for b in iterable_values(right.get("rects") or []):
            if (isinstance(a, (list, tuple)) and isinstance(b, (list, tuple))
                    and min(a[2], b[2]) > max(a[0], b[0])
                    and min(a[3], b[3]) > max(a[1], b[1])):
                return True
    return False


def _annotation_session(session: Optional[Session]) -> tuple[Session, bool]:
    """Return the injected session or open one for the active vault."""
    if session is not None:
        return session, False
    vault_path = get_active_vault_path()
    if vault_path is None:
        from backend.data.db import VaultNotConfiguredError

        raise VaultNotConfiguredError(
            "No vault configured. Please set DIGITAL_BRAIN_VAULT_PATH environment variable "
            "or configure a vault path in the application settings."
        )
    _engine, session_factory = get_engine_for_path(vault_path)
    return session_factory(), True


def _upsert_resolved_annotations(
    session: Session,
    resolved: dict[str, tuple[_CitationCandidate, dict[str, object]]],
    existing_by_key: dict[str, PdfAnnotation],
) -> tuple[int, int]:
    """Create or update all resolved managed annotations."""
    created = 0
    updated = 0
    for key, (candidate, position) in resolved.items():
        item = existing_by_key.get(key)
        payload = _zotero_annotation(
            candidate,
            position,
            created_at=item.created_at if item is not None else None,
        )
        blob = _ZOTERO_BLOB_PREFIX + json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if item is None:
            item = PdfAnnotation(managed_key=key)
            session.add(item)
            created += 1
        else:
            updated += 1
        item.source_uri = candidate["source_uri"]
        item.page = candidate["page"]
        item.type = "highlight"
        item.color = _ANNOTATION_COLOR
        item.rects_json = None
        item.text = candidate["quote"]
        item.comment = blob
        item.tags = "gnosi:llm-wiki"
    return created, updated


def _persist_managed_annotations(
    session: Session,
    resource_id: str,
    desired_keys: set[str],
    partial: bool,
    resolved: dict[str, tuple[_CitationCandidate, dict[str, object]]],
) -> tuple[int, int, int]:
    """Apply one transaction and return created, updated and removed counts."""
    prefix = f"{_MANAGED_PREFIX}:{resource_id}:"
    existing_items = (
        session.query(PdfAnnotation).filter(PdfAnnotation.managed_key.like(f"{prefix}%")).all()
    )
    existing_by_key = {str(item.managed_key): item for item in existing_items if item.managed_key}
    if partial:
        # A partial plan cannot replace previous evidence. Keep the existing
        # selection on populated pages so repeated publications cannot pile up ink.
        occupied = {(item.source_uri, item.page) for item in existing_items}
        desired_keys.update(existing_by_key)
        resolved = {key: pair for key, pair in resolved.items()
                    if key not in existing_by_key and (pair[0]["source_uri"], pair[0]["page"]) not in occupied}
    created, updated = _upsert_resolved_annotations(
        session,
        resolved,
        existing_by_key,
    )
    removed = 0
    for item in existing_items:
        if item.managed_key not in desired_keys:
            session.delete(item)
            removed += 1
    session.commit()
    return created, updated, removed


def _reading_citation_geometry(
    notes: list[dict[str, object]], origins: list[dict[str, object]],
    failures: dict[str, str] | None = None,
) -> tuple[list[dict[str, _CitationCandidate]], set[str], set[str]]:
    """Resolve each original segment in the batch with the same PDF highlight matcher."""
    segments = {str(segment["id"]): (origin, segment) for origin in origins
                for segment in iterable_values(origin.get("segments") or []) if isinstance(segment, dict)}
    groups = []
    for note in notes:
        citations = []
        for citation in iterable_values(note.get("citations") or []):
            if not isinstance(citation, dict):
                continue
            original = segments.get(str(citation.get("segment_id")))
            if original is not None:
                origin, segment = original
                citations.append({**citation, "origin_id": origin["origin_id"], "locator": segment["locator"]})
        groups.append(_citation_candidates([{"citations": citations}], origins, "reading-review"))
    candidates = {key: value for group in groups for key, value in group.items()}
    if not candidates:
        return groups, set(), set()
    with PDFIUM_LOCK:
        resolved, _, misses = _resolve_annotation_candidates(candidates, None, failures)
    return groups, set(resolved), misses


def reading_pdf_quote_excerpts(
    evidence: list[dict[str, object]], origins: list[dict[str, object]],
    retained: list[tuple[str, str]] | None = None,
) -> dict[str, dict[str, list[tuple[int, int]]]]:
    """Discover literal alternatives without writing annotations or changing the source."""
    from backend.domains.llm_wiki.pdf_review_excerpts import verified_excerpts

    def locate(choices: list[tuple[str, str]]) -> list[bool | None]:
        notes: list[dict[str, object]] = [
            {"citations": [{"segment_id": segment, "quote": quote}]} for segment, quote in choices]
        groups, resolved, misses = _reading_citation_geometry(notes, origins)
        checked = resolved | misses
        return [resolved.issuperset(group) if group and checked.issuperset(group) else None for group in groups]

    return verified_excerpts(evidence, locate, retained)


def reading_citation_issues(
    notes: list[dict[str, object]], origins: list[dict[str, object]],
) -> list[list[str]]:
    """Check full PDF geometry before review accepts notes, without writing highlights."""
    failures: dict[str, str] = {}
    groups, resolved, _ = _reading_citation_geometry(notes, origins, failures)
    return [[f"[pdf:{failures[key]}] {REASONS[failures[key]]} PDF citation on page {item['page']} cannot be located as one complete, unambiguous highlight: "
             f"{item['quote']!r}. Select a meaningful exact original quote that can be located, or remove this"
             " redundant citation while retaining the note's substantive evidence. Do not discard the idea"
             " or invent evidence to bypass this check."
             for key, item in group.items() if key not in resolved] for group in groups]


def sync_generated_pdf_annotations(
    notes: list[dict[str, object]],
    origins: list[dict[str, object]],
    resource_id: str,
    *,
    partial: bool = False,
    session: Optional[Session] = None,
    position_resolver: Optional[PositionResolver] = None,
) -> dict[str, object]:
    """Keep sparse key-idea highlights while retaining all evidence in the notes."""
    if partial:
        notes = [note for note in notes if note.get("review_status") in ("validated", "joint_validated")]
    candidates = _citation_candidates(notes, origins, resource_id)
    with PDFIUM_LOCK:
        matched, warnings, misses = _resolve_annotation_candidates(candidates, position_resolver)
    resolved = _select_annotation_highlights(matched)
    # Do not retain a previously guessed prefix highlight when full evidence
    # matching now fails. Unavailable attachments preserve prior annotations.
    desired_keys = set(resolved) | {key for key, item in candidates.items()
                                    if key not in matched and key not in misses}
    active_session, owns_session = _annotation_session(session)
    try:
        created, updated, removed = _persist_managed_annotations(
            active_session,
            resource_id,
            desired_keys,
            partial,
            resolved,
        )
    except Exception:
        active_session.rollback()
        raise
    finally:
        if owns_session:
            active_session.close()

    return {
        "created": created,
        "updated": updated,
        "removed": removed,
        "matched": len(matched),
        "requested": len(candidates),
        "citation_matches": len(matched),
        "selected": len(resolved),
        "warnings": warnings,
    }
