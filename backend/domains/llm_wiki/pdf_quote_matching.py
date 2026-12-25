"""Full-span PDF matching with explicit ambiguity; never accept a quote prefix."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from collections.abc import Callable, Iterator
from typing import Protocol


class TextPage(Protocol):
    def count_chars(self) -> int: ...
    def get_text_range(self, index: int = 0, count: int = -1) -> str: ...


def compact(text: str) -> str:
    """Ignore layout whitespace, retaining every letter, accent and punctuation."""
    return "".join(char.casefold() for char in text if not char.isspace() and char != "\u00ad")


def occurrences(text: str, query: str) -> list[tuple[int, int]]:
    if not query:
        return []
    result = []
    start = text.find(query)
    while start >= 0:
        result.append((start, start + len(query)))
        start = text.find(query, start + 1)
    return result


def unique_span(text: str, quote: str, context: str = "") -> tuple[int, int] | None:
    matches = occurrences(text, compact(quote))
    if len(matches) == 1:
        return matches[0]
    anchors = occurrences(text, compact(context))
    if len(anchors) == 1:
        left, right = anchors[0]
        matches = [(a, b) for a, b in matches if left <= a and b <= right]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class PageTextIndex:
    text: str
    indices: tuple[int, ...]

    def find(self, quote: str, context: str = "") -> tuple[int, int] | None:
        span = unique_span(self.text, quote, context)
        if span is None:
            return None
        first, last = self.indices[span[0]], self.indices[span[1] - 1]
        return first, last - first + 1



def paragraph_span(index: PageTextIndex, page_text: str, paragraph: int, source: str,
                   quote: str, normalize: Callable[[str], str] = compact) -> tuple[int, int] | None:
    """Bind a quotation to one extracted paragraph and its native PDF character positions."""
    from backend.domains.llm_wiki.documents import split_paragraphs

    parts = split_paragraphs(page_text)
    if not 1 <= paragraph <= len(parts) or parts[paragraph - 1] != source:
        return None
    body = normalize(source)
    matches = occurrences(body, normalize(quote))
    if len(matches) != 1:
        return None
    local = matches[0]
    before = normalize(parts[paragraph - 2])[-48:] if paragraph > 1 else ""
    after = normalize(parts[paragraph])[:48] if paragraph < len(parts) else ""
    window = before + body + after
    original = normalize(page_text)
    source_start = sum(len(normalize(part)) for part in parts[:paragraph - 1])
    original_windows = occurrences(original, window)
    native_windows = occurrences(index.text, window)
    if len(original_windows) != 1 or len(native_windows) != 1:
        return None
    if original_windows[0][0] + len(before) != source_start:
        return None
    native_start = native_windows[0][0] + len(before)
    source_end = source_start + len(body)
    native_end = native_start + len(body)
    if paragraph == 1 and native_start != 0 or paragraph == len(parts) and native_end != len(index.text):
        return None
    # A locally unique window can move between repeated quotes if the decoders
    # disagree on reading order. Bind its paragraph to at least one page edge.
    prefix_matches = original[:source_end] == index.text[:native_end]
    suffix_matches = original[source_start:] == index.text[native_start:]
    if not (prefix_matches or suffix_matches):
        return None
    first = index.indices[native_start + local[0]]
    last = index.indices[native_start + local[1] - 1]
    return first, last - first + 1

def index_page(page: TextPage, *, preserve_soft_hyphens: bool = False) -> PageTextIndex:
    # PDFium text-string offsets can differ from character-list offsets.
    # Read individual native characters so rectangle indices stay exact.
    text, indices = [], []
    for index in range(page.count_chars()):
        raw = page.get_text_range(index, 1)
        value = (''.join(ch.casefold() for ch in raw if not ch.isspace())
                 if preserve_soft_hyphens else compact(raw))
        text.append(value)
        indices.extend([index] * len(value))
    return PageTextIndex("".join(text), tuple(indices))


def normalized_pdf_span(page: TextPage, quote: str, context: str = "") -> tuple[int, int] | None:
    return index_page(page).find(quote, context)


def reconcile_unknown_characters(index: PageTextIndex, extracted_page: str) -> PageTextIndex:
    """Use an independent PDF decoder only when the entire page aligns exactly.

    PDFium may emit U+FFFE for a mapped glyph. Never guess its value from a
    requested quote: another PDF decoder must agree on every other character
    and on the complete page length. An independently decoded soft hyphen may
    be omitted from search text while retaining the surrounding native indices.
    """
    text = compact(extracted_page)
    if len(text) != len(index.text):
        text = "".join(char.casefold() for char in extracted_page if not char.isspace())
    if len(text) != len(index.text):
        return index
    # A shared replacement glyph remains unresolved at its original index; it
    # must not prevent independent recovery elsewhere on the same aligned page.
    # An undecoded glyph cannot supply a value for a different native character.
    if any(b in {"\ufffe", "\ufffd"} and a != b for a, b in zip(index.text, text, strict=True)):
        return index
    if any(a != b and a != "\ufffe" for a, b in zip(index.text, text, strict=True)):
        return index
    if "\u00ad" in text:
        retained = [(char, position) for char, position in zip(text, index.indices, strict=True)
                    if char != "\u00ad"]
        return PageTextIndex("".join(char for char, _ in retained),
                             tuple(position for _, position in retained))
    return PageTextIndex(text, index.indices)

def reconcile_page_layout(page: TextPage, index: PageTextIndex, extracted: str) -> PageTextIndex:
    """Recover mixed known and undecoded glyphs only after full independent page alignment."""
    resolved = reconcile_unknown_characters(index, extracted)
    if resolved is not index or '\u00ad' not in extracted:
        return resolved
    # A decoded soft hyphen disappeared from the normal search index, while an
    # undecoded one still occupies a native position. Compare both intact streams.
    native = index_page(page, preserve_soft_hyphens=True)
    if native.text == index.text:
        return index
    aligned = reconcile_unknown_characters(native, extracted)
    return index if aligned is native else aligned

_PAGE_TRIAL = ContextVar("page_trial", default=False)


@contextmanager
def whole_page_trial() -> Iterator[None]:
    """Only for offline editions extracted as whole pages, never paragraph guesses."""
    token = _PAGE_TRIAL.set(True)
    try:
        yield
    finally:
        _PAGE_TRIAL.reset(token)


def inferred_paragraph(extracted: str, context: str, quote: str) -> tuple[int, str] | None:
    """Infer an omitted locator only from a unique normalized source quotation or full paragraph."""
    from backend.domains.llm_wiki.documents import split_paragraphs
    if not context and len(occurrences(compact(extracted), compact(quote))) != 1:
        return None
    if _PAGE_TRIAL.get() and context and "".join(context.split()) == "".join(extracted.split()):
        return 0, context
    candidates = [(i, part) for i, part in enumerate(split_paragraphs(extracted), 1)
                  if (not context or part == context) and compact(quote) in compact(part)]
    return candidates[0] if len(candidates) == 1 else None



def plain_span_agrees_with_page_edge(
    page: TextPage, extracted: str, quote: str, match: tuple[int, int],
    paragraph: int = 0, context: str = "",
) -> bool:
    """Verify the native offsets of a plain quote when another glyph is unknown."""
    source = "".join(char.casefold() for char in extracted if not char.isspace())
    offsets = [i for i, char in enumerate(source) if char != "\u00ad"]
    hits = occurrences(compact(source), compact(quote))
    if len(hits) > 1 and paragraph:
        from backend.domains.llm_wiki.documents import split_paragraphs

        parts = split_paragraphs(extracted)
        if not 1 <= paragraph <= len(parts) or parts[paragraph - 1] != context:
            return False
        start = sum(len(compact(part)) for part in parts[:paragraph - 1])
        end = start + len(compact(context))
        hits = [(first, last) for first, last in hits if start <= first and last <= end]
    if len(hits) != 1:
        return False
    a, b = hits[0]
    source_start, source_end = offsets[a], offsets[b - 1] + 1
    raw = index_page(page, preserve_soft_hyphens=True)
    start, count = match
    selected = [i for i, pos in enumerate(raw.indices) if start <= pos < start + count]
    if not selected:
        return False
    native_start, native_end = selected[0], selected[-1] + 1
    if compact(raw.text[native_start:native_end]) != compact(quote):
        return False

    def same_known_characters(native: str, decoded: str) -> bool:
        return len(native) == len(decoded) and all(
            left == right or left == "\ufffe" for left, right in zip(native, decoded, strict=True)
        )

    def agrees(native: str, decoded: str, *, reverse: bool = False) -> bool:
        if same_known_characters(native, decoded):
            return True
        # If page size and quote offsets agree from both edges, bind by a
        # unique adjacent anchor even if unrelated characters differ.
        anchor = decoded[:16]
        page_anchor = anchor[::-1] if reverse else anchor
        if (len(anchor) != 16 or native[:16] != anchor or len(occurrences(source, page_anchor)) != 1
                or len(occurrences(raw.text, page_anchor)) != 1):
            return False
        if len(source) == len(raw.text) and len(decoded) == len(native):
            return True
        # A decoder may omit one character outside the quote and its anchor.
        if len(quote) < 16 or len(decoded) != len(native) + 1:
            return False
        mismatch = next((i for i, (left, right) in enumerate(zip(native, decoded))
                         if left not in (right, "\ufffe")), len(native))
        return same_known_characters(native[mismatch:], decoded[mismatch + 1:])

    return (agrees(raw.text[:native_start][::-1], source[:source_start][::-1], reverse=True)
            or agrees(raw.text[native_end:], source[source_end:]))



def flagged_hyphen_span(page: TextPage, extracted: str, paragraph: int, source: str,
                       quote: str, is_hyphen: Callable[[int], bool]) -> tuple[int, int] | None:
    """Confirm discretionary hyphens at the same offsets in two independent paragraph readings."""
    if not source or not quote:
        return None
    # Resolve the exact source spelling before comparing the two decoders.
    # Folded characters can occupy multiple positions in the normalized stream.
    offsets = [position for position, char in enumerate(source) for _ in compact(char)]
    local = unique_span(compact(source), quote)
    if local is None:
        return None
    literal = source[offsets[local[0]]:offsets[local[1] - 1] + 1]
    raw = index_page(page, preserve_soft_hyphens=True)
    text = "".join("\u00ad" if char == "\ufffe" and is_hyphen(index) else char
                   for char, index in zip(raw.text, raw.indices, strict=True))

    def preserve_hyphens(value: str) -> str:
        return "".join(char.casefold() for char in value if not char.isspace())
    # The compact offsets omit discretionary hyphens at the quote boundaries.
    # Retain an explicit spelling and verify it against both paragraph readings.
    if "\u00ad" in quote:
        literal = quote
    # A full match can independently recover other undecoded glyphs around the
    # quote. Discretionary hyphens must already be decoded or flagged natively.
    original = preserve_hyphens(extracted)
    if len(raw.text) == len(original) and not any(
        native != decoded and (
            native != "\ufffe" or decoded == "\ufffd"
            or (is_hyphen(position) != (decoded in {"\u00ad", "-"}))
        )
        for native, decoded, position in zip(raw.text, original, raw.indices, strict=True)
    ):
        text = original
    if paragraph == 0 and _PAGE_TRIAL.get() and "".join(source.split()) == "".join(extracted.split()):
        # Require full-page agreement including every discretionary hyphen.
        if len(raw.text) != len(original) or any(
            a != b and not (a == "\ufffe" and b in {"-", "\u00ad"} and is_hyphen(pos))
            for a, b, pos in zip(raw.text, original, raw.indices, strict=True)
        ):
            return None
        hits = occurrences(original, preserve_hyphens(literal))
        if len(hits) != 1 or len(occurrences(compact(source), compact(quote))) != 1:
            return None
        start, stop = hits[0]
        first = raw.indices[start]
        return first, raw.indices[stop-1] - first + 1
    return paragraph_span(PageTextIndex(text, raw.indices), extracted, paragraph,
                          source, literal, normalize=preserve_hyphens)


def control_hyphen_span(index: PageTextIndex, quote: str,
                        verified: Callable[[int], bool]) -> tuple[int, int] | None:
    """PDFium exposes U+0002 as U+FFFE in ranges. Verify each native glyph."""
    offsets = [i for i, char in enumerate(quote) if char == "\x02"]
    if not offsets or "\ufffe" in quote or "\u00ad" in quote or any(
        not i or i + 1 == len(quote) or not quote[i-1].isalpha() or not quote[i+1].isalpha()
        for i in offsets
    ):
        return None
    target = compact(quote.replace("\x02", "\ufffe"))
    matches = occurrences(index.text.replace("-", "\ufffe"), target.replace("-", "\ufffe"))
    if len(matches) != 1:
        return None
    first, end = matches[0]
    if index.text[first:end] != target:
        return None
    if not all(verified(index.indices[first+i]) for i, ch in enumerate(target) if ch == "\ufffe"):
        return None
    start = index.indices[first]
    return start, index.indices[end-1] - start + 1


def trial_layout_span(index: PageTextIndex, extracted: str, context: str, quote: str,
                      verified: Callable[[int], bool]) -> tuple[int, int] | None:
    if not _PAGE_TRIAL.get():
        return None
    return verified_layout_span(index, extracted, context, quote, verified)


def verified_layout_span(index: PageTextIndex, extracted: str, context: str, quote: str,
                         verified: Callable[[int], bool]) -> tuple[int, int] | None:
    """Require full independent page agreement for small-cap glyph names and flagged dashes."""
    import re

    if (not context or not quote
            or "".join(context.split()) != "".join(extracted.split())
            or any(c in extracted + quote for c in ("\ufffe", "\ufffd", "\u00ad"))
            or len(occurrences(compact(extracted), compact(quote))) != 1):
        return None

    raw = compact(extracted)
    start, stop = occurrences(raw, compact(quote))[0]
    glyph = re.compile(r"/([a-z])\.sc")
    for match in glyph.finditer(raw):
        if any(match.start() < edge < match.end() for edge in (start, stop)):
            return None

    def decoded(text: str) -> str:
        return glyph.sub(r"\1", text)

    native = "".join("-" if c == "\ufffe" and verified(p) else c
                     for c, p in zip(index.text, index.indices, strict=True))
    target = decoded(compact(quote))
    if native != decoded(raw) or (target == compact(quote) and "-" not in target):
        return None
    hits = occurrences(native, target)
    if len(hits) != 1:
        return None
    a, b = hits[0]
    if a != len(decoded(raw[:start])) or b != len(decoded(raw[:stop])):
        return None
    first = index.indices[a]
    return first, index.indices[b-1] - first + 1
