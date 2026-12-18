"""Plan editorial comparisons on saved, source-bound material; never publish."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.cross_fragment_units import proposals
from backend.domains.llm_wiki.document_editorial import exact_redundancy

Row = dict[str, Any]


def _position(value: object) -> tuple[str | None, str | None]:
    loc = record(value)
    page, paragraph = loc.get("page"), loc.get("paragraph")
    return (str(page) if page is not None else None, str(paragraph) if paragraph is not None else None)


def _view(note: Row) -> Row:
    references = []
    for c in records(note.get("citations")):
        page, paragraph = _position(c.get("source_locator") or c.get("locator"))
        item = {"page": page, "paragraph": paragraph}
        if item not in references:
            references.append(item)
    return {"id": note["managed_key"], "title": str(note["title"]), "body": str(note["body_md"]),
            "references": references}


def _passages(state: Row, originals: dict[tuple[str, str], list[Row]]) -> tuple[list[Row], set[tuple[str, str]]]:
    pending_rows = []
    blocked: set[tuple[str, str]] = set()
    for prior in record(state.get("pending_audits")).values():
        issue = record(prior)
        loc = record(issue.get("locator"))
        page, paragraph = _position(loc)
        plan = record(record(state.get("plans")).get(str(issue.get("chunk_id") or "")))
        ids = {str(row["segment_id"]) for row in records(plan.get("coverage"))}
        matches = [(key, segs[0]) for key, segs in originals.items()
                   if len(segs) == 1 and key[1] in ids and segs[0].get("locator") == loc]
        if len(matches) != 1:
            raise ValueError("Current pending passages cannot be bound to the published source edition")
        key, segment = matches[0]
        blocked.add(key)
        pending_rows.append({"page": page, "paragraph": paragraph,
                             "excerpt": str(segment["text"]), "reason": str(issue.get("reason", ""))[:1800]})
    return pending_rows, blocked


def editorial_preview(manifest: Row, checkpoint: Row, state: Row, snapshots: dict[str, Row]) -> Row:
    """Compare only the manifest's exact saved note set and quarantined passages."""
    plan = record(checkpoint.get("plan"))
    notes = records(plan.get("notes"))
    keys = [str(n.get("managed_key") or "") for n in notes]
    if not keys or len(set(keys)) != len(keys) or sorted(keys) != sorted(manifest.get("managed_keys") or []):
        raise ValueError("The saved plan does not match the published notes")
    if not snapshots or sorted(checkpoint.get("origin_hashes") or []) != sorted(
        str(snap.get("content_hash") or "") for snap in snapshots.values()
    ):
        raise ValueError("The published source edition is unavailable")
    originals: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for sid, snapshot in snapshots.items():
        for segment in records(snapshot.get("segments")):
            originals[(sid, str(segment["id"]))].append(segment)

    pending_rows, blocked = _passages(state, originals)
    by_origin: dict[str, list[Row]] = defaultdict(list)
    segments_by_origin: dict[str, dict[str, Row]] = defaultdict(dict)
    excluded = []
    for note in notes:
        origin = str(note.get("origin_id") or "")
        sources: list[Row] = []
        reason = "note_pending" if (note.get("review_status") == "pending" or note.get("review_placeholder")
                                    or note.get("source_limitations")) else ""
        citations = records(note.get("citations"))
        citation_keys = [(str(c.get("snapshot_id", "")), str(c.get("segment_id", ""))) for c in citations]
        if any(key in blocked for key in citation_keys):
            reason = "passage_pending"
        for c, key in zip(citations, citation_keys, strict=True):
            matches = originals.get(key, [])
            quote = " ".join(str(c.get("quote", "")).split())
            location = _position(c.get("source_locator") or c.get("locator"))
            if (len(matches) != 1 or not quote or quote not in " ".join(str(matches[0]["text"]).split())
                    or location != _position(matches[0].get("locator")) or str(c.get("origin_id") or "") != origin):
                sources.clear()
                break
            sources.append(matches[0])
        if not origin or not sources or not any(s["id"] == note.get("source_segment_id") for s in sources):
            reason = reason or "evidence_unavailable"
        if reason:
            excluded.append({**_view(note), "reason": reason})
        else:
            by_origin[origin].append(note)
            segments_by_origin[origin].update({str(s["id"]): s for s in sources})

    groups = []
    # Exact-equivalent pairs need no model. Other similarities are review
    # candidates only: neither citation overlap nor ranking approves a merge.
    reviewed: list[tuple[dict[str, object], dict[str, object]]] = [({"origin_id": origin, "segments": list(segments_by_origin[origin].values())},
                 {"notes": safe, "coverage": []}) for origin, safe in by_origin.items()]
    dimensions: list[dict[str, object]] = [{"field_id": field} for field in sorted({
        str(f) for safe in by_origin.values() for n in safe for f in record(n.get("dimensions"))})]
    pairs = proposals(reviewed, dimensions, repeated_titles=True, phrase_pairs=True, repeated_evidence=True,
                      document_editorial=True, sample_policy=True)
    paired: set[str] = set()
    for left, right in pairs:
        _, exact = exact_redundancy([left, right])
        groups.append({"kind": "exact" if exact else "example" if left.get("_source_example_pair") else "compare",
                       "notes": [_view(left), _view(right)]})
        paired.update((left["managed_key"], right["managed_key"]))
    keep = [_view(n) for safe in by_origin.values() for n in safe if n["managed_key"] not in paired]
    return {"published": len(notes), "keep": keep, "groups": groups, "excluded": excluded,
            "pending_passages": pending_rows}
