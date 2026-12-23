"""Preserve explicit degrees in optional rewrites of otherwise identical clauses."""
import re
from collections import defaultdict
from collections.abc import Iterable

STRENGTH = (
    " Preserve intensity, certainty, frequency and scope in titles and prose. Even across languages,"
    " if the source could be true with less effort, intent or impact than your verb implies,"
    " choose a neutral equivalent. Keep explicit strengths and limits."
)

# Only align minimal edits. Different predicates need source-based semantic review.
_MARKERS = frozenset("""
    potser possiblement probablement sempre sovint mai lleument lleugerament molt
    profundament minuciosament exhaustivament completament només parcialment
    quizá quizás posiblemente probablemente siempre nunca ligeramente muy profundamente
    minuciosamente exhaustivamente completamente solo parcialmente
    maybe possibly probably always often never slightly very deeply thoroughly completely only partly
""".split())


def _degrees(texts: Iterable[str]) -> dict[tuple[str, ...], set[tuple[tuple[int, str], ...]]]:
    groups = defaultdict(set)
    for text in texts:
        for clause in re.split(r"[.!?;\n]+", text.casefold()):
            words: list[str] = []
            modifiers = []
            for token in re.findall(r"[^\W_]+", clause):
                if token in _MARKERS:
                    modifiers.append((len(words), token))
                else:
                    words.append(token)
            if len(words) >= 2:
                groups[tuple(words)].add(tuple(modifiers))
    return groups


def degree_changed(originals: Iterable[str], candidate: str) -> bool:
    before, after = _degrees(originals), _degrees([candidate])
    return any(before[key] != after[key] for key in before.keys() & after.keys())
