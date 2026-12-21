"""Document-level editorial triage: comparison is not authority to delete."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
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


# These patterns identify a source that is demonstrating a *sample note*, not
# a research paper that merely discusses a case. Require the exact primary
# citation, not only an example word added by the model.
_SAMPLE_NOTE = re.compile(
    r"\b(?:ejemplos?\s+de\s+(?:zettels?|fichas?|notas?)|exemples?\s+de\s+(?:zettels?|fitxes?|notes?)|"
    r"(?:sample|example)\s+(?:zettels?|cards?|notes?)|exemples?\s+de\s+fiches?)\b", re.I)
_SAMPLE_RECORD = re.compile(
    r"\b(?:zettel|ficha|fitxa|fiche|note|nota|card)\s+\d+\s*[:.\-]", re.I)
_NOTE_FORM = re.compile(r"\b(?:zettels?|fichas?|fitxes?|fiches?|notes?|notas?|cards?)\b", re.I)
_FORM_FIELDS = tuple(re.compile(pattern, re.I) for pattern in (
    r"\b(?:identificad\w*|identifi(?:er|ant)\w*|unique id)\b",
    r"\b(?:fechas?|dates?|data|dates)\b",
    r"\b(?:t[ií]tol|t[íi]tulos?|title|titre)\b",
    r"\b(?:etiquet\w*|tags?|metadatos|metadades|metadata|métadonnées)\b",
    r"\b(?:fuentes?|sources?|fonts?|refer[èe][nê]ci\w*)\b",
))
# Conservative vetoes, not criteria used to create/rename notes. Use source
# wording only and require unmistakable action and academic-writing context.
_WRITING_ACTIONS = tuple(re.compile(pattern, re.I) for pattern in (
    r"(?:redacci[oó]n|escriptura|rédaction|drafting|writing).{0,180}"
    r"(?:revisi[oó]n|revisar|revisió|relire|review).{0,80}(?:fichas|fitxes|notas|notes|fiches)",
    r"(?:ficha[- ]madre|fitxa[- ]mare|mother[- ]note|fiche[- ]m[eè]re).{0,140}"
    r"(?:tesis|tesi|thesis|thèse|idea central|central idea|idée centrale)",
    r"(?:p[aá]rrafo|paràgraf|paragraph|paragraphe).{0,105}"
    r"(?:idea espec[ií]fica|idea concreta|specific idea|idée précise|referencia cruzada|cross-reference)"
    r"|(?:atomicidad|atomicitat|atomicity|atomicité).{0,100}(?:p[aá]rrafo|paràgraf|paragraph|paragraphe)",
    r"(?:durante la redacci[oó]n|mentre escrius|while writing|during drafting|pendant la rédaction).{0,160}"
    r"(?:ajust|revis|new ideas|noves idees|nuevas ideas|nouvelles idées)"
    r"|(?:ajust|revisit|revisar).{0,90}(?:durante la redacci[oó]n|mentre escrius|while writing|pendant la rédaction)",
))


def _primary_quotes(note: Row) -> list[str]:
    anchor = note.get("source_segment_id")
    return [str(c.get("quote", "")) for c in records(note.get("citations"))
            if anchor and c.get("segment_id") == anchor]


def sample_evidence(note: Row) -> str:
    """Return the labelled example only if the framing is part of the citation."""
    for quote in _primary_quotes(note):
        if _SAMPLE_NOTE.search(quote) and _SAMPLE_RECORD.search(quote):
            return quote
    return ""


def _fields(text: str) -> set[int]:
    return {i for i, pattern in enumerate(_FORM_FIELDS) if pattern.search(text)}


def preserves_example_framing(body: str) -> bool:
    # A mere recap marker does not keep a case framed as an example.
    return bool(re.search(r"\b(?:ejempl\w*|exempl\w*|illustrat\w*|ilustra\w*|il·lustra\w*)\b", body, re.I))


def sample_support_pair(left: Row, right: Row) -> bool:
    samples = [sample_evidence(n) for n in (left, right)]
    if bool(samples[0]) == bool(samples[1]):
        return False
    source, method = (samples[0], right) if samples[0] else (samples[1], left)
    if not _NOTE_FORM.search(str(method.get("title", ""))):
        return False
    evidence = " ".join(_primary_quotes(method))
    return len(_fields(source) & _fields(evidence)) >= 2


def distinct_writing_actions(left: Row, right: Row) -> bool:
    def actions(note: Row) -> set[int]:
        evidence = " ".join(" ".join(_primary_quotes(note)).split())
        return {i for i, pattern in enumerate(_WRITING_ACTIONS) if pattern.search(evidence)}
    one, two = actions(left), actions(right)
    return len(one) == len(two) == 1 and one != two


def keep_unassigned_examples_as_evidence(notes: list[Row]) -> list[Row]:
    """When no safe match exists, preserve the draft and make its status explicit."""
    from backend.domains.llm_wiki.editorial_pending import flag

    result = []
    for note in notes:
        # A merged principle keeps its own primary citation. An example already
        # described as such in its title is not a promoted claim to correct.
        if (sample_evidence(note) and not _SAMPLE_NOTE.search(str(note.get("title", "")))
                and note.get("review_status") != "pending" and not note.get("review_placeholder")):
            note = flag(note, "sample")
        result.append(note)
    return result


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


def nominations(items: list[tuple[object, Row]], single: set[str], *, sample_policy: bool = False) -> list[tuple[float, int, int]]:
    """Compare every eligible draft with its strongest same-source neighbours.

    Themes, short common expressions, section boundaries and counts cannot
    authorize a merge. Return ordered candidates for the independent review.
    """
    samples = [sample_evidence(note) if sample_policy else "" for _, note in items]
    form_candidates = defaultdict(list)
    for i, (origin, note) in enumerate(items):
        if sample_policy and (samples[i] or (_NOTE_FORM.search(note["title"])
                and len(_fields(" ".join(_primary_quotes(note)))) >= 2)):
            form_candidates[origin].append(i)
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
        if sample_policy and i in form_candidates[origin]:
            possible.update(j for j in form_candidates[origin] if j < i and bool(samples[i]) != bool(samples[j]))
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
            source_example = sample_policy and sample_support_pair(other, n)
            if sample_policy and distinct_writing_actions(other, n):
                continue
            if not (example_pair or repeated or source_example):
                continue
            conflicting = any(record(n.get("dimensions")).get(k) != record(other.get("dimensions")).get(k)
                              for k in single)
            # Semantically different classifications may be compatible only
            # after an independent, explicitly verified classification proof.
            if conflicting:
                continue
            weight = math.fsum(1 / frequency[origin, w] ** .5 for w in sorted(title_overlap | (shared_answer & cross)))
            score = weight + min(len(shared_answer), 8) * .10 + min(len(related_evidence), 6) * .08
            score += .50 * bool(shared_primary) + .36 * bool(example_pair)
            candidates.append((score + 1.15 * source_example, j, i))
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


SAMPLE_GUIDANCE = (
    " A pair marked source_example is an explicitly labelled sample note and a possible method it demonstrates."
    " Only choose support if the method note actually teaches what the cited example demonstrates."
    " Lead with the methodological principle; preserve the example as an example in its body and keep"
    " its exact citations. Do not treat the sample topic as a claim by the author. Do not collapse distinct"
    " actions just because they belong to the same process, such as planning the argument, formulating"
    " its thesis, structuring its paragraphs and revising the notes during writing."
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
    examples = {i for i in required if pairs[i - 1][0].get("_source_example_pair")}
    for i in examples:
        if not any(c.get("pair") == i and c.get("disposition") == "support" for c in proposed):
            adopt.discard(i)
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
