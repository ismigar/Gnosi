"""Bidirectional, read-only trace. Similarity nominates evidence, never clears a risk."""
from __future__ import annotations

from collections import defaultdict
from heapq import nsmallest
import re

from .claim_alignment import incompatible, terms
from .editorial_correspondence import correspondence
from .editorial_evidence import Evidence, Row
from .editorial_relation import relation
from .editorial_inventory import structural_match
from .synthesis_grounding import supported_note

_PART = re.compile(r"(?<=[.!?])\s+|\n+")
_NEG = re.compile(r"\b(?:no|not|never|mai|sense|sin|without|nunca)\b", re.I)
_CONDITION = re.compile(r"\b(?:si|if|unless|només|only|solo|sólo|excepte|except)\b", re.I)
_MODAL = re.compile(r"\b(?:pot|podria|podrien|poden|may|might|could|puede|podría|possible)\b", re.I)
_RELATION = re.compile(r"\b(?:correlaci[oó]|correlation|associaci[oó]|association|associat|associated)\b", re.I)
_CAUSE = re.compile(r"\b(?:causa|causes?|provoca|caused|produeix)\b", re.I)


def signals(text: str, candidate: str) -> list[str]:
    reasons = []
    if not structural_match(text, candidate):
        reasons.append("quantity")
    if bool(_NEG.search(text)) != bool(_NEG.search(candidate)):
        reasons.append("polarity")
    for marker, code in ((_CONDITION, "condition"), (_MODAL, "certainty")):
        if marker.search(text) and not marker.search(candidate):
            reasons.append(code)
    if _RELATION.search(text) and _CAUSE.search(candidate) and not _CAUSE.search(text):
        reasons.append("causation")
    if incompatible(text, [candidate]) or incompatible(candidate, [text]):
        reasons.append("roles_or_scope")
    return reasons


def _best_match(tools: Evidence, idea: Row, books: set[int], candidates: set[int],
                sources: list[set[str]], sentences: list[list[tuple[str, set[str]]]],
                words: set[str]) -> tuple[tuple[bool, float, bool, int, int] | None, list[str]]:
    text = idea["text"]
    best = None
    for i in sorted(candidates):
        if not sources[i] or len(books) != 1 or {tools.source[k] for k in sources[i]} != books:
            continue
        for j, (sentence, tokens) in enumerate(sentences[i]):
            overlap = len(tokens & words)
            exact = text == sentence
            if not exact and not overlap:
                continue
            rank = (exact, 2 * overlap / max(1, len(tokens) + len(words)), i in idea["candidates"], -i, -j)
            if best is None or rank > best:
                best = rank
    quotes = [tools.passage(k) for k in idea["sources"]
              if k in tools.segments and k not in tools.ambiguous] if len(books) == 1 else []
    # A translated quotation can have almost no lexical overlap with
    # its paraphrase. Require a unique match within shared segments.
    if quotes and (best is None or not best[0]):
        matches = []
        for pos in idea["candidates"]:
            shared = sorted(set(idea["sources"]) & sources[pos])
            passages = [tools.passage(k) for k in shared]
            for line, (body, words_here) in enumerate(sentences[pos]):
                if passages and correspondence(text, body, passages):
                    score = 2 * len(words_here & words) / max(1, len(words_here) + len(words))
                    matches.append((False, score, True, -pos, -line))
        if len(matches) == 1:
            best = matches[0]
    return best, quotes


def trace(tools: Evidence, ideas: list[Row], notes: list[Row], language: str) -> list[Row]:
    """Look beyond the assigned note within a source, keeping citation identities separate."""
    index: dict[tuple[int, str], set[int]] = defaultdict(set)
    sources: list[set[str]] = []
    reverse: list[Row] = []
    sentences = []
    for i, note in enumerate(notes):
        issue = tools.issue(note)
        keys = set() if issue else {str(c["segment_id"]) for c in note["citations"]}
        sources.append(keys)
        parts = [p for p in _PART.split(note["body_md"]) if p.strip()]
        sentences.append([(p, terms(p)) for p in parts])
        for book in {tools.source[k] for k in keys}:
            for word in terms(note["body_md"]):
                index[book, word].add(i)
        reverse.append(dict(note=i, source_issue=issue, segments=sorted(keys),
                            unsupported=[] if issue else [j for j, p in enumerate(parts)
                                                          if not supported_note(p, [note], language)]))
    for idea in ideas:
        text = idea["text"]
        words = terms(text)
        books = {tools.source[k] for k in idea["sources"] if k in tools.source and k not in tools.ambiguous}
        candidates = set(idea["candidates"])
        if len(books) == 1:
            book = next(iter(books))
            # Limit cross-passage retrieval work, not the original citation links.
            rare = nsmallest(6, words, key=lambda w: (len(index.get((book, w), ())), w))
            for word in rare:
                postings = index.get((book, word), set())
                if len(postings) <= 24:
                    candidates.update(postings)
        best, quotes = _best_match(tools, idea, books, candidates, sources, sentences, words)
        if best is None:
            idea["trace"] = dict(reasons=["no_match"], relation=relation(text, "", quotes))
            continue
        exact, score, linked, neg_i, neg_j = best
        i, j = -neg_i, -neg_j
        aligned = sentences[i][j][0]
        reasons = [] if exact else signals(text, aligned)
        if not linked:
            reasons.append("other_passage")
        if not exact and score < 0.3:
            reasons.append("weak_match")
        passages = [tools.passage(k) for k in sorted(set(idea["sources"]) & sources[i])]
        assessment = (relation(text, aligned, passages) if linked else
                      dict(kind="unverified", reason="other_passage", origin="local"))
        idea["trace"] = dict(relation=assessment, note=i, sentence=j, score=round(score, 4), reasons=reasons,
                             shared=sorted(set(idea["sources"]) & sources[i]))
    return reverse
