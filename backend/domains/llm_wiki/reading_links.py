"""Resolve generated navigation against the current Knowledge index."""

from __future__ import annotations

import re
from collections import defaultdict

from backend.domains.vault.composer.link_context import link_targets, literal_wiki_prefix

_WIKILINK = re.compile(
    r"(?P<embed>!?)\[\[(?P<target>[^\[\]\n|#]+)(?P<section>#[^\[\]\n|]+)?"
    r"(?:\|(?P<label>[^\[\]\n]+))?\]\]"
)


def refresh_reading_links(notes: list[dict[str, object]], index: list[dict[str, object]]) -> None:
    """Bind explicit link proposals without changing reviewed prose or evidence."""
    titles_by_id: dict[str, str] = {}
    ids_by_title: dict[str, set[str]] = defaultdict(set)
    for row in index:
        identifier = str(row.get("id") or "").strip()
        title = str(row.get("title") or "").strip()
        if not identifier or not title or re.search(r"[\[\]\n|#]", identifier):
            continue
        titles_by_id[identifier] = min(title, titles_by_id.get(identifier, title))
        ids_by_title[title.casefold()].add(identifier)
    sibling_titles = {str(note.get("title") or "").strip().casefold() for note in notes}

    for note in notes:
        body = note.get("body_md")
        if not isinstance(body, str) or "[[" not in body:
            continue
        visible, _ = link_targets(body)
        for match in reversed(list(_WIKILINK.finditer(visible))):
            start, end = match.span()
            if body[start:end] != visible[start:end] or literal_wiki_prefix(
                start, match.start("target"), body, visible
            ):
                continue
            target = match["target"].strip()
            section = match["section"] or ""
            label = match["label"]
            matches = ids_by_title.get(target.casefold(), set())
            identifier = target if target in titles_by_id else next(iter(matches)) if len(matches) == 1 else ""
            if target not in titles_by_id and target.casefold() in sibling_titles:
                continue  # New sibling notes have no assigned IDs yet.
            if identifier:
                display = label or (target if target != identifier else titles_by_id[identifier]) + section
                replacement = f"{match['embed']}[[{identifier}{section}|{display}]]"
                if re.search(r"[\[\]\n|]", display):
                    replacement = f"{match['embed']}[[{identifier}{section}]]"
            else:
                replacement = label or target + section
            body = body[:start] + replacement + body[end:]
        note["body_md"] = body
