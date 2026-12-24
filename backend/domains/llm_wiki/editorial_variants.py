"""Bounded candidate search. No candidate here constitutes an editorial verdict."""
from collections.abc import Iterator, Sequence
from typing import Any
from itertools import product
import re

from .claim_final import _issues
from .note_language import mismatched_fields
from .parallel_contrast import bilingual_trial
from .reading_quality import prose_issues
from .synthesis_grounding import supported_saved


def _bases(body: str) -> Iterator[str]:
    yield body
    for hit in re.finditer(r'(?:^|(?<=\. ))“[^“”]+[.!?]”(?= |$)', body):
        yield (body[:hit.start()]+body[hit.end():]).strip()
    if not any(t in body for t in "“”"):
        sentences = re.split(r"(?<=[.!?]) +", body)
        if len(sentences) >= 4:
            for i in range(1, len(sentences)-1):
                yield " ".join(sentences[:i]+sentences[i+1:])
            for end in range(len(sentences)-1, 1, -1):
                yield " ".join(sentences[:end])
    # Redundant stand-alone extracts may be moved back to evidence only if
    # the caller verifies retention of the old text and each underlying claim.
    spans = list(re.finditer(r'(?:^|(?<=\. ))“[^“”]+”\.(?: |$)', body))
    for span in spans:
        yield (body[:span.start()] + body[span.end():]).strip()
    if spans:
        for span in reversed(spans):
            body = body[:span.start()] + body[span.end():]
        yield body.strip()


def candidates(note: dict[str, Any], alternatives: Sequence[Sequence[str]], segments: list[dict[str, object]],
               *, preserve: bool = False) -> Iterator[str]:
    """Keep provenance immutable, check each possible addition and the final note."""
    quotes = [c["quote"] for c in note["citations"]]
    if not alternatives or len(alternatives) > 6 or not quotes:
        return

    def safe(text: str, *, addition: bool = False) -> bool:
        if not text or len(text) > 1250 or any(s in text for s in ("\0", "[[", "]]", "://")):
            return False
        if not preserve and addition and text.startswith("“") and text.endswith("”") and text[1:-1] in quotes:
            return True
        proposed = dict(note, body_md=text)
        with bilingual_trial():
            return (not _issues(text, quotes) and not prose_issues(proposed, segments, "ca")
                    and supported_saved(text, [note]))

    options = []
    for group in alternatives:
        possible = [text for text in dict.fromkeys(group[:10]) if safe(text, addition=True)]
        if not possible:
            return
        options.append(possible[:4])
    seen = set()
    for parts in product(*options):
        if len(set(parts)) < len(parts):
            continue
        for base in ([note["body_md"]] if preserve else dict.fromkeys(_bases(note["body_md"]))):
            prose = [x for x in parts if not x.startswith("“")]
            blocks = [x for x in parts if x.startswith("“")]
            if blocks and not preserve and base.endswith(".”"):
                fields = (*prose, base)
                tail = re.search(r' “([^“”]+\.)”$', base)
                if tail and tail[1] in quotes:
                    fields = (base[:tail.start()], *prose)
                    blocks.insert(0, tail[0].strip())
            else:
                fields = (*prose, base) if base.endswith(".”") else (base, *prose)
            text = "\n\n".join([" ".join(filter(None, fields)), *blocks]).strip()
            if text in seen or len(text) > 1250 or "\x00" in text:
                continue
            seen.add(text)
            if len(seen) > 48:
                return
            if (len(re.sub("“[^”]*”", "", text).split()) >= 6 and safe(text)
                    and not mismatched_fields(dict(note, body_md=text), "ca")):
                yield text


def alternatives(line: str, quotes: Sequence[str]) -> Iterator[str]:
    """Offer full source sentences only, never abbreviate a formula or a contrast."""
    yield line
    # Candidate paraphrases only. The caller must independently verify both
    # coverage and source fidelity. Never change words inside a direct quote.
    if not any(t in line for t in "«»“”"):
        for pattern, replacement in ((r"\brelació entre ", "relació de "),
                                     (r"\binteractiva\b", "basada en la interacció")):
            if re.search(pattern, line):
                yield re.sub(pattern, replacement, line)
    # A translated expression must not be presented as a verbatim quotation.
    for literal in re.findall("«([^«»]+)»", line):
        if any(literal in quote for quote in quotes):
            translated = re.sub(r"^toma de conciencia\b", "presa de consciència", literal)
            if translated != literal:
                yield line.replace("«"+literal+"»", translated)
    for quote in quotes:
        if not quote or any(t in quote for t in ("\x00", ".sc/", "\n", "  ")) or ("≈" in quote and "*" in quote):
            continue
        if (quote.endswith((".", "!", "?")) and quote[0].isupper() and len(quote) <= 740):
            yield "“" + quote + "”"
