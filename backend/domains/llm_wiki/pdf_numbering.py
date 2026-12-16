"""Cross-check printed contents against numbered headings in PDF body text."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

Number = tuple[str, ...]
_CONTENTS = re.compile(
    r"^(?:table of contents|contents|[íi]nd(?:ex|ice)|sumari[o]?|sommaire|table des matières)\b",
    re.IGNORECASE,
)
_ROOT = r"(?:[IVXLCDM]+|/{2,}|\d{1,3})"
_LEVEL = r"(?:\d{1,3}|l)\b"
# Full title matching can tolerate spaces around dots introduced by OCR.
_NUMBER = r"(?P<number>" + _ROOT + r"(?:\s*\.+\s*" + _LEVEL + r")*)"
_MARK = re.compile(r"(?<!\S)" + _NUMBER + r"-?\.?\s+(?=[¿¡«‘“\"'\(]*[^\W\d_])")
# For interruptions, inspect every potential start independently. A prose
# ending like "page 17." must not consume the next "2. Title". Keep compact
# references like II.6.1 together so their inner digits do not start sections.
_LABEL = re.compile(r"(?<!\w)" + _ROOT + r"(?:\.+" + _LEVEL + r")*(?=$|[\s.:…)\]–—-])")
_PAGE = re.compile(r"(?:\s+|[.…]+)\d{1,5}\b(?!\.)")
_WORD = re.compile(r"\w+")
_SENTENCE = re.compile(r"[.?!](?:\d+)?\s+$")
# Interruption is deliberately more conservative than positive title matching.
_BOUNDARY_END = re.compile(r"""[.?!…:\n][\d»”’"')\]}]*[\s–—•(\[«“‘-]*$""")
_NOTE_AUTHOR = re.compile(r"[ \t]((\d{1,3})\.\s+[A-Z]\.\s+[A-Z]\.)\s+[A-Z][a-z]+\b")
_NOTE_START = re.compile(r"^\s*(\d{1,3})\.\s+(?=[^\W\d_])")
_PAGE_ABBR = re.compile(r"\b(?:pp?|p[aáà]gs?)\.[ \t]+$", re.IGNORECASE)


def _number(mark: re.Match[str]) -> Number:
    return tuple(re.split(r"\s*\.+\s*", mark["number"].replace("l", "1").replace("/", "I")))


def _words(text: str) -> tuple[str, ...]:
    return tuple(word.casefold() for word in _WORD.findall(text))


def _marks(text: str) -> list[re.Match[str]]:
    # A printed page number just before a Roman chapter is not another heading.
    result = []
    for mark in _MARK.finditer(text):
        if mark["number"].isdigit():
            if _MARK.match(text, mark.end()):
                continue
            if (
                mark.start() >= 2
                and mark[0].strip().isdigit()
                and not text[mark.start() - 2].isdigit()
            ):
                continue
        result.append(mark)
    return result


@dataclass(frozen=True)
class Heading:
    number: Number
    title: str


def _entries(text: str, *, marked: bool) -> list[Heading]:
    wrapped_page = bool(re.search(r"-\s+\d+\s+", text))
    text = re.sub(r"(?<=\w)-\s+(?:\d+\s+)?(?=\w)", "", text)
    marks = _marks(text)
    result = []
    for index, mark in enumerate(marks):
        tail = text[mark.end() : marks[index + 1].start() if index + 1 < len(marks) else None]
        page = _PAGE.search(tail)
        title = tail[: page.start() if page else None].strip(" .…")
        if (page or marked or wrapped_page) and 1 <= len(title) <= 140 and _words(title):
            result.append(Heading(_number(mark), title))
    return result


def _contents(texts: list[str]) -> tuple[set[int], list[Heading]]:
    """Only treat a contiguous opening list as contents, never examples later in a book."""
    rows: set[int] = set()
    entries: list[Heading] = []
    for index, text in enumerate(texts):
        marked = bool(_CONTENTS.match(text))
        if not rows and index > max(10, len(texts) // 5):
            break
        if not rows and not marked and not re.search(r"[.…]{2,}\s*\d", text):
            continue
        found = _entries(text, marked=marked)
        # A repeated number at the start of the paragraph normally opens
        # the body. An integer embedded in its prose is not a page number.
        if rows and not marked and (mark := _MARK.match(text)):
            if any(_number(mark) == entry.number for entry in entries):
                break
        if rows and not found and not marked and not re.search(r"[.…]{2,}\s*\d+$", text):
            break
        rows.add(index)
        entries.extend(found)
    return rows, entries


def _prefix(title: str, body: str) -> str:
    """Return original body spelling, stopping before any following prose."""
    tokens = _WORD.finditer(body)
    end = 0
    for word in _words(title):
        token = next(tokens, None)
        if not token or token[0].casefold() != word:
            return ""
        end = token.end()
    while end < len(body) and body[end] in "?!»”":
        end += 1
    return body[:end]


def _aligned_number(
    number: Number,
    active: Number,
    body: str,
    by_number: dict[Number, list[str]],
) -> Number:
    # Only reconcile a misread root if a full title matches a known sibling
    # and there is no equally supported direct match in the printed contents.
    if len(active) != len(number) or len(number) < 2 or active[1:-1] != number[1:-1]:
        return number
    sibling = (*active[:-1], number[-1])
    if sibling == number or not any(_prefix(t, body) for t in by_number.get(sibling, [])):
        return number
    if number[0].replace("I", "1") != active[0].replace("I", "1") and any(
        _prefix(t, body) for t in by_number.get(number, [])
    ):
        return number
    return sibling


def _variant(title: str, body: str, number: Number, active: Number) -> str:
    # A final adjective can differ between a printed index and the body.
    # Require the next numbered sibling and a clear start of prose.
    if len(number) < 2 or active[:-1] != number[:-1] or int(active[-1]) + 1 != int(number[-1]):
        return ""
    words = _words(title)
    if not 3 <= len(words) <= 8:
        return ""
    tokens = list(_WORD.finditer(body[:200]))
    n = len(words)
    if (len(tokens) > n and tuple(m[0].casefold() for m in tokens[:n-1]) == words[:-1]
            and tokens[n-1][0].islower() and tokens[n][0][0].isupper()):
        return body[:tokens[n-1].end()]
    return ""


def _printed_matches(
    text: str,
    by_number: dict[Number, list[str]],
    active: Number,
) -> list[Heading]:
    result: list[Heading] = []
    end = 0
    for mark in _marks(text):
        gap = text[end : mark.start()]
        if gap.strip() and (result or not _SENTENCE.search(gap)):
            continue
        number = _number(mark)
        if result and number[:-1] != result[-1].number:
            break
        body = text[mark.end() :]
        number = _aligned_number(number, active, body, by_number)
        for title in by_number.get(number, []):
            if prefix := _prefix(title, body) or _variant(title, body, number, active):
                end = mark.end() + len(prefix)
                result.append(Heading(number, text[mark.start() : end]))
                break
    return result


def _index(entries: list[Heading]) -> dict[Number, list[str]]:
    result: dict[Number, list[str]] = defaultdict(list)
    for entry in entries:
        result[entry.number].append(entry.title)
        # OCR often prints chapter I as 1 in the contents and vice versa.
        if entry.number[0] in {"I", "1", "II", "11", "III", "111"}:
            root = entry.number[0].translate(str.maketrans("1I", "I1"))
            result[(root, *entry.number[1:])].append(entry.title)
    for titles in result.values():
        titles.sort(key=len, reverse=True)
    return result


def _ordinal(value: str) -> int:
    if value.isdigit():
        return int(value)
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    digits = [values[v] for v in value]
    return sum(-x if x < y else x for x, y in zip(digits, [*digits[1:], 0], strict=True))


def _root_peers(candidates: dict[int, Heading], roots: set[str]) -> set[str]:
    peers: set[str] = set()
    observed = {(r.isdigit(), _ordinal(r)) for r in roots}
    for item in candidates.values():
        if len(item.number) != 1:
            continue
        label = item.number[0]
        ordinal = _ordinal(label)
        if (label.isdigit(), ordinal - 1) in observed:
            observed.add((label.isdigit(), ordinal))
            peers.add(label)
    return peers


def _bare_root(options: list[tuple[int, Heading]], texts: list[str], first_child: int | None) -> int | None:
    """Resolve competing labels before their first child, never inside its subtree."""
    ranked = []
    for index, item in options:
        if first_child is not None and index >= first_child:
            continue
        label = item.title.split(maxsplit=1)[1]
        word = _WORD.search(label)
        continuation = texts[index][len(item.title):].lstrip()
        first_word = _WORD.search(continuation)
        if not word or (first_word and first_word[0][0].islower()):
            continue
        if word[0][0].islower() and (continuation or first_child is None):
            continue
        # Prefer a complete heading. Break ties in favour of the label
        # closest to its children, or the first label for a leaf chapter.
        ranked.append((not continuation, index if first_child is not None else -index, index))
    return max(ranked)[2] if ranked else None


def _body_candidates(lines: list[str], texts: list[str], matches: dict[int, list[Heading]]) -> dict[int, Heading]:
    # Separate explicit numbering from ambiguous bare numerals and pronouns.
    # Only a heading can establish descent. Rejected prose is never a boundary.
    candidates: dict[int, Heading] = {}
    bare: dict[Number, list[tuple[int, Heading]]] = defaultdict(list)
    for index, line in enumerate(lines):
        if len(line) > 140 or line.endswith((".", ",", ";", ":")):
            continue
        if (mark := _MARK.match(line)) and len(_marks(line)) == 1:
            heading = Heading(_number(mark), line)
            if "." in mark[0]:
                candidates[index] = heading
            else:
                bare[heading.number].append((index, heading))
    explicit = [(i, h.number) for i, h in candidates.items()]
    explicit.extend((i, h.number) for i, group in matches.items() for h in group)
    roots = {number for _, number in explicit if len(number) == 1}
    first_child: dict[Number, int] = {}
    for i, number in sorted(explicit):
        if len(number) > 1:
            first_child.setdefault(number[:1], i)
    for number, choices in bare.items():
        if number in roots:
            continue
        chosen = _bare_root(choices, texts, first_child.get(number))
        if chosen is not None:
            candidates[chosen] = Heading(number, lines[chosen])
    return dict(sorted(candidates.items()))


def _standalone(lines: list[str], texts: list[str], matches: dict[int, list[Heading]]) -> dict[int, list[Heading]]:
    """An isolated numbered sentence or list is insufficient evidence of an outline."""
    candidates = _body_candidates(lines, texts, matches)
    known = {h.number for group in matches.values() for h in group}
    numbers = known | {item.number for item in candidates.values()}
    parents = Counter(number[:-1] for number in numbers)
    prefixes = {number[:depth] for number in numbers for depth in range(1, len(number))}
    # Once a top-level chapter is corroborated by a descendant, the
    # next chapter can stand alone. An ordinary flat list has no such root.
    roots = {n[0] for n in prefixes if len(n) == 1 and n in numbers}
    peers = _root_peers(candidates, roots)
    return {
        index: [item]
        for index, item in candidates.items()
        if item.number in prefixes or (len(item.number) == 1 and item.number[0] in peers)
        or any(item.number[:depth] in numbers for depth in range(1, len(item.number)))
        or (len(item.number) > 1 and parents[item.number[:-1]] > 1)
    }


def _inline_label(text: str, gap: str, mark: re.Match[str]) -> bool:
    if not _BOUNDARY_END.search(gap):
        return False
    # A parenthetical cross-reference can follow an abbreviation ending
    # in a period, as can a page number at the end of a citation.
    if text.startswith(")", mark.end()) and gap.rfind("(") > gap.rfind(")"):
        return False
    if mark[0].isdigit():
        # Flattened footnote callouts are attached to a sentence, with
        # neither whitespace before the number nor punctuation after it.
        if gap.endswith(".") and text[mark.end():mark.end() + 1].isspace():
            return False
        if _PAGE_ABBR.search(gap) and not text[mark.end():].strip(" ."):
            return False
    return True


def _reference_labels(text: str) -> list[range]:
    """Only exempt the actual list markers and initials, never later labels."""
    authors = list(_NOTE_AUTHOR.finditer(text))
    spans = [range(*m.span(1)) for m in authors]
    # A leading footnote must have an explicit successor in the same list.
    first = _NOTE_START.match(text)
    if first and len(text) > 140 and any(int(m[2]) == int(first[1]) + 1 for m in authors):
        spans.append(range(*first.span(1)))
    return spans


def possible_heading(text: str, confirmed: list[Heading] | None, *, roman_chapters: bool) -> bool:
    """Stop inference on an unresolved label, even next to a confirmed parent."""
    titles = iter(h.title for h in confirmed or ())
    title = next(titles, None)
    # When chapters themselves use Arabic numbers, even a bibliographic
    # list could start a chapter, so do not discount its labels.
    references = _reference_labels(text) if roman_chapters else []
    end = 0
    for mark in _LABEL.finditer(text):
        if mark.start() < end:
            continue
        if title and text.startswith(title, mark.start()):
            end = mark.start() + len(title)
            title = next(titles, None)
            continue
        gap = text[end:mark.start()]
        if _WORD.search(gap) and not _inline_label(text, gap, mark):
            continue
        if any(mark.start() in span for span in references):
            continue
        return True
    return title is not None


def numbered_headings(
    texts: list[str],
    first_lines: list[str],
) -> tuple[set[int], dict[int, list[Heading]]]:
    """Return contents rows to exclude and body headings keyed by original paragraph."""
    rows, headings, _, _ = numbered_outline(texts, first_lines)
    return rows, headings


def numbered_outline(
    texts: list[str],
    first_lines: list[str],
) -> tuple[set[int], dict[int, list[Heading]], frozenset[int], bool]:
    """Also distinguish body headings matched to the printed table of contents."""
    rows, entries = _contents(texts)
    by_number = _index(entries)
    matches = {}
    active: Number = ()
    for index, text in enumerate(texts):
        if index not in rows and (found := _printed_matches(text, by_number, active)):
            matches[index] = found
            active = found[-1].number
    indexed = frozenset(matches)
    # Printed contents often stop at level two. Corroborate lower levels
    # using the actual body, excluding the contents themselves and titles
    # with a conflicting printed entry.
    body = ["" if i in rows or i in matches else line for i, line in enumerate(first_lines)]
    for i, group in _standalone(body, texts, matches).items():
        if group[0].number not in by_number:
            matches[i] = group
    roots = {item.number[0] for item in entries if len(item.number) == 1}
    roman_chapters = bool(roots) and all(not root.isdigit() for root in roots)
    return rows, matches, indexed, roman_chapters


def heading_label(title: str) -> str:
    """Compare native and printed titles even when only one includes a number."""
    mark = _MARK.match(title.upper())
    return " ".join(_words(title[mark.end() :] if mark else title))
