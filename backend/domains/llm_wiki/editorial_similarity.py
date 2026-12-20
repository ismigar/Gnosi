"""Find a second explanation of a claim even when it cites unrelated originals."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
import re
from typing import Any

from backend.domains.llm_wiki.chunking import record
from backend.domains.llm_wiki.semantic_context import terms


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
        norm = math.sqrt(math.fsum(w * w for w in weights.values()))
        vector = {word: w / norm for word, w in weights.items()}
        vectors.append(vector)
    return vectors, frequency


def _claim_words(text: str) -> list[str]:
    """Normalize regular plurals for lexical nomination only, never for citation matching."""
    return [word.removesuffix("s") for word in re.findall(r"[^\W\d_]+", text.casefold())
            if len(word) > 4]


def phrase_restatements(items: list[tuple[object, dict[str, Any]]], single: set[str],
                       quotes: list[set[tuple[str, str]]]) -> list[tuple[float, int, int]]:
    """Find a rare formulation reused across sections, in independently titled drafts."""
    from backend.domains.llm_wiki.semantic_repairs import original_spans

    vectors, _ = prose_vectors(items)
    titles = [set(_claim_words(note["title"])) for _, note in items]
    bodies = [set(_claim_words(note["body_md"])) for _, note in items]
    postings: dict[tuple[object, tuple[str, ...]], list[int]] = defaultdict(list)
    for i, (origin, note) in enumerate(items):
        if not note.get("_section_key"):
            continue
        phrases: set[tuple[str, ...]] = set()
        for sentence in original_spans(note["body_md"]):
            words = _claim_words(sentence)
            phrases.update(zip(words, words[1:], words[2:]))
        for phrase in sorted(phrases):
            postings[origin, phrase].append(i)
    scores: dict[tuple[int, int], float] = {}
    for (_, phrase), positions in postings.items():
        # A frequent turn of phrase or label does not show a repeated claim.
        if len(positions) not in (2, 3) or len(set(phrase)) != 3:
            continue
        for offset, i in enumerate(positions):
            for j in positions[:offset]:
                note, other = items[i][1], items[j][1]
                if note["_section_key"] == other["_section_key"] or quotes[i] & quotes[j]:
                    continue
                if any(record(note.get("dimensions")).get(k) !=
                       record(other.get("dimensions")).get(k) for k in single):
                    continue
                home = (titles[i] & titles[j]) - set(phrase)
                cross = ((titles[i] & bodies[j]) | (titles[j] & bodies[i])) - (home | set(phrase))
                score = math.fsum(w * vectors[j].get(word, 0) for word, w in vectors[i].items())
                if home and len(cross) >= 2 and score >= .15:
                    priority = score + min(len(cross), 6) / 20 + .10 / len(positions)
                    scores[j, i] = max(scores.get((j, i), 0.), priority)
    return sorted(((score, j, i) for (j, i), score in scores.items()), reverse=True)


def related_claims(items: list[tuple[object, dict[str, Any]]], single: set[str],
                   quotes: list[set[tuple[str, str]]], *,
                   repeated_titles: bool = False) -> list[tuple[float, int, int]]:
    """Score only the prose of compatible notes. Keep the search sparse on long books."""
    vectors, frequency = prose_vectors(items)
    titles = [terms(note["title"]) for _, note in items] if repeated_titles else []
    bodies = [terms(note["body_md"]) for _, note in items] if repeated_titles else []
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
            score = math.fsum(w * vectors[j].get(word, 0) for word, w in vector.items())
            # Parallel titles can point to one answer explained in different words.
            # Accept a lower prose score only with both strong title overlap and
            # independent shared terms in the explanations, not common topic alone.
            repeated = False
            if repeated_titles and score >= .10:
                shared_title = titles[i] & titles[j]
                shared_body = (bodies[i] & bodies[j]) - shared_title
                repeated = (len(shared_title) >= 4 and len(shared_body) >= 2
                            and len(shared_title) / min(len(titles[i]), len(titles[j])) >= .70)
            if score >= .30 or repeated:
                distant.append((score, j, i))
    return sorted(distant, reverse=True)
