"""Local selection and grounding for read-only Brain connection proposals."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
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
_STOPWORDS = frozenset({
    "para", "como", "pero", "esta", "este", "esto", "estos", "estas", "sobre", "entre",
    "puede", "pueden", "tiene", "tienen", "cuando", "desde", "donde", "también", "tambien",
    "aunque", "porque", "todo", "toda", "todos", "todas", "solo", "sólo", "cada", "hace",
    "hacer", "más", "sino", "muy", "forma", "manera", "nota", "notas", "texto", "libro",
    "aquest", "aquesta", "aquests", "aquestes", "però", "quan", "entre", "sobre", "també",
    "amb", "com", "dins", "més", "només", "pot", "poden", "tots", "totes", "cada", "fer",
    "with", "that", "this", "from", "have", "they", "their", "them", "been", "were", "will",
    "into", "more", "than", "when", "what", "which", "about", "also", "only", "does", "note",
    "dans", "pour", "avec", "plus", "sont", "mais", "cette", "comme", "tout", "tous", "peut",
})
_QUOTE_NORM = str.maketrans({
    "«": '"', "»": '"', "“": '"', "”": '"', "„": '"',
    "‘": "'", "’": "'", "´": "'",
})
_FRONTMATTER = re.compile(r"^---[ \t]*(?:\r?\n|$)", re.MULTILINE)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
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
    run: list[str] = []

    def flush() -> Iterator[str]:
        if run:
            yield "".join(run).removesuffix(" — ")
            run.clear()

    for item in children:
        if item.type in {"link_open", "link_close"}:
            yield from flush()
            linked = item.type == "link_open"
        elif item.type in {"image", "wiki_reference", "html_inline"}:
            yield from flush()
        elif not linked and item.type == "text" and item.content in token.content and item.content in body:
            run.append(item.content)
        elif not linked and item.type == "softbreak" and run:
            run.append(" ")
    yield from flush()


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
    body = _HTML_COMMENT.sub("", body)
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


def _interleave(notes: list[Note], *, per_round: int = 1) -> list[Note]:
    rounds: dict[str, int] = defaultdict(int)
    ordered: list[tuple[int, Note]] = []
    for note in notes:
        group = note["source"] if note["note_type"] == "lectura" else ""
        ordered.append((rounds[group] // per_round, note))
        rounds[group] += 1
    return [note for _, note in sorted(ordered, key=lambda row: row[0])]


def _dot(left: Sequence[float] | None, right: Sequence[float] | None) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return float(sum(a * b for a, b in zip(left, right, strict=True)))


def _filter_eligible(notes: list[Note], focus: set[str]) -> list[Note]:
    has_permanent = any(n["note_type"] == "permanent" for n in notes)
    if not has_permanent:
        return [n for n in notes if n["source"] != "?"]
    if focus and not any(n["note_type"] == "permanent" for n in notes if n["id"] in focus):
        # An unknown-source reading note outside focus can never pair with a reading-only focus.
        return [n for n in notes if n["id"] in focus or n["note_type"] == "permanent" or n["source"] != "?"]
    return notes


def _candidate_pairs(
    notes: list[Note],
    focus: set[str],
    pending: set[frozenset[str]],
    vectors: Mapping[str, Sequence[float]] | None,
) -> list[tuple[bool, float, str, str]]:
    """Score cross-source note pairs using normalized log-IDF and optional vectors."""
    by_id = {n["id"]: n for n in notes}
    vocab = {
        n["id"]: terms(n["title"] + "\n" + n["excerpt"]) - _STOPWORDS
        for n in notes
    }
    df = Counter(word for words in vocab.values() for word in words)
    total = max(len(notes), 1)
    max_df = max(12, int(0.45 * total))
    idf = {word: math.log(1 + total / freq) for word, freq in df.items() if freq <= max_df}
    postings: dict[str, list[str]] = defaultdict(list)
    for nid, words in vocab.items():
        for word in words:
            if word in idf:
                postings[word].append(nid)

    covered = {nid for group in pending for nid in group}
    anchors = [n for n in notes if not focus or n["id"] in focus]
    seen_pairs: set[frozenset[str]] = set()
    scored: list[tuple[bool, float, str, str]] = []
    vec_map = vectors or {}

    for anchor in anchors:
        aid = anchor["id"]
        a_words = vocab[aid]
        a_norm = math.sqrt(len(a_words)) if a_words else 1.0
        a_vec = vec_map.get(aid)
        shared_idf: dict[str, float] = defaultdict(float)
        for word in a_words:
            weight = idf.get(word)
            if not weight:
                continue
            for bid in postings[word]:
                if bid != aid:
                    shared_idf[bid] += weight

        candidates: list[tuple[float, str]] = []
        for bid, raw_lex in shared_idf.items():
            other = by_id[bid]
            if not _eligible_group([anchor, other]):
                continue
            pair_key = frozenset((aid, bid))
            if pair_key in pending or pair_key in seen_pairs:
                continue
            b_words = vocab[bid]
            b_norm = math.sqrt(len(b_words)) if b_words else 1.0
            score = raw_lex / (a_norm * b_norm)
            if a_vec is not None:
                score += 0.5 * max(0.0, _dot(a_vec, vec_map.get(bid)))
            candidates.append((score, bid))

        candidates.sort(key=lambda row: (-row[0], row[1]))
        for score, bid in candidates[:3]:
            pair_key = frozenset((aid, bid))
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            already_seen = aid in covered and bid in covered
            scored.append((already_seen, score, aid, bid))

    scored.sort(key=lambda row: (row[0], -row[1], row[2], row[3]))
    return scored


def _fallback_packet(notes: list[Note], sizes: dict[str, int], remaining: int) -> list[str]:
    chosen_ids: list[str] = []
    for note in _interleave(notes):
        size = sizes[note["id"]]
        if size <= remaining:
            chosen_ids.append(note["id"])
            remaining -= size
    return chosen_ids


def select_batches(
    notes: list[Note],
    focus: set[str],
    *,
    pending: set[frozenset[str]] | None = None,
    vectors: Mapping[str, Sequence[float]] | None = None,
    max_batches: int = 1,
    min_pair_score: float = 0.0,
) -> list[tuple[list[Note], list[list[str]]]]:
    """Build up to ``max_batches`` bounded 32 KB packets of high-affinity pairs."""
    notes = _filter_eligible(notes, focus)
    if not comparable(notes) or (focus and not any(n["id"] in focus for n in notes)):
        return []
    sizes = {n["id"]: len(json.dumps(n, ensure_ascii=False).encode()) + 2 for n in notes}
    pending_set = pending or set()
    pairs = _candidate_pairs(notes, focus, pending_set, vectors)
    if sum(sizes.values()) <= _MAX_NOTES_BYTES:
        return [(notes, [[a, b] for _, _, a, b in pairs[:16]])]

    by_id = {n["id"]: n for n in notes}
    batches: list[tuple[list[Note], list[list[str]]]] = []
    used_pairs: set[frozenset[str]] = set()
    used_anchors: set[str] = set()

    for batch_index in range(max(1, max_batches)):
        remaining = _MAX_NOTES_BYTES
        chosen_ids: list[str] = []
        chosen_set: set[str] = set()
        batch_pairs: list[list[str]] = []
        anchor_counts: dict[str, int] = defaultdict(int)

        ordered_pairs = sorted(
            pairs,
            key=lambda row: (row[2] in used_anchors, row[0], -row[1], row[2], row[3]),
        )
        for _, score, aid, bid in ordered_pairs:
            if batch_index > 0 and min_pair_score > 0 and score < min_pair_score:
                continue
            pair_key = frozenset((aid, bid))
            if pair_key in used_pairs or anchor_counts[aid] >= 2:
                continue
            need = (0 if aid in chosen_set else sizes[aid]) + (0 if bid in chosen_set else sizes[bid])
            if need > remaining:
                continue
            for nid in (aid, bid):
                if nid not in chosen_set:
                    chosen_set.add(nid)
                    chosen_ids.append(nid)
                    remaining -= sizes[nid]
            used_pairs.add(pair_key)
            anchor_counts[aid] += 1
            batch_pairs.append([aid, bid])

        if not chosen_ids:
            if batches:
                break
            chosen_ids = _fallback_packet(notes, sizes, remaining)
        chosen = [by_id[nid] for nid in chosen_ids]
        if focus and not any(n["id"] in focus for n in chosen):
            break
        if not comparable(chosen):
            break
        used_anchors.update(aid for aid, _ in batch_pairs)
        batches.append((chosen, batch_pairs))
        if not batch_pairs:
            break
    return batches


def select_notes(notes: list[Note], focus: set[str]) -> list[Note]:
    """Choose one bounded comparison packet. Small collections retain every note."""
    batches = select_batches(notes, focus, max_batches=1)
    return batches[0][0] if batches else []


def _norm_quote(text: str) -> str:
    return " ".join(text.translate(_QUOTE_NORM).split())


def _supported(quote: str, note: Note) -> bool:
    if not any(char.isalnum() for char in quote) or quote.startswith("#"):
        return False
    passages = note["excerpt"].split("\n\n")
    if any(quote in passage for passage in passages):
        return True
    norm = _norm_quote(quote)
    return bool(norm) and any(norm in _norm_quote(passage) for passage in passages)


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
