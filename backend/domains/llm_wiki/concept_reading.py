"""Three-phase concept-centered reading engine.

Phase 0: Chapter/major-section windowing with compact indexed spans (S1..Sn).
Phase 1: Chapter comprehension and candidate idea extraction with grouped spans.
Phase 2: Single global N-to-1 editorial architecture pass (deduplication, example
         absorption, real drops, wikilink planning).
Phase 3: Autonomous note drafting (self-contained prose + grouped verbatim
         citations) and high-level semantic fidelity review.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from backend.domains.llm_wiki import resource_thesis
from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.pdf_quote_matching import compact, occurrences
from backend.domains.llm_wiki.reading_action_contracts import configured_field, validate_note_dimensions
from backend.domains.llm_wiki.reading_granularity import normalize_granularity
from backend.domains.llm_wiki.reading_identity import reading_identity
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.semantic_contracts import TEXT, TEXTS, dimension_schema, fields, obj, validate_schema
from backend.domains.llm_wiki.source_structure import section_path

CONCEPT_ENGINE_VERSION = 1

_DEFAULT_MAX_WINDOW_TOKENS = 18_000
_MIN_WINDOW_TOKENS = 4_000
_MIN_SECTION_FLUSH_TOKENS = 900
_MAX_DRAFT_BATCH_NOTES = 6
_MAX_REVIEW_BATCH_NOTES = 6
_MAX_CITATIONS_PER_NOTE: dict[str, int] = {
    "essential": 6,
    "balanced": 8,
    "exhaustive": 12,
}
_PERIPHERAL_SECTION_RE = (
    "epílogo", "epilogo", "epilogue", "epíleg",
    "prólogo", "prologo", "prologue", "pròleg",
    "prefacio", "preface", "prefaci",
    "introducción", "introduccion", "introduction", "introducció",
    "resumen", "sinopsis", "contraportada",
)

_GRANULARITY_CHAPTER_GUIDANCE: dict[str, str] = {
    "essential": (
        "Granularity: essential. Extract ONLY 1 to 3 core theses, overarching frameworks, or decisive conclusions "
        "for this chapter. Absorb supporting examples, anecdotes, and restatements as supporting spans inside the "
        "thesis they illustrate; omit pure filler or transitions."
    ),
    "balanced": (
        "Granularity: balanced. Extract 3 to 8 independently useful ideas for this chapter — NEVER one idea per "
        "paragraph. Group every supporting argument, qualification, exception, and illustrative example from the "
        "chapter under the single principle they explain. Separate two ideas only if a reader could apply or "
        "understand one independently of the other."
    ),
    "exhaustive": (
        "Granularity: exhaustive. Retain every distinct substantive claim, nuance, and conditional qualification "
        "in this chapter, while STILL grouping repeated explanations and supporting evidence under the single "
        "claim they support rather than creating duplicate entries."
    ),
}


@dataclass(frozen=True)
class IndexedSpan:
    span_id: str
    segment_id: str
    origin_id: str
    origin_label: str
    origin_kind: str
    order: int
    text: str
    locator: dict[str, object]
    segment: dict[str, object]


@dataclass(frozen=True)
class ChapterWindow:
    window_id: str
    index: int
    title: str
    spans: tuple[IndexedSpan, ...]
    prose_tokens: int


def _prose_tokens(text: str) -> int:
    return max(1, (len(text.strip()) + 3) // 4)


def _top_section_key(origin_id: str, locator: dict[str, object]) -> tuple[str, ...]:
    path = section_path(locator)
    if path:
        # Respect Part > Chapter hierarchy (depth <= 2) without splitting on deep H3/H4 subheadings.
        depth = 2 if len(path) >= 2 else 1
        return (origin_id, *(str(node.get("key") or node.get("title") or "") for node in path[:depth]))
    label = str(locator.get("chapter") or locator.get("section") or "")
    return (origin_id, label)


def _section_display(locator: dict[str, object]) -> str:
    path = section_path(locator)
    if path:
        return " > ".join(str(node.get("title") or "") for node in path if node.get("title"))
    return str(locator.get("chapter") or locator.get("section") or "")


def _span_header(span: IndexedSpan) -> str:
    parts = [span.span_id]
    page = span.locator.get("page")
    if isinstance(page, int):
        parts.append(f"p. {page}")
    section = _section_display(span.locator)
    if section:
        parts.append(section)
    return "[" + " | ".join(parts) + "]"


def format_window_passages(spans: tuple[IndexedSpan, ...] | list[IndexedSpan]) -> str:
    return "\n\n".join(f"{_span_header(span)}\n{span.text}" for span in spans)


def build_chapter_windows(
    origins: list[dict[str, object]],
    *,
    input_budget: int,
) -> tuple[list[ChapterWindow], dict[str, IndexedSpan]]:
    """Group source segments into chapter/major-section windows with compact S1..Sn IDs."""
    max_tokens = min(_DEFAULT_MAX_WINDOW_TOKENS, max(_MIN_WINDOW_TOKENS, input_budget // 3))
    all_spans: list[IndexedSpan] = []
    span_index = 0
    for origin in origins:
        origin_id = str(origin.get("origin_id") or "")
        origin_label = str(origin.get("label") or origin.get("kind") or "")
        origin_kind = str(origin.get("kind") or "")
        for idx, raw_segment in enumerate(records(origin.get("segments")), 1):
            text = str(raw_segment.get("text") or "").strip()
            if not text:
                continue
            span_index += 1
            locator = record(raw_segment.get("locator"))
            raw_order = raw_segment.get("order")
            order = raw_order if isinstance(raw_order, int) else idx
            all_spans.append(
                IndexedSpan(
                    span_id=f"S{span_index}",
                    segment_id=str(raw_segment.get("id") or f"seg-{span_index}"),
                    origin_id=origin_id,
                    origin_label=origin_label,
                    origin_kind=origin_kind,
                    order=order,
                    text=str(raw_segment.get("text") or ""),
                    locator=locator,
                    segment=raw_segment,
                )
            )

    spans_by_id = {span.span_id: span for span in all_spans}
    if not all_spans:
        return [], spans_by_id

    windows: list[ChapterWindow] = []
    current: list[IndexedSpan] = []
    current_tokens = 0
    current_section: tuple[str, ...] | None = None

    def flush() -> None:
        nonlocal current, current_tokens, current_section
        if not current:
            return
        idx = len(windows) + 1
        title = _section_display(current[0].locator) or current[0].origin_label or f"Window {idx}"
        windows.append(
            ChapterWindow(
                window_id=f"W{idx}",
                index=idx,
                title=title,
                spans=tuple(current),
                prose_tokens=current_tokens,
            )
        )
        current = []
        current_tokens = 0
        current_section = None

    for span in all_spans:
        sec_key = _top_section_key(span.origin_id, span.locator)
        tokens = _prose_tokens(span.text)
        if current and (
            current_tokens + tokens > max_tokens
            or (
                sec_key != current_section
                and (
                    sec_key[0] != (current_section[0] if current_section else "")
                    or current_tokens >= _MIN_SECTION_FLUSH_TOKENS
                )
            )
        ):
            flush()
        current.append(span)
        current_tokens += tokens
        if current_section is None:
            current_section = sec_key
    flush()
    return windows, spans_by_id


def _compact_with_indices(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    indices: list[int] = []
    for idx, ch in enumerate(text):
        if not ch.isspace() and ch != "\u00ad":
            chars.append(ch.casefold())
            indices.append(idx)
    return "".join(chars), indices


def _match_verbatim_slice(source_text: str, quote: str) -> str | None:
    cleaned = quote.strip()
    if not cleaned:
        return None
    if cleaned in source_text:
        return cleaned
    needle = compact(cleaned)
    if len(needle) < 6:
        return None
    haystack, indices = _compact_with_indices(source_text)
    hits = occurrences(haystack, needle)
    if not hits:
        return None
    start_pos, end_pos = hits[0]
    raw_start = indices[start_pos]
    raw_end = indices[end_pos - 1] + 1
    return source_text[raw_start:raw_end]


def bind_span_quote(
    span_id: str,
    quote: str,
    spans_by_id: dict[str, IndexedSpan],
    fallback_span_ids: tuple[str, ...] | list[str] = (),
) -> tuple[IndexedSpan, str] | None:
    """Bind a model quote deterministically to an exact verbatim slice of the source."""
    primary = spans_by_id.get(span_id)
    if primary is not None:
        matched = _match_verbatim_slice(primary.text, quote)
        if matched is not None:
            return primary, matched

    if fallback_span_ids:
        ordered_candidates: list[str] = []
        if span_id in fallback_span_ids:
            pos = list(fallback_span_ids).index(span_id)
            for delta in (-1, 1, -2, 2):
                neighbour = pos + delta
                if 0 <= neighbour < len(fallback_span_ids):
                    ordered_candidates.append(fallback_span_ids[neighbour])
        for candidate_id in ordered_candidates:
            candidate = spans_by_id.get(candidate_id)
            if candidate is None:
                continue
            matched = _match_verbatim_slice(candidate.text, quote)
            if matched is not None:
                return candidate, matched
    return None


def _chapter_schema(valid_span_ids: list[str]) -> dict[str, Any]:
    span_ref = obj({
        "span_id": {"type": "string", "enum": valid_span_ids},
        "role": {"type": "string", "enum": ["thesis", "argument", "qualification", "example", "counterexample"]},
        "quote": TEXT,
    })
    idea_item = obj({
        "title": TEXT,
        "claim": TEXT,
        "context_needed": TEXT,
        "spans": {"type": "array", "minItems": 1, "items": span_ref},
    })
    return obj({
        "chapter_thesis": TEXT,
        "candidate_ideas": {"type": "array", "items": idea_item},
    })


def _architecture_schema(valid_candidate_ids: list[str]) -> dict[str, Any]:
    note_plan = obj({
        "plan_id": TEXT,
        "title": TEXT,
        "candidate_ids": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "enum": valid_candidate_ids},
        },
        "editorial_focus": TEXT,
        "absorbed_examples": {"type": "string"},
        "related_plan_ids": {"type": "array", "items": TEXT},
    })
    dropped_item = obj({
        "candidate_id": {"type": "string", "enum": valid_candidate_ids},
        "reason": TEXT,
    })
    return obj({
        "global_summary": TEXT,
        "note_plans": {"type": "array", "items": note_plan},
        "dropped_candidates": {"type": "array", "items": dropped_item},
    })


def _draft_batch_schema(
    valid_plan_ids: list[str],
    valid_span_ids: list[str],
    dimensions: list[dict[str, object]],
) -> dict[str, Any]:
    citation_item = obj({
        "span_id": {"type": "string", "enum": valid_span_ids},
        "quote": TEXT,
    })
    note_props: dict[str, Any] = {
        "plan_id": {"type": "string", "enum": valid_plan_ids},
        "title": TEXT,
        "body_md": TEXT,
        "citations": {"type": "array", "minItems": 1, "items": citation_item},
        "properties": dimension_schema(fields(dimensions)),
    }
    if any(spec.get("role") == "idea_type" for spec in dimensions):
        note_props["classification_reason"] = TEXT
    return obj({
        "notes": {"type": "array", "minItems": 1, "maxItems": len(valid_plan_ids), "items": obj(note_props)},
    })


def _review_batch_schema(note_count: int) -> dict[str, Any]:
    decision = obj({
        "note_index": {"type": "integer", "minimum": 1, "maximum": note_count},
        "status": {"type": "string", "enum": ["ok", "revise", "merge_into"]},
        "target_note": {"anyOf": [{"type": "integer", "minimum": 1, "maximum": note_count}, {"type": "null"}]},
        "revised_title": {"anyOf": [TEXT, {"type": "null"}]},
        "revised_body_md": {"anyOf": [TEXT, {"type": "null"}]},
        "reason": TEXT,
    })
    return obj({
        "decisions": {"type": "array", "minItems": note_count, "maxItems": note_count, "items": decision},
    })


def _map_properties(
    raw_properties: object,
    dimensions: list[dict[str, object]],
) -> dict[str, object]:
    prop_specs = fields(dimensions)
    if not isinstance(raw_properties, dict):
        return {}
    mapped: dict[str, object] = {}
    for spec, dim in zip(prop_specs, dimensions, strict=True):
        alias = str(spec["field_id"])
        real_id = str(configured_field(dim)["field_id"])
        if alias in raw_properties:
            mapped[real_id] = raw_properties[alias]
    return mapped


def _citation_record(span: IndexedSpan, quote: str) -> dict[str, object]:
    record_item: dict[str, object] = {
        "segment_id": span.segment_id,
        "quote": quote,
    }
    if type(span.locator.get("char_start")) is int and type(span.locator.get("char_end")) is int:
        record_item["source_locator"] = deepcopy(span.locator)
    return record_item


def _dedupe_citations(
    citations: list[dict[str, object]],
    order_by_segment: dict[str, tuple[str, int]],
    *,
    max_items: int = 0,
) -> list[dict[str, object]]:
    seen: set[tuple[str, str]] = set()
    unique: list[dict[str, object]] = []
    for citation in citations:
        seg_id = str(citation.get("segment_id") or "")
        quote = str(citation.get("quote") or "").strip()
        if not seg_id or not quote:
            continue
        key = (seg_id, compact(quote))
        if key in seen:
            continue
        seen.add(key)
        unique.append(citation)
    unique.sort(key=lambda item: order_by_segment.get(str(item.get("segment_id") or ""), ("", 0)))
    if max_items > 0 and len(unique) > max_items:
        # Sample evenly across the ordered span list so multi-chapter evidence stays represented.
        step = (len(unique) - 1) / float(max_items - 1)
        chosen_indices = sorted({round(i * step) for i in range(max_items)})
        unique = [unique[i] for i in chosen_indices]
    return unique


def _is_peripheral_span(span: IndexedSpan, resource_title: str) -> bool:
    path = section_path(span.locator)
    page = span.locator.get("page")
    if isinstance(page, int) and page <= 6:
        if not path:
            return True
        leaf = str(path[-1].get("title") or "").strip().casefold()
        res_norm = resource_title.strip().casefold()
        if leaf and res_norm and (leaf in res_norm or res_norm.startswith(leaf)):
            return True
    for node in path:
        title_cf = str(node.get("title") or "").strip().casefold()
        if any(title_cf == p or title_cf.startswith(p + " ") for p in _PERIPHERAL_SECTION_RE):
            return True
    return False


def _repair_orphan_subsection_path(
    clean_path: list[dict[str, object]],
    segment_to_span: dict[str, IndexedSpan],
) -> list[dict[str, object]]:
    """Attach a root-level numbered subsection bookmark (e.g. '11.4 ...') under its parent chapter ('11 ...')."""
    if len(clean_path) != 1:
        return clean_path
    title = str(clean_path[0].get("title") or "").strip()
    prefix = title.split(" ", 1)[0]
    if "." not in prefix:
        return clean_path
    chapter_num = prefix.split(".", 1)[0]
    if not chapter_num.isdigit():
        return clean_path
    chapter_prefix = f"{chapter_num} "
    best: list[dict[str, object]] | None = None
    for sp in segment_to_span.values():
        sp_path = section_path(sp.locator)
        for idx, node in enumerate(sp_path):
            node_title = str(node.get("title") or "").strip()
            if node_title.startswith(chapter_prefix):
                candidate = list(sp_path[: idx + 1])[:2]
                if best is None or len(candidate) > len(best):
                    best = candidate
                break
    return best if best else clean_path


def choose_anchor_and_section_path(
    citations: list[dict[str, object]],
    segment_to_span: dict[str, IndexedSpan],
    resource_title: str,
) -> tuple[str, list[dict[str, object]]]:
    """Anchor a merged note to its dominant body chapter rather than front-matter blurbs,
    and cap index section depth to Part > Chapter (<= 2) to avoid orphan leaf subheadings.
    """
    cited_spans = [
        segment_to_span[str(c.get("segment_id") or "")]
        for c in citations
        if str(c.get("segment_id") or "") in segment_to_span
    ]
    if not cited_spans:
        first_seg = str(citations[0].get("segment_id") or "") if citations else ""
        return first_seg, []

    body_spans = [sp for sp in cited_spans if not _is_peripheral_span(sp, resource_title)]
    pool = body_spans if body_spans else cited_spans

    groups: dict[tuple[str, ...], list[IndexedSpan]] = {}
    for sp in pool:
        path = section_path(sp.locator)
        chap_path = path[: min(2, len(path))]
        key = (sp.origin_id, *(str(n.get("key") or "") for n in chap_path))
        groups.setdefault(key, []).append(sp)

    best_key = max(
        groups,
        key=lambda k: (len(groups[k]), -groups[k][0].order),
    )
    winning_spans = sorted(groups[best_key], key=lambda sp: sp.order)
    anchor_span = winning_spans[0]

    paths = [section_path(sp.locator) for sp in winning_spans if section_path(sp.locator)]
    if not paths:
        return anchor_span.segment_id, []
    common = list(paths[0][:2])
    for other in paths[1:]:
        trimmed = other[:2]
        prefix_len = 0
        for a, b in zip(common, trimmed, strict=False):
            if a.get("key") != b.get("key"):
                break
            prefix_len += 1
        common = common[:prefix_len]
    resolved = common or list(paths[0][:1])
    return anchor_span.segment_id, _repair_orphan_subsection_path(resolved, segment_to_span)


class ConceptReader:
    """Three-phase concept-centered reading orchestrator."""

    def __init__(self, reader: ContextualReader) -> None:
        self.reader = reader
        self.deps = reader.dependencies
        self.granularity = normalize_granularity(reader.granularity)
        self.windows, self.spans_by_id = build_chapter_windows(
            reader.origins,
            input_budget=reader.budget,
        )
        self.segment_to_span = {span.segment_id: span for span in self.spans_by_id.values()}
        self.identity = reading_identity(
            self.deps.execution_revision,
            reader.chunks,
            reader.dimensions,
            reader.brain_index,
            granularity=self.granularity,
        )
        self.state: dict[str, Any] = {
            "engine": "concept",
            "version": CONCEPT_ENGINE_VERSION,
            "identity": self.identity,
            "granularity": self.granularity,
            "language": reader.language,
            "chapters": {},
            "architecture": None,
            "draft_batches": {},
            "review_batches": {},
            "models": [],
            "completed": False,
        }
        self._restore_checkpoint()

    def _restore_checkpoint(self) -> None:
        resolve_candidates = self.deps.resume_candidates
        candidates = (
            [self.reader.resume_job_id]
            if resolve_candidates is None
            else resolve_candidates(self.reader.resume_job_id)
        ) if self.reader.resume_job_id else []
        for candidate in candidates:
            saved = self.deps.load_checkpoint(candidate, "concept-state")
            if (
                isinstance(saved, dict)
                and saved.get("engine") == "concept"
                and saved.get("version") == CONCEPT_ENGINE_VERSION
                and saved.get("identity") == self.identity
            ):
                self.state = deepcopy(saved)
                self.reader.models.extend(str(m) for m in saved.get("models", []) if m)
                return

    def save(self) -> None:
        self.state["models"] = list(dict.fromkeys(self.reader.models))
        if self.reader.job_id:
            self.deps.save_checkpoint(self.reader.job_id, "concept-state", self.state)
            self.deps.update_job(
                self.reader.job_id,
                chunks_done=len(self.state["chapters"]),
                reading_engine="concept",
            )

    def _ask(
        self,
        key: str,
        phase: str,
        payload: dict[str, object],
        schema: dict[str, Any],
        validate: Any,
        *,
        use_reviewer: bool = False,
    ) -> dict[str, object]:
        reviewer = getattr(self.deps, "reviewer", None) if use_reviewer else None
        result = self.reader.ask(
            key,
            phase,
            {"reading_engine": "concept", **payload, "output_schema": schema},
            validate,
            schema,
            executor=reviewer,
        )
        self.save()
        return result

    def _phase1_extract_chapters(self) -> list[dict[str, Any]]:
        self.reader.phase("planning", 12)
        total = max(1, len(self.windows))
        for idx, window in enumerate(self.windows, 1):
            if window.window_id not in self.state["chapters"]:
                valid_ids = [span.span_id for span in window.spans]
                schema = _chapter_schema(valid_ids)
                passages_text = format_window_passages(window.spans)
                payload: dict[str, object] = {
                    "window_id": window.window_id,
                    "chapter_title": window.title,
                    "granularity": self.granularity,
                    "passages": passages_text,
                    "instruction": (
                        f"Read this complete section/chapter ({window.title}) in reading order and extract its "
                        "substantive ideas. "
                        + _GRANULARITY_CHAPTER_GUIDANCE[self.granularity]
                        + " Write chapter_thesis, titles, claims, and context_needed in "
                        + self.reader.language
                        + ". For every idea, group ALL supporting spans from this chapter that develop, qualify, "
                        "or illustrate that same idea (use roles: thesis, argument, qualification, example, "
                        "counterexample). Every quote MUST be an exact, verbatim substring of the named span_id — "
                        "never translate, paraphrase, or invent a quote. Keep distinct voices and attribution clear: "
                        "never attribute a criticized opponent or hypothetical example to the author's own position. "
                        "Ignore covers, copyright metadata, table of contents, and pure navigation filler."
                    ),
                }

                def _validate(answer: dict[str, object], s: dict[str, Any] = schema) -> None:
                    validate_schema(answer, s)

                answer = self._ask(
                    f"concept-chapter-{window.window_id}",
                    "concept-extract",
                    payload,
                    schema,
                    _validate,
                )
                bound_ideas: list[dict[str, Any]] = []
                for raw_idea in records(answer.get("candidate_ideas")):
                    bound_spans: list[dict[str, str]] = []
                    for raw_span in records(raw_idea.get("spans")):
                        matched = bind_span_quote(
                            str(raw_span.get("span_id") or ""),
                            str(raw_span.get("quote") or ""),
                            self.spans_by_id,
                            valid_ids,
                        )
                        if matched is not None:
                            span_obj, exact_quote = matched
                            bound_spans.append({
                                "span_id": span_obj.span_id,
                                "role": str(raw_span.get("role") or "thesis"),
                                "quote": exact_quote,
                            })
                    if not bound_spans:
                        self.reader.warnings.append(
                            f"Skipped ungrounded candidate idea in {window.title}: {raw_idea.get('title')}"
                        )
                        continue
                    bound_ideas.append({
                        "window_id": window.window_id,
                        "chapter_title": window.title,
                        "title": str(raw_idea["title"]).strip(),
                        "claim": str(raw_idea["claim"]).strip(),
                        "context_needed": str(raw_idea["context_needed"]).strip(),
                        "spans": bound_spans,
                    })
                self.state["chapters"][window.window_id] = {
                    "window_id": window.window_id,
                    "chapter_title": window.title,
                    "chapter_thesis": str(answer.get("chapter_thesis") or "").strip(),
                    "candidate_ideas": bound_ideas,
                }
                self.save()
            self.reader.phase("planning", 12 + round(33 * idx / total))

        candidates: list[dict[str, Any]] = []
        counter = 0
        for window in self.windows:
            chapter = self.state["chapters"].get(window.window_id) or {}
            for idea in records(chapter.get("candidate_ideas")):
                counter += 1
                candidates.append({"candidate_id": f"C{counter}", **idea})
        return candidates

    def _phase2_editorial_architecture(self, candidates: list[dict[str, Any]]) -> dict[str, Any]:
        self.reader.phase("planning", 48)
        if not candidates:
            raise RuntimeError("No grounded substantive ideas were extracted from the source")
        saved_arch = self.state.get("architecture")
        if isinstance(saved_arch, dict) and saved_arch.get("note_plans"):
            return saved_arch

        valid_candidate_ids = [str(c["candidate_id"]) for c in candidates]
        schema = _architecture_schema(valid_candidate_ids)
        chapter_theses = [
            {
                "window_id": w.window_id,
                "chapter_title": w.title,
                "chapter_thesis": (self.state["chapters"].get(w.window_id) or {}).get("chapter_thesis", ""),
            }
            for w in self.windows
        ]
        compact_candidates = [
            {
                "candidate_id": c["candidate_id"],
                "chapter": c["chapter_title"],
                "title": c["title"],
                "claim": c["claim"],
                "context_needed": c["context_needed"],
                "spans": [
                    {"span_id": s["span_id"], "role": s["role"], "quote_preview": str(s["quote"])[:180]}
                    for s in records(c.get("spans"))
                ],
            }
            for c in candidates
        ]
        brain_titles = [
            str(entry.get("title") or "").strip()
            for entry in self.reader.brain_index[:40]
            if str(entry.get("title") or "").strip()
        ]
        payload: dict[str, object] = {
            "granularity": self.granularity,
            "chapter_theses": chapter_theses,
            "candidate_ideas": compact_candidates,
            "existing_brain_titles": brain_titles,
            "instruction": (
                "Act as the chief editor of this complete resource. Review ALL candidate_ideas across all chapters "
                "and design the final set of autonomous, non-repetitive reading notes in "
                + self.reader.language
                + ". Rules:\n"
                "1. N-to-1 MERGING: Whenever multiple candidate_ideas (from the same chapter OR different chapters) "
                "express, restate, or merely illustrate the SAME core claim or closely coupled steps of one mechanism, "
                "merge their candidate_ids into ONE note_plan so its supporting citations are grouped together. "
                "Target density by granularity: under essential keep only the overarching core theses (roughly 1 per "
                "major part, ~10-16 notes for a full book); under balanced aim for 1-2 cohesive conceptual notes per "
                "chapter (roughly 22-36 notes for a full book — merge sibling sub-points of the same chapter such as "
                "2-page chapters or complementary facets of one practice, while still preserving genuinely distinct "
                "principles or cognitive mechanisms separately); under exhaustive preserve each distinct mechanism, "
                "distinction, and workflow step (45+ notes for a full book).\n"
                "2. ABSORB EXAMPLES: Never create a separate note for an anecdote, worked example, case study, or "
                "list item that merely illustrates a principle; include its candidate_id inside the principle's "
                "note_plan and explain in absorbed_examples how it illustrates the principle.\n"
                "3. REAL DROPS: Put pure recaps, transitions, or non-substantive filler that add no new claim or "
                "evidence into dropped_candidates with a concise reason.\n"
                "4. AVOID OVER-ATOMIZATION: Every note_plan must stand on its own as a meaningful conceptual note "
                "(intelligible without opening the book) with a clear declarative title.\n"
                "5. ACCOUNTABILITY: Account for EVERY candidate_id in either note_plans or dropped_candidates. "
                "Use unique plan_ids (N1, N2, ...) and link related notes via related_plan_ids.\n"
                "6. RESOURCE ABSTRACT (global_summary): Write a brief editorial summary in global_summary, then "
                "at the end of global_summary append <resource-thesis> on its own line, followed by ONE cohesive "
                "analytical abstract paragraph (95 to 135 words, 4 to 5 sentences, plain text only — no headings, "
                "no bullets, no links, no citations, no markdown formatting) in "
                + self.reader.language
                + " naming the author/method, the problem addressed, the empirical or theoretical grounding, the "
                "core mechanisms proposed, and the main conclusion, followed by </resource-thesis> on its own line "
                "(omit the tagged block only if the resource establishes no clear thesis)."
            ),
        }

        def _validate(answer: dict[str, object]) -> None:
            validate_schema(answer, schema)
            plan_ids = [str(p["plan_id"]) for p in records(answer.get("note_plans"))]
            if len(plan_ids) != len(set(plan_ids)):
                raise ValueError("Duplicate plan_id in note_plans")
            summary = str(answer.get("global_summary") or "")
            if (resource_thesis.OPEN in summary or resource_thesis.CLOSE in summary) and not resource_thesis.extract(summary):
                raise ValueError(
                    "Invalid <resource-thesis> block in global_summary: must be a plain-text analytical abstract "
                    "paragraph (30-180 words, no markup/headings/lists/links) at the end of global_summary"
                )

        answer = self._ask(
            "concept-architecture-" + fingerprint(valid_candidate_ids)[:16],
            "concept-plan",
            payload,
            schema,
            _validate,
            use_reviewer=True,
        )

        claimed: set[str] = set()
        normalized_plans: list[dict[str, Any]] = []
        for raw_plan in records(answer.get("note_plans")):
            raw_ids = raw_plan.get("candidate_ids")
            unique_ids = [
                str(cid) for cid in (raw_ids if isinstance(raw_ids, list) else [])
                if str(cid) in set(valid_candidate_ids) and str(cid) not in claimed
            ]
            if not unique_ids:
                continue
            claimed.update(unique_ids)
            raw_related = raw_plan.get("related_plan_ids")
            normalized_plans.append({
                "plan_id": str(raw_plan["plan_id"]).strip(),
                "title": str(raw_plan["title"]).strip(),
                "candidate_ids": unique_ids,
                "editorial_focus": str(raw_plan.get("editorial_focus") or "").strip(),
                "absorbed_examples": str(raw_plan.get("absorbed_examples") or "").strip(),
                "related_plan_ids": [
                    str(r) for r in (raw_related if isinstance(raw_related, list) else []) if str(r).strip()
                ],
            })

        dropped: list[dict[str, str]] = []
        for raw_drop in records(answer.get("dropped_candidates")):
            cid = str(raw_drop.get("candidate_id") or "")
            if cid in set(valid_candidate_ids) and cid not in claimed:
                claimed.add(cid)
                dropped.append({"candidate_id": cid, "reason": str(raw_drop.get("reason") or "").strip()})

        # Deterministic coverage guard: never silently lose an unaccounted candidate.
        by_cid = {str(c["candidate_id"]): c for c in candidates}
        used_plan_ids = {str(p["plan_id"]) for p in normalized_plans}
        next_plan_num = len(normalized_plans) + 1
        for cid in valid_candidate_ids:
            if cid not in claimed:
                cand = by_cid[cid]
                while f"N{next_plan_num}" in used_plan_ids:
                    next_plan_num += 1
                plan_id = f"N{next_plan_num}"
                used_plan_ids.add(plan_id)
                next_plan_num += 1
                normalized_plans.append({
                    "plan_id": plan_id,
                    "title": str(cand["title"]),
                    "candidate_ids": [cid],
                    "editorial_focus": str(cand["claim"]),
                    "absorbed_examples": "",
                    "related_plan_ids": [],
                })

        if not normalized_plans:
            for idx, cand in enumerate(candidates, 1):
                normalized_plans.append({
                    "plan_id": f"N{idx}",
                    "title": str(cand["title"]),
                    "candidate_ids": [str(cand["candidate_id"])],
                    "editorial_focus": str(cand["claim"]),
                    "absorbed_examples": "",
                    "related_plan_ids": [],
                })
            dropped = []

        raw_summary = str(answer.get("global_summary") or "").strip()
        source_abstract = resource_thesis.extract_from_source(self.reader.origins)
        if source_abstract:
            base_summary = raw_summary.split(resource_thesis.OPEN, 1)[0].strip()
            tagged = f"{resource_thesis.OPEN}\n{source_abstract[0]}\n{resource_thesis.CLOSE}"
            raw_summary = f"{base_summary}\n{tagged}" if base_summary else tagged

        architecture = {
            "global_summary": raw_summary,
            "note_plans": normalized_plans,
            "dropped_candidates": dropped,
        }
        self.state["architecture"] = architecture
        self.save()
        self.reader.phase("planning", 55)
        return architecture

    def _plan_span_ids(self, plan: dict[str, Any], by_cid: dict[str, dict[str, Any]]) -> list[str]:
        ordered: list[str] = []
        seen: set[str] = set()
        for cid in plan["candidate_ids"]:
            cand = by_cid.get(str(cid))
            if not cand:
                continue
            for span_ref in records(cand.get("spans")):
                sid = str(span_ref.get("span_id") or "")
                if sid and sid in self.spans_by_id and sid not in seen:
                    seen.add(sid)
                    ordered.append(sid)
        ordered.sort(key=lambda sid: int(sid[1:]))
        return ordered

    def _phase3a_draft_notes(
        self,
        architecture: dict[str, Any],
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        by_cid = {str(c["candidate_id"]): c for c in candidates}
        note_plans = records(architecture.get("note_plans"))
        all_plan_titles = {str(p["plan_id"]): str(p["title"]) for p in note_plans}
        brain_titles = [
            str(entry.get("title") or "").strip()
            for entry in self.reader.brain_index[:30]
            if str(entry.get("title") or "").strip()
        ]
        reviewer = getattr(self.deps, "reviewer", None)
        effective_budget = (
            min(self.reader.budget, reviewer.input_budget)
            if reviewer is not None
            else self.reader.budget
        )
        max_batch_tokens = min(18_000, max(4_000, effective_budget // 3))

        batches: list[list[dict[str, Any]]] = []
        current_batch: list[dict[str, Any]] = []
        current_spans: set[str] = set()
        current_tokens = 0

        for plan in note_plans:
            plan_sids = self._plan_span_ids(plan, by_cid)
            added_tokens = sum(
                _prose_tokens(self.spans_by_id[sid].text)
                for sid in plan_sids
                if sid not in current_spans
            )
            if current_batch and (
                len(current_batch) >= _MAX_DRAFT_BATCH_NOTES
                or current_tokens + added_tokens > max_batch_tokens
            ):
                batches.append(current_batch)
                current_batch = []
                current_spans = set()
                current_tokens = 0
            current_batch.append(plan)
            current_spans.update(plan_sids)
            current_tokens += added_tokens
        if current_batch:
            batches.append(current_batch)

        order_by_segment = {
            span.segment_id: (span.origin_id, span.order)
            for span in self.spans_by_id.values()
        }
        drafted_notes: list[dict[str, Any]] = []
        total_batches = max(1, len(batches))

        for batch_idx, batch in enumerate(batches, 1):
            batch_key = f"B{batch_idx}"
            if batch_key not in self.state["draft_batches"]:
                batch_span_ids: list[str] = []
                seen_sids: set[str] = set()
                for plan in batch:
                    for sid in self._plan_span_ids(plan, by_cid):
                        if sid not in seen_sids:
                            seen_sids.add(sid)
                            batch_span_ids.append(sid)
                batch_span_ids.sort(key=lambda sid: int(sid[1:]))

                plan_specs = []
                for plan in batch:
                    plan_cids = plan.get("candidate_ids")
                    cand_id_list = [str(cid) for cid in (plan_cids if isinstance(plan_cids, list) else [])]
                    merged_candidates = [by_cid[cid] for cid in cand_id_list if cid in by_cid]
                    raw_rel = plan.get("related_plan_ids")
                    related_titles = [
                        all_plan_titles[str(rid)]
                        for rid in (raw_rel if isinstance(raw_rel, list) else [])
                        if str(rid) in all_plan_titles and str(rid) != plan["plan_id"]
                    ]
                    plan_specs.append({
                        "plan_id": plan["plan_id"],
                        "suggested_title": plan["title"],
                        "editorial_focus": plan["editorial_focus"],
                        "absorbed_examples": plan.get("absorbed_examples", ""),
                        "related_note_titles": related_titles,
                        "merged_claims": [
                            {
                                "chapter": c["chapter_title"],
                                "claim": c["claim"],
                                "context_needed": c["context_needed"],
                                "spans": c["spans"],
                            }
                            for c in merged_candidates
                        ],
                    })

                valid_plan_ids = [str(p["plan_id"]) for p in batch]
                schema = _draft_batch_schema(valid_plan_ids, batch_span_ids, self.reader.dimensions)
                passages_text = format_window_passages([self.spans_by_id[sid] for sid in batch_span_ids])
                payload: dict[str, object] = {
                    "global_summary": architecture["global_summary"],
                    "granularity": self.granularity,
                    "properties": fields(self.reader.dimensions),
                    "sibling_and_brain_titles": list(dict.fromkeys([*all_plan_titles.values(), *brain_titles]))[:60],
                    "note_plans": plan_specs,
                    "source_passages": passages_text,
                    "instruction": (
                        "Draft one autonomous, meaningful reading note for EACH entry in note_plans, written in "
                        + self.reader.language
                        + ". Guidelines:\n"
                        "1. SELF-CONTAINED PROSE (target ~180–450 words per note): Open with enough framing so a "
                        "reader understands the problem and concept months later without opening the source. Explain "
                        "the author's reasoning, mechanism, conditions, exceptions, and exact attribution (author vs. "
                        "cited scholar vs. opponent). Integrate absorbed examples naturally into the explanation.\n"
                        "2. GROUPED VERBATIM CITATIONS: Select the 3 to 8 most representative, non-redundant "
                        "supporting verbatim quotes from source_passages that best ground the thesis, its key "
                        "conditions, and its main example (across chapters when merged) — avoid dumping dozens of "
                        "repetitive quotes. Every quote must be an exact verbatim substring of its span_id — never "
                        "translate or paraphrase quotes.\n"
                        "3. ZERO REPETITION: Synthesize merged claims into one coherent narrative; never concatenate "
                        "raw drafts or repeat the same point twice.\n"
                        "4. WIKILINKS & PROPERTIES: Use [[Title]] links only for titles listed in "
                        "sibling_and_brain_titles when genuinely helpful. Classify properties using only the "
                        "supplied allowed labels."
                    ),
                }

                def _validate(
                    answer: dict[str, object],
                    s: dict[str, Any] = schema,
                    expected_ids: set[str] = set(valid_plan_ids),
                ) -> None:
                    validate_schema(answer, s)
                    got_ids = [str(n["plan_id"]) for n in records(answer.get("notes"))]
                    if set(got_ids) != expected_ids or len(got_ids) != len(expected_ids):
                        raise ValueError("Return exactly one drafted note per requested plan_id")

                answer = self._ask(
                    f"concept-draft-{batch_key}-" + fingerprint(valid_plan_ids)[:12],
                    "concept-draft",
                    payload,
                    schema,
                    _validate,
                    use_reviewer=True,
                )

                plan_by_id = {str(p["plan_id"]): p for p in batch}
                batch_results: list[dict[str, Any]] = []
                for raw_note in records(answer.get("notes")):
                    pid = str(raw_note["plan_id"])
                    plan = plan_by_id[pid]
                    bound_citations: list[dict[str, object]] = []
                    for raw_cit in records(raw_note.get("citations")):
                        matched = bind_span_quote(
                            str(raw_cit.get("span_id") or ""),
                            str(raw_cit.get("quote") or ""),
                            self.spans_by_id,
                            batch_span_ids,
                        )
                        if matched is not None:
                            bound_citations.append(_citation_record(*matched))
                    # Fallback to verified Phase 1 quotes if any quote was dropped.
                    if not bound_citations:
                        plan_cids = plan.get("candidate_ids")
                        for cid in (plan_cids if isinstance(plan_cids, list) else []):
                            for span_ref in records(by_cid.get(str(cid), {}).get("spans")):
                                span_obj = self.spans_by_id.get(str(span_ref.get("span_id") or ""))
                                if span_obj is not None:
                                    bound_citations.append(_citation_record(span_obj, str(span_ref["quote"])))
                    bound_citations = _dedupe_citations(
                        bound_citations,
                        order_by_segment,
                        max_items=_MAX_CITATIONS_PER_NOTE[self.granularity],
                    )
                    if not bound_citations:
                        continue
                    dimensions = _map_properties(raw_note.get("properties"), self.reader.dimensions)
                    classification_reason = str(raw_note.get("classification_reason") or "").strip()
                    validation_note: dict[str, object] = {"dimensions": dimensions}
                    if classification_reason:
                        validation_note["classification_reason"] = classification_reason
                    try:
                        validate_note_dimensions({"notes": [validation_note]}, self.reader.dimensions)
                    except ValueError:
                        dimensions = {}
                        classification_reason = ""
                    primary_segment_id, _ = choose_anchor_and_section_path(
                        bound_citations, self.segment_to_span, self.reader.title,
                    )
                    note_record: dict[str, Any] = {
                        "plan_id": pid,
                        "title": str(raw_note["title"]).strip(),
                        "body_md": str(raw_note["body_md"]).strip(),
                        "source_segment_id": primary_segment_id,
                        "citations": bound_citations,
                        "dimensions": dimensions,
                    }
                    if classification_reason:
                        note_record["classification_reason"] = classification_reason
                    batch_results.append(note_record)

                self.state["draft_batches"][batch_key] = batch_results
                self.save()

            drafted_notes.extend(records(self.state["draft_batches"][batch_key]))
            self.reader.phase("reviewing", 55 + round(15 * batch_idx / total_batches))

        return drafted_notes

    def _phase3b_review_notes(
        self,
        notes: list[dict[str, Any]],
        architecture: dict[str, Any],
    ) -> list[dict[str, Any]]:
        reviewer = getattr(self.deps, "reviewer", None)
        if reviewer is None or not notes:
            return notes

        order_by_segment = {
            span.segment_id: (span.origin_id, span.order)
            for span in self.spans_by_id.values()
        }
        reviewed_notes: list[dict[str, Any]] = []
        batches = [
            notes[i : i + _MAX_REVIEW_BATCH_NOTES]
            for i in range(0, len(notes), _MAX_REVIEW_BATCH_NOTES)
        ]
        for batch_idx, batch in enumerate(batches, 1):
            batch_key = f"R{batch_idx}"
            if batch_key not in self.state["review_batches"]:
                cited_spans: list[IndexedSpan] = []
                seen_sids: set[str] = set()
                for note in batch:
                    for cit in records(note.get("citations")):
                        span = self.segment_to_span.get(str(cit.get("segment_id") or ""))
                        if span is not None and span.span_id not in seen_sids:
                            seen_sids.add(span.span_id)
                            cited_spans.append(span)
                cited_spans.sort(key=lambda sp: int(sp.span_id[1:]))
                schema = _review_batch_schema(len(batch))
                note_views = [
                    {
                        "note_index": i,
                        "title": note["title"],
                        "body_md": note["body_md"],
                        "quotes": [
                            {
                                "span_id": self.segment_to_span[str(c["segment_id"])].span_id
                                if str(c["segment_id"]) in self.segment_to_span
                                else str(c["segment_id"]),
                                "quote": c["quote"],
                            }
                            for c in records(note.get("citations"))
                        ],
                    }
                    for i, note in enumerate(batch, 1)
                ]
                payload: dict[str, object] = {
                    "global_summary": architecture["global_summary"],
                    "notes": note_views,
                    "source_passages": format_window_passages(cited_spans),
                    "instruction": (
                        "Perform a high-level semantic fidelity and autonomy review of these drafted reading notes "
                        "against source_passages in "
                        + self.reader.language
                        + ". For each note_index (1..N), decide:\n"
                        "- 'ok': faithful attribution/polarity, self-contained, and distinct from sibling notes.\n"
                        "- 'revise': fix any misattribution, inverted polarity/condition, unsupported claim, or "
                        "lack of standalone context by supplying revised_title and revised_body_md.\n"
                        "- 'merge_into': if this note still duplicates another note in this batch, set target_note "
                        "to the target note_index and provide the unified revised_title and revised_body_md (Gnosi "
                        "will automatically group all verbatim citations from both notes).\n"
                        "Do not reject faithful paraphrases or natural syntheses; focus on real semantic errors, "
                        "repetition, or missing context."
                    ),
                }

                def _validate(
                    answer: dict[str, object],
                    s: dict[str, Any] = schema,
                    expected_count: int = len(batch),
                ) -> None:
                    validate_schema(answer, s)
                    indices = [int(str(d["note_index"])) for d in records(answer.get("decisions"))]
                    if sorted(indices) != list(range(1, expected_count + 1)):
                        raise ValueError("Return one review decision per note_index")

                from backend.domains.llm_wiki.reading_batch_recovery import (
                    ReadingInputTooLarge,
                    ReadingResultInvalid,
                )
                try:
                    answer = self._ask(
                        f"concept-review-{batch_key}-" + fingerprint([n["title"] for n in batch])[:12],
                        "concept-review",
                        payload,
                        schema,
                        _validate,
                        use_reviewer=True,
                    )
                    self.state["review_batches"][batch_key] = answer
                    self.save()
                except (ValueError, ReadingInputTooLarge, ReadingResultInvalid) as exc:
                    self.reader.warnings.append(
                        f"Semantic review batch {batch_key} skipped (kept validated drafts): {exc}"
                    )
                    reviewed_notes.extend(batch)
                    continue

            decision_payload = self.state["review_batches"][batch_key]
            decisions = {
                int(str(d["note_index"])): d
                for d in records(decision_payload.get("decisions"))
            }
            working = [deepcopy(n) for n in batch]
            merged_away: set[int] = set()
            # Apply revisions before merges so a later revise cannot overwrite a merged note.
            for idx in range(1, len(working) + 1):
                dec = decisions.get(idx)
                if not dec or str(dec.get("status") or "ok") != "revise":
                    continue
                new_title = str(dec.get("revised_title") or "").strip()
                new_body = str(dec.get("revised_body_md") or "").strip()
                if new_title and new_body:
                    working[idx - 1]["title"] = new_title
                    working[idx - 1]["body_md"] = new_body
            for idx in range(1, len(working) + 1):
                dec = decisions.get(idx)
                if not dec or str(dec.get("status") or "ok") != "merge_into":
                    continue
                target = dec.get("target_note")
                if (
                    isinstance(target, int)
                    and 1 <= target <= len(working)
                    and target != idx
                    and target not in merged_away
                ):
                    new_title = str(dec.get("revised_title") or "").strip()
                    new_body = str(dec.get("revised_body_md") or "").strip()
                    if new_title and new_body:
                        target_note = working[target - 1]
                        source_note = working[idx - 1]
                        combined_cits = _dedupe_citations(
                            [*records(target_note.get("citations")), *records(source_note.get("citations"))],
                            order_by_segment,
                            max_items=_MAX_CITATIONS_PER_NOTE[self.granularity],
                        )
                        anchor_seg, _ = choose_anchor_and_section_path(
                            combined_cits, self.segment_to_span, self.reader.title,
                        )
                        target_note["title"] = new_title
                        target_note["body_md"] = new_body
                        target_note["citations"] = combined_cits
                        target_note["source_segment_id"] = anchor_seg
                        merged_away.add(idx)

            for idx, note in enumerate(working, 1):
                if idx not in merged_away:
                    reviewed_notes.append(note)

        self.reader.phase("reviewing", 72)
        return reviewed_notes

    def _finalize_plan(
        self,
        notes: list[dict[str, Any]],
        architecture: dict[str, Any],
        candidates: list[dict[str, Any]],
    ) -> dict[str, object]:
        all_segments = [span.segment for span in self.spans_by_id.values()]
        synthetic_chunk: dict[str, object] = {
            "id": "concept-all",
            "segments": all_segments,
            "evidence_segments": all_segments,
        }
        cleaned_notes = [
            {k: v for k, v in note.items() if k != "plan_id"}
            for note in notes
        ]
        reduced, warnings = self.deps.reduce_plans(
            [(synthetic_chunk, {"notes": cleaned_notes})],
            self.reader.origins,
            self.reader.dimensions,
        )
        for note in reduced:
            _, clean_path = choose_anchor_and_section_path(
                records(note.get("citations")), self.segment_to_span, self.reader.title,
            )
            if clean_path:
                note["_concept_section_path"] = clean_path
                note["source_section_path"] = clean_path
        self.reader.warnings.extend(warnings)

        cited_segment_ids = {
            str(c.get("segment_id") or "")
            for note in reduced
            for c in records(note.get("citations"))
        }
        dropped_reasons: dict[str, str] = {}
        by_cid = {str(c["candidate_id"]): c for c in candidates}
        for drop in records(architecture.get("dropped_candidates")):
            cand = by_cid.get(str(drop.get("candidate_id") or ""))
            if not cand:
                continue
            reason = str(drop.get("reason") or "Dropped during editorial architecture")
            for span_ref in records(cand.get("spans")):
                span = self.spans_by_id.get(str(span_ref.get("span_id") or ""))
                if span is not None and span.segment_id not in cited_segment_ids:
                    dropped_reasons[span.segment_id] = f"Editorial drop: {reason}"

        coverage: list[dict[str, object]] = []
        for span in self.spans_by_id.values():
            if span.segment_id in cited_segment_ids:
                reason = "Cited in autonomous reading note"
            elif span.segment_id in dropped_reasons:
                reason = dropped_reasons[span.segment_id]
            else:
                reason = "Contextual prose integrated into chapter comprehension"
            coverage.append({
                "chunk_id": "concept-all",
                "segment_id": span.segment_id,
                "reason": reason,
            })

        self.state["completed"] = True
        self.state["final_note_count"] = len(reduced)
        self.save()
        return {
            "summary": str(architecture.get("global_summary") or ""),
            "notes": reduced,
            "warnings": list(dict.fromkeys(self.reader.warnings)),
            "reviewed": True,
            "quality_review_version": REVIEW_QUALITY_VERSION,
            "coverage": coverage,
        }

    def run(self) -> tuple[dict[str, object], list[str]]:
        if not self.windows:
            raise RuntimeError("No readable source segments were extracted")
        candidates = self._phase1_extract_chapters()
        architecture = self._phase2_editorial_architecture(candidates)
        drafted = self._phase3a_draft_notes(architecture, candidates)
        final_notes = self._phase3b_review_notes(drafted, architecture)
        plan = self._finalize_plan(final_notes, architecture, candidates)
        # Keep deterministic count summary for telemetry without altering note output.
        _ = Counter(str(n.get("origin_id") or "") for n in records(plan.get("notes")))
        return plan, self.reader.models


def run_concept(reader: ContextualReader) -> tuple[dict[str, object], list[str]]:
    return ConceptReader(reader).run()
