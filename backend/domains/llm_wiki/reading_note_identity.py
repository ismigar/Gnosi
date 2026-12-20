"""Preserve a note across a uniquely identifiable move of its supporting prose."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.reading_identity import canonical_hash

Row = dict[str, Any]


def _relative(locator: Row) -> Row:
    # Preserve page, cell, character span and heading ancestry. Paragraph
    # numbers and generated heading indices change on insertion.
    result = {k: v for k, v in locator.items() if k not in ("paragraph", "line", "line_start", "line_end")}
    if isinstance(result.get("section_path"), list):
        result["section_path"] = [node.get("title") if isinstance(node, dict) else node
                                  for node in result["section_path"]]
    return result


def anchor_index(segments: dict[str, Row]) -> tuple[dict[str, str], Counter[str]]:
    anchors = {key: canonical_hash([row["document_key"], row["text"], _relative(row["locator"])])
               for key, row in segments.items() if row.get("portable") and isinstance(row.get("locator"), dict)
               and not row["locator"].get("requires_visual_review")}
    return anchors, Counter(anchors.values())


def page_key(note: Row, primary: str, citations: list[Row], version: str, origin: object,
             index: tuple[dict[str, str], Counter[str]]) -> tuple[str, bool]:
    anchors, counts = index
    if primary not in anchors or any(c["segment_id"] not in anchors for c in citations):
        return version, False
    if counts[anchors[primary]] > 1 or any(counts[anchors[c["segment_id"]]] > 1 for c in citations):
        # Never bind an ambiguous occurrence in a different document revision.
        return canonical_hash([version, origin])[:24], True
    evidence = [[anchors[c["segment_id"]], _relative(c["locator"]), c["quote"]] for c in citations]
    fields = {k: v for k, v in note.items() if k not in ("source_segment_id", "citations")}
    return canonical_hash([anchors[primary], evidence, fields])[:24], False


def _legacy_keys(note: Row, candidates: list[tuple[str, int]]) -> list[str]:
    """Accept a move only if the original full evidence digest can be reproduced."""
    from backend.domains.llm_wiki.planning import _idea_key

    if not candidates or not note.get("_legacy_evidence") or note.get("_ambiguous_anchor"):
        return []
    sid = note["source_segment_id"]
    if any(c["segment_id"] != sid for c in note["citations"]):
        return []
    matches = []
    text, fields = note["_legacy_evidence"]
    for key, order in candidates:
        delta = order - note["segment_order"]
        primary = dict(document_key=note["source_document_key"], order=order, text=text)
        # Section and paragraph counters can advance by different amounts.
        # Bound local reconstruction even for a very large insertion.
        step = 1 if delta >= 0 else -1
        for shift in dict.fromkeys((delta, 0, *range(step, step * min(abs(delta), 33), step))):
            citations = []
            for entry in note["citations"]:
                loc = dict(entry["locator"])
                if isinstance(loc.get("paragraph"), int):
                    loc["paragraph"] += delta
                if isinstance(loc.get("section_path"), list):
                    path = []
                    for item in loc["section_path"]:
                        if isinstance(item, dict) and isinstance(item.get("order"), int):
                            number = item["order"] + shift
                            item = dict(item, order=number, key=re.sub(r"heading-\d+$", f"heading-{number}", str(item.get("key"))))
                        path.append(item)
                    loc["section_path"] = path
                citations.append(dict(entry, locator=loc))
            if _idea_key(fields, primary, citations, {sid: primary}) == key:
                matches.append(key)
                break
    return matches


def reconcile(notes: list[Row], pages: dict[str, object], plan: Row,
              metadata: Callable[[object], Any]) -> bool:
    """Upgrade prior physical keys only on an exact match and retain ambiguous pages."""
    anchors = {n["_passage_anchor"] for n in notes if n.get("_passage_anchor")}
    retained = {n.get("managed_key") for n in notes}
    ambiguous = False
    legacy: dict[str, list[tuple[str, int]]] = {}
    for page_key, page in pages.items():
        meta = metadata(page)
        if meta.get("llm_wiki_anchor") or meta.get("llm_wiki_stale"):
            continue
        if match := re.search(r"-s(\d+)-(\w+)$", str(meta.get("llm_wiki_segment_id"))):
            legacy.setdefault(match[2], []).append((page_key, int(match[1])))
    incoming = {str(n.get("source_segment_id")).split("-")[-1] for n in notes if n.get("_passage_anchor")}
    used = set()
    for note in notes:
        key, old = note.get("managed_key"), note.get("_physical_key")
        note.pop("_previous_block", None)
        if key and old and key not in pages and old not in pages:
            candidates = legacy.get(str(note.get("source_segment_id")).split("-")[-1], [])
            matches = _legacy_keys(note, candidates)
            if len(matches) == 1 and matches[0] not in used:
                old = matches[0]
            elif candidates:
                ambiguous = True
        if note.get("_ambiguous_anchor") and key not in pages:
            ambiguous = True
        elif key and old and key not in pages and old in pages:
            used.add(old)
            pages[key] = pages[old]
            retained.add(old)
            note["_previous_block"] = old
    # Splitting, merging or rewriting the same passage must not hide a
    # manually annotated predecessor whose correspondence is unclear.
    for key, page in pages.items():
        if key in retained:
            continue
        meta = metadata(page)
        legacy_match = (not meta.get("llm_wiki_anchor")
                        and str(meta.get("llm_wiki_segment_id")).split("-")[-1] in incoming)
        if not meta.get("llm_wiki_stale") and (meta.get("llm_wiki_anchor") in anchors or legacy_match):
            ambiguous = True
    if ambiguous and pages:
        warning = "Uncertain correspondence between reading notes. Review the retained earlier notes before retiring them."
        warnings = plan.setdefault("warnings", [])
        if warning not in warnings:
            warnings.append(warning)
    return ambiguous


def migrate_block(body: str, old: object, key: str) -> str:
    if old:
        for edge in ("start", "end"):
            marker = f"<!-- gnosi:llm-wiki:{edge} note:{old} -->"
            if body.count(marker) != 1:
                raise ValueError("Cannot safely identify the previous managed block")
            body = body.replace(marker, f"<!-- gnosi:llm-wiki:{edge} note:{key} -->")
    return body
