"""Find a second explanation of a claim even when it cites unrelated originals."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
import re
from typing import Any

from backend.domains.llm_wiki.chunking import record


def prose_vectors(items: list[tuple[object, dict[str, Any]]]) -> tuple[list[dict[str, float]], Counter[tuple[object, str]]]:
    """Weight distinctive words in the reviewed prose, excluding quotations."""
    rows = [Counter(w for w in re.findall(r"\w+", (n["title"] + " " + n["body_md"]).casefold()) if len(w) > 3)
            for _, n in items]
    sizes = Counter(origin for origin, _ in items)
    frequency = Counter((origin, word) for (origin, _), row in zip(items, rows, strict=True) for word in row)
    vectors: list[dict[str, float]] = []
    for i, (origin, note) in enumerate(items):
        weights = {word: (1 + math.log(tf)) * max(.25, math.log((1 + sizes[origin]) /
                                                                 (1 + frequency[origin, word])))
                   for word, tf in rows[i].items()}
        norm = math.sqrt(sum(w * w for w in weights.values()))
        vector = {word: w / norm for word, w in weights.items()}
        vectors.append(vector)
    return vectors, frequency


def related_claims(items: list[tuple[object, dict[str, Any]]], single: set[str],
                   quotes: list[set[tuple[str, str]]]) -> list[tuple[float, int, int]]:
    """Score only the prose of compatible notes. Keep the search sparse on long books."""
    vectors, frequency = prose_vectors(items)
    postings: dict[tuple[object, str], list[int]] = defaultdict(list)
    distant: list[tuple[float, int, int]] = []
    for i, (origin, note) in enumerate(items):
        vector = vectors[i]
        if not note.get("_section"):
            continue
        overlap: Counter[int] = Counter()
        for word in vector:
            if frequency[origin, word] <= 64:
                earlier = postings[origin, word]
                overlap.update(earlier)
                earlier.append(i)
        for j, shared in overlap.items():
            other = items[j][1]
            if shared < 3 or note["_section_key"] == other["_section_key"] or quotes[i] & quotes[j]:
                continue
            if any(record(note.get("dimensions")).get(k) != record(other.get("dimensions")).get(k) for k in single):
                continue
            score = sum(w * vectors[j].get(word, 0) for word, w in vector.items())
            if score >= .30:
                distant.append((score, j, i))
    return sorted(distant, reverse=True)
