"""Reuse only source-bound drafts on explicit reprocessing of a changed book.

A draft is not a review receipt. Rebuild all global context, joint verification,
synthesis and revalidate any matching independent text decisions before publication.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.draft_revalidation import added_context, self_contained
from backend.domains.llm_wiki.reading_action_contracts import validate_note_dimensions
from backend.domains.llm_wiki.reading_contracts import validate_notes
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION, validate_coverage_rows
from backend.domains.llm_wiki.review_selection import passage_key, selected_passages


def _anchor(segment: dict[str, Any], shifted: bool = False) -> str:
    if shifted:
        locator = {k: v for k, v in (segment.get("locator") or {}).items() if k not in ("paragraph", "line", "line_start", "line_end")}
        if isinstance(locator.get("section_path"), list):
            locator["section_path"] = [node.get("title") if isinstance(node, dict) else node for node in locator["section_path"]]
        segment = {**segment, "locator": locator}
        segment.pop("order", None)
    return canonical_hash({k: v for k, v in segment.items() if k != "id"})


def _chunk_binding(chunk: dict[str, Any], shifted: bool = False) -> str:
    return canonical_hash([chunk.get("kind"), chunk.get("origin_label"), chunk.get("section"),
                           [_anchor(s, shifted) for s in records(chunk.get("segments"))],
                           [_anchor(s, shifted) for s in records(chunk.get("context_segments"))]]
                          + ([chunk["visual_revision"]] if chunk.get("visual_revision") else []))


def _documents(origins: list[dict[str, object]]) -> str:
    return canonical_hash([[o.get("kind"), o.get("label"), o.get("source_url")] for o in origins])


def seal_drafts(state: dict[str, Any], chunks: list[dict[str, object]], origins: list[dict[str, object]],
                reviewer: str, granularity: str) -> None:
    selected = selected_passages(chunks, state, granularity)
    state["draft_bindings"] = {
        "documents": _documents(origins), "reviewer": reviewer,
        "portable": {str(c["id"]): _chunk_binding(c, True) for c in chunks
                     if c.get("kind") != "pdf" and not c.get("visual_revision")},
        "chunks": {str(c["id"]): [_chunk_binding(c), canonical_hash(state["plans"][str(c["id"])]),
                                [i for i, s in enumerate(records(c["segments"])) if passage_key(s) in selected]]
                   for c in chunks},
    }


def _rebind(plan: dict[str, Any], chunk: dict[str, Any], index: dict[str, dict[str, Any]],
            dimensions: list[dict[str, object]], added: set[str] | None, shifted: bool = False) -> dict[str, Any] | None:
    draft = deepcopy(plan)
    ids: dict[str, str] = {}
    evidence = []
    locators = {}
    primary_text = {s["id"]: s["text"] for s in records(chunk["segments"])}
    required = {n["source_segment_id"] for n in draft["notes"]}
    required.update(c["segment_id"] for n in draft["notes"] for c in n["citations"])
    # Never discard a cited source, even if the primary passage is unchanged.
    # Context neighbours are separately sealed by _chunk_binding.
    for old in records(draft["evidence_segments"]):
        current = index.get(_anchor(old, shifted))
        if not current and old["id"] not in required:
            draft["_refresh_context"] = True
            continue
        if not current or ids.setdefault(str(old["id"]), current["id"]) != current["id"]:
            return None
        locators[current["id"]] = current.get("locator")
        evidence.append(current)
    draft["evidence_segments"] = evidence
    for row in draft["coverage"]:
        row["segment_id"] = ids[row["segment_id"]]
    for note in draft["notes"]:
        note["source_segment_id"] = ids[note["source_segment_id"]]
        for citation in note["citations"]:
            citation["segment_id"] = ids[citation["segment_id"]]
            if shifted and citation.get("source_locator") is not None:
                citation["source_locator"] = locators[citation["segment_id"]]
    # An omitted passage might acquire meaning in the new argument.
    primary = records(chunk["segments"])
    if {n["source_segment_id"] for n in draft["notes"]} != {s["id"] for s in primary}:
        return None
    if draft.get("_refresh_context"):
        for note in draft["notes"]:
            source = str(primary_text[note["source_segment_id"]])
            literal = note["body_md"] == source and note["title"] in source
            if (any(c["segment_id"] != note["source_segment_id"] for c in note["citations"])
                    or (not literal and not self_contained(note, added))):
                return None
    validate_coverage_rows(draft["coverage"])
    validate_notes(draft, primary, evidence)
    validate_note_dimensions(draft, dimensions)
    return draft


def _eligible(saved: dict[str, Any], parts: dict[str, str], context: str,
              origins: list[dict[str, object]], reviewer: str) -> bool:
    prior = saved.get("identity_parts") or {}
    bindings = saved.get("draft_bindings") or {}
    labels = [str(o.get("label", "")) for o in origins]
    return (saved.get("engine") == 2 and saved.get("completed") is True
            and saved.get("review_quality_version") == REVIEW_QUALITY_VERSION
            and saved.get("reading_context") == context and bool(reviewer)
            and bindings.get("reviewer") == reviewer and bindings.get("documents") == _documents(origins)
            and len(labels) == len(set(labels)) and prior.get("sources") != parts.get("sources")
            and all(prior.get(k) == parts.get(k) for k in ("execution", "classification", "granularity")))


def _index(segments: list[dict[str, Any]], single: bool, shifted: bool) -> dict[str, dict[str, Any]]:
    bindings = [(_anchor(segment, shifted), segment) for segment in segments]
    if single:
        # Claim-memory evidence can come from the physical source without its
        # wrapper label. An unlabelled original is safe to resolve only when
        # there is exactly one known document and one matching physical anchor.
        bindings.extend((_anchor({k: v for k, v in segment.items() if k != "origin_label"}, shifted), segment)
                        for segment in segments)
    counts = Counter(key for key, _ in bindings)
    return {key: segment for key, segment in bindings if counts[key] == 1}


def _moved_chunks(saved: dict[str, Any], chunks: list[dict[str, object]]) -> dict[str, str]:
    prior = saved["draft_bindings"].get("portable")
    if not isinstance(prior, dict) or not all(isinstance(value, str) for value in prior.values()):
        return {}
    counts = Counter(prior.values())
    original = {value: key for key, value in prior.items() if counts[value] == 1}
    current = {str(c["id"]): _chunk_binding(c, True) for c in chunks
               if c.get("kind") != "pdf" and not c.get("visual_revision")}
    counts = Counter(current.values())
    return {key: original[value] for key, value in current.items() if counts[value] == 1 and value in original}


def reusable_drafts(saved: Any, parts: dict[str, str], context: str, origins: list[dict[str, object]],
                    chunks: list[dict[str, object]], dimensions: list[dict[str, object]], reviewer: str, *, stable_only: bool = False) -> dict[str, Any]:
    if not isinstance(saved, dict) or not _eligible(saved, parts, context, origins, reviewer):
        return {}
    segments = [{**s, "origin_label": c.get("origin_label")} for c in chunks for s in records(c["segments"])]
    index = _index(segments, len(origins) == 1, False)
    moved = _moved_chunks(saved, chunks)
    portable = _index(segments, len(origins) == 1, True) if moved else {}
    try:
        added = added_context(saved, segments)
    except (KeyError, ValueError, TypeError, AttributeError):
        added = None
    plans, observations = {}, {}
    refresh: set[str] = set()
    for chunk in chunks:
        key = str(chunk["id"])
        try:
            previous = saved["draft_bindings"]["chunks"]
            shifted = key not in previous or previous[key][0] != _chunk_binding(chunk)
            source = moved[key] if shifted else key
            _, digest, positions = previous[source]
            prior = saved["plans"][source]
            if canonical_hash(prior) != digest:
                continue
            draft = _rebind(prior, chunk, portable if shifted else index, dimensions, added, shifted)
            if draft:
                flags = [passage_key(records(chunk["segments"])[i]) for i in positions]
                if draft.pop("_refresh_context", False) or shifted:
                    if stable_only:
                        continue
                    refresh.add(key)
                    flags = [passage_key(s) for s in records(chunk["segments"])]
                observations["semantic-extract-" + fingerprint([key])[:20]] = {"review_passages": flags}
                plans[key] = draft
        except (KeyError, TypeError, IndexError, ValueError, RuntimeError):
            continue
    language = {"resolved_language": saved["resolved_language"]} if "resolved_language" in saved else {}
    offers = saved.get("audit_offers") or {}
    matched = {k: offers[k] for k in plans if k in offers and k not in refresh}
    return {"plans": plans, "observations": observations, **language,
            **({"prior_audit_offers": matched} if matched else {})} if plans else {}
