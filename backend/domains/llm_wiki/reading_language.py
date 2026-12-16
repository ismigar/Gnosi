"""Resolve a book's automatic prose language once, without changing quoted text."""
from __future__ import annotations

from collections import Counter
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records

AUTO = "the main language detected in the source"
# Frequent function words rather than subject terms, names or metadata. Require
# several distinct markers, enough running text and a clear winner.
# Common words like "es", "que", "cada", "una" and "no" are compatible
# with multiple languages. They must never cast the deciding votes.
_MARKERS = {
    "ca": "els dels als pels amb fins quan què perquè però aquest aquesta aquests aquestes seva seves seus més també són és pot poden fer sense això allò té cal hem doncs quina quins quines altres",
    "es": "los las unos unas sin pero cuando donde qué hay estos estas sus muy también más puede pueden hacer porque desde hasta tiene debe según así aunque cualquier quienes además entonces y pues sólo ya cómo ningún mismo esto decir usted ellos mientras éste tener",
    "en": "the is are was were have has this these those that with for and not you they can which from when their there would should could about some any also into what only",
    "fr": "des aux du dans une et est sont avec pour par sur mais cette ces pas plus sans peut aussi nous vous ses ou comme dont être elles tout lorsque chaque faut leur leurs quelques selon",
}
_WORDS = {code: set(words.split()) for code, words in _MARKERS.items()}
# Common articles, prepositions and connectors can rule out a monolingual
# passage even when a PDF extractor has collapsed the space between columns.
# These overlap across languages, so never use them to assign a language.
_ROMANCE = frozenset("el la les le lo de del al un una en es que se con para si cada por il gli di che da".split())
_ENGLISH = frozenset("of to we if our by it how your my each why who be been them".split())
_WORD = re.compile(r"[^\W\d_]+")
# Ignore bounded quotations for detection only. The reader always receives
# the unmodified source, including quotations in other languages.
_QUOTED = re.compile(r'“[^”]{1,2048}”|«[^»]{1,2048}»|"[^"]{1,2048}"')
# PDF columns and parallel translations often share one physical line.
# Keep both cells in the denominator even if one has no distinctive markers.
_BOUNDARY = re.compile(r"[.!?…\n\r\t|/;:–—•]+| {2,}|\s[^\w\s]+\s| (?=[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ])")


def _dominates(sentences: list[list[str]], code: str, total: int) -> bool:
    # Count the amount of prose in each language, not the number of function
    # words. In parallel translations one language can use many more of them.
    supported = 0
    others = {word for key, terms in _WORDS.items() if key != code for word in terms}
    others.update(_ROMANCE if code == "en" else _ENGLISH)
    for words in sentences:
        # Keep sentences and segments separate. Only subdivide long stretches
        # of uninterrupted text to limit the influence of a short passage.
        parts = (len(words) + 47) // 48
        for i in range(parts):
            section = words[i * len(words) // parts:(i + 1) * len(words) // parts]
            # Mixed passages (e.g. two columns read as one line) do not
            # establish a primary language, regardless of marker frequency.
            if not _WORDS[code].isdisjoint(section) and others.isdisjoint(section):
                supported += len(section)
    return supported * 3 > 2 * total


def reading_language(language: str, chunks: list[dict[str, object]], saved: dict[str, Any]) -> str:
    """An explicit choice or metadata wins. Keep paid legacy requests replayable."""
    if language != AUTO:
        return language
    if saved:
        previous = saved.get("resolved_language")
        return previous if isinstance(previous, str) and previous in _WORDS else language
    sentences = [_WORD.findall(line.casefold())
                 for chunk in chunks for passage in records(chunk.get("segments"))
                 for line in _BOUNDARY.split(_QUOTED.sub(" ", str(passage.get("text", "")))) if line]
    counts = Counter(word for sentence in sentences for word in sentence)
    total = sum(counts.values())
    if total < 60:
        return language
    scores = sorted(((sum(counts[w] for w in words), code) for code, words in _WORDS.items()), reverse=True)
    (score, code), (other, _) = scores[:2]
    if score < max(5, total * .035, other * 2) or len(_WORDS[code].intersection(counts)) < 4:
        return language
    return code if _dominates(sentences, code, total) else language
