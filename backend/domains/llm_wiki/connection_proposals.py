"""Local selection and grounding for read-only Brain connection proposals."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from itertools import combinations

from markdown_it import MarkdownIt
from markdown_it.rules_inline.state_inline import StateInline
from markdown_it.token import Token

from backend.domains.llm_wiki.brain_fields import fonts_ids
from backend.domains.llm_wiki.semantic_context import terms
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.services.field_resolver import get_meta_value
from backend.services.plugin_fields import bindings
from backend.services.relation_links import strip_item
from backend.utils.open_values import iterable_values

Note = dict[str, str]


class _ExcerptParser(MarkdownIt):
    """Recognize link boundaries without retaining destinations or rendering."""

    def normalizeLink(self, url: str) -> str:
        # Even a non-renderable file URI belongs to the link. Mask it at the
        # parser boundary so nested parentheses and references stay intact.
        return "#"


_LEGACY_RELATIONS = {"font", "fonts", "source", "sources", "fuente", "fuentes"}
# Match the search preview length. Bound the total independently of the size
# of the Brain, even when titles or non-ASCII text are unusually large.
_EXCERPT_LENGTH = 1200
_MAX_NOTES_BYTES = 32 * 1024
_FRONTMATTER = re.compile(r"^---[ \t]*(?:\r?\n|$)", re.MULTILINE)
_WIKILINK = re.compile(r"!?\[\[[^\]\n]*\]\]")
_BARE_URL = re.compile(r"\b(?:[a-z][a-z0-9+.-]*://|file:|gnosi-cite:|mailto:)\S+", re.IGNORECASE)


def _wiki_reference(state: StateInline, silent: bool) -> bool:
    """Only recognize standalone wiki references after CommonMark links and images."""
    # During lookahead the brackets may still belong to a nested citation label.
    if silent:
        return False
    match = _WIKILINK.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    state.push("wiki_reference", "", 0)
    state.pos = match.end()
    return True


_MARKDOWN = _ExcerptParser("commonmark")
_MARKDOWN.inline.ruler.after("image", "wiki_reference", _wiki_reference)


def _text(value: object) -> str:
    # json.loads accepts unpaired surrogates, but the UTF-8 queue cannot.
    if not isinstance(value, str) or re.search(r"[\ud800-\udfff]", value):
        return ""
    return value.strip()


def source_fields(table: dict[str, object], config: dict[str, object]) -> list[str]:
    """Resolve source relations once, including configured pre-binding fields."""
    configured = {
        row.get("relation_property_id") for row in iterable_values(config.get("source_tables") or [])
        if isinstance(row, dict) and row.get("relation_property_id")
    }
    fields = []
    for prop in iterable_values(table.get("properties") or []):
        if not isinstance(prop, dict):
            continue
        role = bindings(prop).get("llm-wiki", "")
        names = [prop.get("name"), *iterable_values(prop.get("aliases") or [])]
        legacy = any(_text(name).partition("·")[0].strip().casefold() in _LEGACY_RELATIONS for name in names)
        unbound = not role and prop.get("type") == "relation" and (prop.get("id") in configured or legacy)
        if role.startswith("source:") or unbound:
            fields.append(str(prop.get("id") or prop.get("name") or ""))
    return fields


def source_id(meta: PageMetadata, table: dict[str, object], fields: list[str]) -> str:
    """Prefer the processed resource over editable relations and legacy links."""
    managed = _text(meta.get("llm_wiki_resource_id"))
    if managed:
        return managed
    linked: set[str] = set()
    for field in fields:
        value = get_meta_value(meta, table, field)
        for raw in value if isinstance(value, list) else [value]:
            key = _text(strip_item(raw))
            if key and not key.startswith("[["):
                linked.add(key)
    if not linked:
        linked.update(fonts_ids(meta, table))
    # Arbitrary ordering of multiple relations cannot establish independence.
    return next(iter(linked)) if len(linked) == 1 else "?"


def _literal_parts(token: Token, body: str) -> Iterator[str]:
    """Retain original text without mixing prose across links or HTML."""
    children = token.children or []
    if token.content in body and not any(
        item.type in {"link_open", "image", "wiki_reference", "html_inline"} for item in children
    ):
        yield token.content
        return
    linked = False
    for item in children:
        if item.type in {"link_open", "link_close"}:
            linked = item.type == "link_open"
        elif not linked and item.type == "text" and item.content in token.content and item.content in body:
            yield item.content.removesuffix(" — ")


def _paragraphs(body: str) -> tuple[str, str]:
    """Identify headings before omitting comments, keeping citations separate."""
    tokens = _MARKDOWN.parse(body)
    prose: list[str] = []
    quotes: list[str] = []
    target = prose
    for index, token in enumerate(tokens):
        if token.type != "inline":
            continue
        parent = tokens[index - 1]
        if parent.type == "heading_open":
            target = quotes if parent.tag == "h3" and token.content == "Cites" else prose
        elif parent.type == "paragraph_open":
            for part in _literal_parts(token, body):
                target.extend(
                    piece.strip() for piece in _BARE_URL.split(part)
                    if any(char.isalnum() for char in piece)
                )
    return "\n\n".join(prose), "\n\n".join(quotes)


def excerpt(markdown: str) -> str:
    """Keep note prose and quotations, without YAML or generated link targets."""
    body = markdown.removeprefix("\ufeff")
    if _FRONTMATTER.match(body):
        parts = _FRONTMATTER.split(body, maxsplit=2)
        if len(parts) != 3:
            return ""
        body = parts[2]
    prose, quotes = _paragraphs(body)
    if quotes:
        # Keep a sample of the original passage even on a long reading note.
        # Double newlines prevent evidence from crossing omissions.
        available = _EXCERPT_LENGTH - 2
        tail = quotes[:max(400, available - len(prose))]
        result = (prose[:available - len(tail)].rstrip() + "\n\n" + tail).strip()
    else:
        result = prose[:_EXCERPT_LENGTH].rstrip()
    return result if any(char.isalnum() for char in result) else ""


def comparable(notes: list[Note]) -> bool:
    """A permanent note can participate without a source relation."""
    if len(notes) < 2:
        return False
    if any(n["note_type"] == "permanent" for n in notes):
        return True
    return len({n["source"] for n in notes} - {"?"}) >= 2


def _eligible_group(group: list[Note]) -> bool:
    if any(n["note_type"] == "permanent" for n in group):
        return True
    sources = {n["source"] for n in group}
    return "?" not in sources and len(sources) >= 2


def has_new_group(notes: list[Note], focus: set[str], pending: set[frozenset[str]]) -> bool:
    """Every eligible triple contains an eligible pair touching the same focus."""
    for left, right in combinations(notes, 2):
        pair = frozenset((left["id"], right["id"]))
        if (focus and focus.isdisjoint(pair)) or not _eligible_group([left, right]):
            continue
        if pair not in pending:
            return True
        for third in notes:
            if third["id"] in pair or (pair | {third["id"]}) in pending:
                continue
            if _eligible_group([left, right, third]):
                return True
    return False


def _ranked(notes: list[Note], focus: set[str]) -> list[Note]:
    """Favor distinctive terms shared across resources, then interleave sources."""
    vocabulary = {n["id"]: terms(n["title"] + "\n" + n["excerpt"]) for n in notes}
    counts = Counter(word for words in vocabulary.values() for word in words)
    origins: dict[str, set[str]] = defaultdict(set)
    for n in notes:
        if focus and n["id"] not in focus:
            continue
        for word in vocabulary[n["id"]]:
            origins[word].add(n["source"] if n["note_type"] == "lectura" else n["id"])

    def priority(note: Note) -> tuple[bool, float, str]:
        key = note["id"]
        source = note["source"] if note["note_type"] == "lectura" else key
        score = sum(1 / counts[w] for w in sorted(vocabulary[key])
                    if origins.get(w) and origins[w] != {source})
        return key not in focus, -score, key

    rounds: dict[str, int] = defaultdict(int)
    ordered: list[tuple[int, Note]] = []
    for note in sorted(notes, key=priority):
        group = note["source"] if note["note_type"] == "lectura" else ""
        ordered.append((rounds[group], note))
        rounds[group] += 1
    return [note for _, note in sorted(ordered, key=lambda row: row[0])]


def select_notes(notes: list[Note], focus: set[str]) -> list[Note]:
    """Choose one bounded comparison packet. Small collections retain every note."""
    if not any(n["note_type"] == "permanent" for n in notes):
        notes = [n for n in notes if n["source"] != "?"]
    if not comparable(notes) or (focus and not any(n["id"] in focus for n in notes)):
        return []
    sizes = {n["id"]: len(json.dumps(n, ensure_ascii=False).encode()) + 2 for n in notes}
    if sum(sizes.values()) <= _MAX_NOTES_BYTES:
        return notes
    remaining = _MAX_NOTES_BYTES
    chosen = []
    for note in _ranked(notes, focus):
        size = sizes[note["id"]]
        if size <= remaining:
            chosen.append(note)
            remaining -= size
    if focus and not any(n["id"] in focus for n in chosen):
        return []
    return chosen if comparable(chosen) else []


def _supported(quote: str, note: Note) -> bool:
    if not any(char.isalnum() for char in quote) or quote.startswith("#"):
        return False
    return any(quote in passage for passage in note["excerpt"].split("\n\n"))


def validate(item: dict[str, object], notes: dict[str, Note]) -> dict[str, object] | None:
    """Validate a whole relationship. Never salvage it by deleting a member."""
    members, evidence = item.get("member_ids"), item.get("evidence")
    if not isinstance(members, list) or not isinstance(evidence, list):
        return None
    if not 2 <= len(members) <= 3 or len(evidence) != len(members):
        return None
    ids = [_text(value) for value in members]
    if len(set(ids)) != len(ids) or not all(key in notes for key in ids):
        return None
    group = [notes[key] for key in ids]
    if not _eligible_group(group):
        return None
    quotes = [_text(value) for value in evidence]
    if not all(_supported(q, n) for q, n in zip(quotes, group, strict=True)):
        return None
    title, why, kind = _text(item.get("title")), _text(item.get("why")), _text(item.get("kind")).lower()
    if not title or not why or kind not in {"connection", "support", "contradiction", "gap"}:
        return None
    return {
        "title": title, "kind": kind, "why": why, "evidence": quotes,
        "member_ids": ids, "member_titles": [n["title"] for n in group],
    }
