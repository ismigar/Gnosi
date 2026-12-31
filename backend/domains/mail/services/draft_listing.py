"""Reconcile local drafts with the provider without treating an old receipt as proof."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Row = dict[str, Any]


def _matches(draft: Row, message: Row) -> bool:
    marker = draft.get("internet_message_id")
    uid = draft.get("imap_uid")
    return bool(marker and marker == message.get("internet_message_id")
                and (not uid or str(uid) == message.get("imap_uid")))


def mirrored_ids(drafts: list[Row], rows: list[Row]) -> set[str]:
    by_marker = {row.get("internet_message_id"): row for row in drafts if row.get("internet_message_id")}
    found = set()
    for message in rows:
        draft = by_marker.get(message.get("internet_message_id"))
        if draft and _matches(draft, message):
            found.add(draft["id"])
    return found


def find_mirrors(
    listing: Callable[..., Row], email: str, drafts: list[Row], search: str | None = None,
) -> set[str]:
    """Look up candidate headers across page boundaries, including UID-less receipts."""
    candidates = {row["internet_message_id"]: row.get("imap_uid") for row in drafts
                  if row.get("internet_message_id")}
    found: set[str] = set()
    offset = 0
    while candidates:
        result = listing(email, folder="DRAFTS", search=search, limit=100, offset=offset,
                         draft_candidates=candidates)
        if result.get("error"):
            raise RuntimeError("Unable to verify mail draft identities")
        rows = result.get("messages", [])
        found.update(mirrored_ids(drafts, rows))
        offset += len(rows)
        if offset >= result.get("total", offset) or len(found) == len(candidates):
            break
        if not rows:
            raise RuntimeError("Incomplete mail draft identities")
    return found


def imap_draft_page(
    listing: Callable[..., Row], email: str, folder: str, search: str | None,
    limit: int, offset: int, matching: list[Row],
) -> tuple[Row, list[Row]]:
    # Offsets from the UI include the local-only rows prepended to page one.
    known = find_mirrors(listing, email, matching, search) if offset else set()
    local = [draft for draft in matching if draft["id"] not in known]
    result = listing(email, folder=folder, search=search, limit=limit, offset=max(0, offset - len(local)))
    if not offset and not result.get("error"):
        rows = result.get("messages", [])
        known = mirrored_ids(matching, rows)
        if result.get("total", len(rows)) > len(rows):
            unseen = [draft for draft in matching if draft["id"] not in known]
            known.update(find_mirrors(listing, email, unseen, search))
        local = [draft for draft in matching if draft["id"] not in known]
    return result, local


def merge_draft_page(result: Row, drafts: list[Row], local: list[Row], first: bool) -> Row:
    mirrors = {draft["internet_message_id"]: draft for draft in drafts if draft.get("internet_message_id")}
    rows = []
    for message in result.get("messages", []):
        mirror = mirrors.get(message.get("internet_message_id"))
        if mirror and _matches(mirror, message):
            message = mirror
        rows.append(message)
    return {
        **result,
        "messages": (local if first else []) + rows,
        "total": result.get("total", len(rows)) + len(local),
    }
