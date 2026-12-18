"""Document-level editorial triage: comparison is not authority to delete."""
from __future__ import annotations

from collections import Counter, defaultdict
import re
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.note_language import _LITERAL

Row = dict[str, Any]
_EDITORIAL_FRAMES = re.compile(
    r"\b(?:ejempl\w*|exempl\w*|illustrat\w*|recap\w*|resum\w*|en síntesis|en conclusi[oó]n|"
    r"worked example|in summary|en bref|en conclusion|por ejemplo|per exemple)\b", re.I)
_WORD = re.compile(r"[^\W\d_]+")
_STOP = frozenset(
    "desde donde cuando sobre entre cada parte forma manera diferentes permite puede pueden "
    "porque también entonces después antes mismo misma hacia algunas algunos utilizar estos estas "
    "their which about these where there would should could between through using same other across "
    "aquest aquesta aquests aquestes també permet permeten poden mentre entre forma perquè cadascun "
    "cette comme entre ainsi peuvent lorsque chaque selon avec leurs".split())
# Normalization is for retrieval only. It never proves paraphrase or citation equivalence.
_SUFFIX = re.compile(r"(aciones|ación|acions|ació|ements|ement|ando|iendo|mente|iques|ique|ing|ar|er|es|s)$")


def _terms(text: str) -> set[str]:
    result = set()
    for word in _WORD.findall(text.casefold()):
        if len(word) >= 5 and word not in _STOP:
            stem = _SUFFIX.sub("", word)
            result.add(stem if len(stem) >= 4 else word)
    return result


def _quoted(note: Row) -> tuple[set[str], set[str]]:
    citations = records(note.get("citations"))
    return ({str(c["segment_id"]) for c in citations},
            _terms(" ".join(str(c["quote"]) for c in citations)))


def nominations(items: list[tuple[object, Row]], single: set[str]) -> list[tuple[float, int, int]]:
    """Compare every eligible draft with its strongest same-source neighbours.

    Themes, short common expressions, section boundaries and counts cannot
    authorize a merge. Return ordered candidates for the independent review.
    """
    profiles = [(_terms(n["title"]), _terms(_LITERAL.sub(" ", n["body_md"])), *_quoted(n),
                 bool(_EDITORIAL_FRAMES.search(n["title"] + " " + n["body_md"]))) for _, n in items]
    frequency = Counter((origin, word) for (origin, _), (title, body, _, quote, _) in zip(items, profiles, strict=True)
                        for word in title | body | quote)
    by_term: dict[tuple[object, str], list[int]] = defaultdict(list)
    by_segment: dict[tuple[object, str], list[int]] = defaultdict(list)
    candidates = []
    sizes = Counter(origin for origin, _ in items)
    for i, (origin, n) in enumerate(items):
        title, body, segments, quote, example = profiles[i]
        rare = {w for w in title | body | quote if frequency[origin, w] <= max(8, min(64, sizes[origin] // 4))}
        possible = {j for word in rare for j in by_term[origin, word]}
        possible.update(j for segment in segments for j in by_segment[origin, segment][-64:])
        for w in rare:
            by_term[origin, w].append(i)
        for k in sorted(segments):
            by_segment[origin, k].append(i)
        for j in sorted(possible):
            other = items[j][1]
            first, explanation, spans, literal, illustration = profiles[j]
            title_overlap = title & first
            shared_answer = body & explanation
            shared_primary = spans & segments
            cross = (first & (body | quote)) | (title & (explanation | literal))
            related_evidence = quote & literal
            example_pair = (example or illustration) and (bool(shared_primary) or
                len(related_evidence) >= 3 and len(shared_answer) >= 2 and bool(cross))
            repeated = (len(title_overlap) >= 2 and len(shared_answer) >= 2 and
                        len(title_overlap | shared_answer) >= 4 and len(cross) >= 3)
            if not (example_pair or repeated):
                continue
            conflicting = any(record(n.get("dimensions")).get(k) != record(other.get("dimensions")).get(k)
                              for k in single)
            # Semantically different classifications may be compatible only
            # after an independent, explicitly verified classification proof.
            if conflicting:
                continue
            weight = sum(1 / frequency[origin, w] ** .5 for w in title_overlap | (shared_answer & cross))
            score = weight + min(len(shared_answer), 8) * .10 + min(len(related_evidence), 6) * .08
            score += .50 * bool(shared_primary) + .36 * bool(example_pair)
            candidates.append((score, j, i))
    return sorted(candidates, key=lambda x: (-x[0], x[1], x[2]))


TRIAGE_GUIDANCE = (
    " This is an editorial choice after reading the whole source, not a coverage or quantity target."
    " For each document_triage candidate, choose one editorial_choices disposition: independent if the"
    " two answers change what the reader learns or does in different ways; support if the second piece"
    " is evidence, an illustration, recap or qualification of one underlying answer; redundant if both"
    " fully express the same answer under the same conditions. The principle can occur in either note."
    " For support or redundant, submit the checked same_claim rewrite in edits, with every literal citation,"
    " condition and attribution retained. Never turn the example's subject into an independent finding."
    " When a recap covers several independent findings, do not replace them with a generic statement."
    " If unsure, choose independent or omit the decision; neither approves any change."
)


def choices(pairs: list[list[Row]], answer: Row) -> Row:
    """Only candidate-specific, proof-bearing support or restatement decisions can merge."""
    required = {i for i, pair in enumerate(pairs, 1) if pair[0].get("_document_editorial")}
    if not required:
        return answer
    proposed = records(answer.get("editorial_choices"))
    counts = Counter(c["pair"] for c in proposed if c.get("pair") in required)
    adopt = {c["pair"] for c in proposed if counts[c.get("pair")] == 1
             and c.get("disposition") in ("support", "redundant")}
    edits = [e for e in records(answer.get("edits")) if e["pair"] not in required or
             (e["pair"] in adopt and e["action"] == "same_claim")]
    return {**answer, "edits": edits, "combine": [i for i in answer.get("combine", []) if i not in required]}


def exact_redundancy(notes: list[Row]) -> tuple[list[Row], int]:
    """The offline path folds only byte-equivalent, bound content from one edition."""
    groups: dict[str, int] = {}
    kept: list[Row] = []
    removed = 0
    for note in notes:
        citations = records(note.get("citations"))
        document = note.get("source_document_key")
        snapshots = {c.get("snapshot_id") for c in citations}
        if (not document or not note.get("origin_id") or not note.get("managed_key")
                or not note.get("title") or not note.get("body_md") or len(snapshots) != 1
                or None in snapshots or "" in snapshots or note.get("review_status") == "pending"
                or note.get("source_limitations") or note.get("review_placeholder")
                or any(c.get("origin_id") != note.get("origin_id") or not c.get("segment_id")
                       or not c.get("quote") or not c.get("locator") for c in citations)):
            kept.append(note)
            continue
        # The note's claim, qualifiers, attribution, classification and links
        # remain exactly as written. Page and paragraph provenance stays per quote.
        key = encoded([document, sorted(snapshots), *[note.get(k) for k in (
            "origin_id", "title", "body_md", "dimensions", "classification_reason", "review_status")]])
        if key not in groups:
            groups[key] = len(kept)
            kept.append(note)
            continue
        index = groups[key]
        old = kept[index]
        # Do not let an explicit page ID or ambiguous generated destination
        # disappear because a later citation has the same prose.
        if note["managed_key"] == old["managed_key"]:
            kept.append(note)
            continue
        evidence = list({encoded(c): c for c in [*records(old["citations"]), *citations]}.values())
        kept[index] = {**old, "citations": evidence}
        removed += 1
    if not removed:
        return notes, 0
    return [{**note, "position": i} for i, note in enumerate(kept, 1)], removed
