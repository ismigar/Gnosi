"""Select usable earlier drafts once, keeping immutable primary evidence separate."""
from __future__ import annotations

from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.review_selection import passage_key

Row = dict[str, Any]


def usable(note: Row) -> bool:
    return not (note.get("source_limitations") or note.get("review_status") == "pending"
                or "_review_omission" in note or note.get("needs_specialist")
                or note.get("validation_issues") or note.get("unresolved_issues"))


def _eligible(engine: Any) -> Row:
    state = engine.state
    flags = {key for channel in ("observations", "review_drafts")
             for obs in state.get(channel, {}).values() for key in obs.get("review_passages", [])}
    blocked = {(str(c["id"]), s["id"]) for c in engine.reader.chunks for s in records(c.get("segments"))
               if passage_key(s) in flags} if flags else set()
    result = {}
    for owner, plan in state["plans"].items():
        limited = {r["segment_id"] for r in records(plan.get("coverage")) if r.get("source_limitations")}
        notes = [n for n in records(plan.get("notes")) if usable(n)
                 and (owner, n.get("source_segment_id")) not in blocked and n.get("source_segment_id") not in limited]
        result[owner] = {**plan, "notes": notes}
    return result


def prepare(engine: Any, selected: list[Row]) -> tuple[Row, list[Row], list[Row]]:
    from backend.domains.llm_wiki.claim_memory import _identity, offer
    from backend.domains.llm_wiki.semantic_context import auxiliary_limit, reading_context

    reader = engine.reader
    plans = _eligible(engine)
    policy = engine.state.get("claim_memory")
    known: list[Row] = []
    cited: list[Row] = []
    if policy and getattr(engine.deps, "reviewer", None):
        known, cited = offer(reader.chunks, selected, plans, engine.deps.count_tokens,
                             auxiliary_limit(reader.budget, 24, 1800), reader.dimensions,
                             original_quotes=policy in (2, 3))
        if known:
            # Exclude only the offered owner/segment/content identity, never just a matching title.
            offered = {idea["id"] for idea in known}
            for owner, plan in plans.items():
                plan["notes"] = [note for note in plan["notes"] if _identity(owner, note) not in offered]
    context = reading_context(reader.chunks, selected, plans, engine.deps.count_tokens, reader.budget)
    return context, known, cited


def distinct_observations(observations: Row) -> list[dict[str, object]]:
    """Preserve the positions of matching batches without repeating their prose."""
    from backend.domains.llm_wiki.chunking import encoded

    positions: dict[str, list[int]] = {}
    for number, item in enumerate(observations.values(), 1):
        positions.setdefault(encoded(item), []).append(number)
    return [{"text": text, **({"occurrences": len(rows), "observation_numbers": rows} if len(rows) > 1 else {})}
            for text, rows in positions.items()]


def distinct_previews(chunks: list[dict[str, object]], plans: Row) -> list[dict[str, object]]:
    """Coalesce identical full drafts within a document, before excerpting.

    Only navigation is compacted. Keep every citation and note in the original plan.
    """
    from backend.domains.llm_wiki.chunking import encoded

    owners = {str(c["id"]): (i, c.get("origin_id") or c.get("origin_label")) for i, c in enumerate(chunks, 1)}
    groups: dict[str, Row] = {}
    for owner, plan in plans.items():
        position, document = owners.get(owner, (0, None))
        for note in records(plan.get("notes")):
            if not usable(note):
                continue
            title, body = note.get("title"), note.get("body_md")
            key = encoded([document or owner, title, body, note.get("dimensions")])
            item = groups.setdefault(key, {"title": title, "body_md": body, "text": f"{title} {body}", "_positions": []})
            item["_positions"].append(position)
    return list(groups.values())
