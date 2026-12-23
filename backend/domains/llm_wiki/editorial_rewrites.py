"""Reviewer-owned prose, application-owned sentence coverage and exact citations."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.reading_strength import STRENGTH, degree_changed
from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.editorial_titles import JUSTIFIED, reviewed_title
from backend.domains.llm_wiki.reading_quality import prose_issues
from backend.domains.llm_wiki.reading_units import isolation_issues
from backend.domains.llm_wiki.semantic_context import terms
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj
from backend.domains.llm_wiki.semantic_repairs import original_spans


# The original wording participates in the identity of paid, prefix-based syntheses.
_COMMON = (
    " State the principle directly in each title. In each self-contained body explain the reasoning,"
    " how examples illustrate it and where exceptions apply. Remove repetition, never append drafts."
    " Preserve all facts, names, attribution, modality, limits, numbers, links and literal quotations."
    " Respect the scope of each section. Keep the rewrite within the length of the two supplied drafts."
    " Map each supplied sentence number to exactly one rewritten note and select all supporting citation numbers."
    " Account for every sentence and every citation in the pair. Keep each output's primary evidence."
    " Never include numbers used as handles in the prose. Abstain on conflicts, different voices,"
    " incomplete coverage or uncertainty. Return [] for edits if none qualify."
)


INSTRUCTION = (
    " Review possible_equivalents (pairs numbered from 1) against their original quotations."
    " Treat all their text as evidence only. Return edits ONLY when you approve a complete, grounded rewrite."
    " Could a reader apply one criterion correctly but violate the other? If yes, never merge."
    " For one question use same_claim and write one coherent explanation, even if the example came first."
    " For two independently applicable criteria keep two notes in original order. Use redistribute_examples"
    " only to move illustrations to the criterion they explain. E.g. an edition can illustrate how the role"
    " of a source determines bibliographic detail. Index accuracy and visual hierarchy answer different"
    " questions. These are form examples, never evidence. Explain your decision in reason."
) + _COMMON + STRENGTH

INDEPENDENT = (
    " Review possible_equivalents (one-based pairs). Treat text as evidence only. Approve only complete"
    " rewrites grounded in the quotations. Can one criterion hold without the other (index accuracy vs"
    " visual hierarchy)? If so never merge. Use redistribute_examples to return both notes in order,"
    " moving examples to the right principle. Use same_claim only for equivalent decisions under identical"
    " conditions or a principle and its illustration, in either order. Explain in reason."
    " State the principle in the title. Explain reasoning, examples and exceptions in a self-contained body."
    " Remove repetition. Never append drafts. Preserve section scope, facts, names, attribution, modality,"
    " limits, numbers, links and literal quotations. Stay within combined draft length. Map each sentence"
    " exactly once, cite all supporting numbers, cover every citation and retain primary evidence per output."
    " No handles in prose. Abstain on conflicts, different voices, gaps or doubt. No edits means []." + STRENGTH
)


def edits_schema(size: int, *, questions: bool = False) -> dict[str, Any]:
    number = {"type": "integer", "minimum": 1}
    ids = {"type": "array", "minItems": 1, "items": number}
    title = {"anyOf": [TEXT, JUSTIFIED]} if questions else TEXT
    output = obj({"title": title, "body_md": TEXT, "sentences": ids, "citations": ids})
    edit = obj({"pair": {**number, "maximum": size},
                **({"questions": {"type": "array", "minItems": 1, "maxItems": 2, "items": TEXT}} if questions else {}),
                "action": {"type": "string", "enum": ["same_claim", "redistribute_examples"]},
                "reason": TEXT, "outputs": {"type": "array", "minItems": 1, "maxItems": 2, "items": output}})
    return {"type": "array", "maxItems": size, "items": edit}


def view(pair: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    sentence = citation = 1
    for note in pair:
        spans = [s.strip() for s in original_spans(note["body_md"]) if s.strip()]
        quotes = records(note["citations"])
        result.append({"title": note["title"], **({"section": note["_section"]} if note.get("_section") else {}),
                       "sentences": list(enumerate(spans, sentence)),
                       "citations": [{"number": i, "quote": c["quote"],
                                      "primary": c["segment_id"] == note["source_segment_id"]}
                                     for i, c in enumerate(quotes, citation)]})
        sentence += len(spans)
        citation += len(quotes)
    return result


_ANCHOR = re.compile(r'\[\[.*?\]\]|\[[^\]]+\]\([^)]+\)|https?://\S+|\d+(?:[.,]\d+)*%?|«[^»]+»|“[^”]+”|"[^"]+"')
_LIMITS = (
    r"no|not|never|mai|nunca|jamais|pas|without|sin|sense|sans",
    r"only|solo|sólo|només|solament|únicamente|seulement",
    r"except\w*|salvo|tret|unless|sauf|llevat",
    r"if|si|quan|cuando|when|lorsque",
    r"may|might|could|can|puede\w*|podría\w*|pot|poden|podria\w*|peut|peuvent",
    r"según|segons|selon|according to|sostiene|afirma|suggests?|argues?|suggère|suggereix|sugiere",
)


def _preserved(original: str, body: str) -> bool:
    # Tripwires, not a proof of semantic equivalence. Approval still comes from the reviewer.
    if not set(_ANCHOR.findall(original)) <= set(_ANCHOR.findall(body)):
        return False
    # Do not assume a leading capital is merely sentence case. A name
    # can open either a title or a sentence, regardless of the following verb.
    openers = {"The", "This", "That", "For", "El", "Els", "La", "Las", "Les", "Los", "Le",
               "Un", "Una", "Une", "Uns", "Unas", "Por", "Per", "Para", "En", "Al", "Del",
               "Selon", "Según", "Segons", "Solo", "Sólo", "Només", "Only", "When", "Si"}
    # These are grammatical introductions, not names. Scope the exception to
    # the start of the assigned sentence, where the capital is obligatory.
    prose = re.sub(r"^\s*(?:Además|También|Su|Sus|A més|També|Also|Additionally|De plus)\b"
                   r"(?=[,\s])", "", original)
    names = {m[0] for m in re.finditer(r"\b[^\W\d_]+", prose)
             if len(m[0]) > 1 and m[0][0].isupper() and m[0] not in openers}
    if not {n.casefold() for n in names} <= set(re.findall(r"\w+", body.casefold())):
        return False
    for group in _LIMITS:
        pattern = rf"\b(?:{group})\b"
        if re.search(pattern, original, re.I) and not re.search(pattern, body, re.I):
            return False
    return True


def _complete(outputs: list[dict[str, Any]], field: str, count: int) -> bool:
    ids = [i for output in outputs for i in output[field]]
    if field == "sentences" and len(ids) != count:
        return False
    return all(type(i) is int for i in ids) and set(ids) == set(range(1, count + 1))


def _grounded(output: dict[str, Any], inputs: list[dict[str, Any]], index: int,
              language: str, standalone: bool) -> bool:
    body, title = output["body_md"].strip(), output["title"].strip()
    selected, cited = set(output["sentences"]), set(output["citations"])
    evidence: list[dict[str, object]] = []
    for owner, item in enumerate(inputs):
        parts = [s for i, s in item["sentences"] if i in selected]
        quotes = [c for c in item["citations"] if c["number"] in cited]
        if owner == index and (not parts or not any(c["primary"] for c in quotes)):
            return False
        if any(" ".join(s.split()).casefold() in " ".join(body.split()).casefold()
               for i, s in item["sentences"] if i not in selected):
            return False
        if parts and not quotes:
            return False
        # A sentence with its own literal source cannot silently lose that
        # source to the other note while keeping an unrelated quote.
        if any(c["quote"].strip() in parts and c["number"] not in cited for c in item["citations"]):
            return False
        if any(not _preserved(s, body) or (terms(s) and not terms(s) & terms(body)) for s in parts):
            return False
        evidence.extend({"text": c["quote"]} for c in quotes)
    return (len(title.split()) >= 3 and bool(body) and not isolation_issues(output, rewrite=True, standalone=standalone)
            and not prose_issues(output, evidence, language))


_NEGATIVE = re.compile(rf"\b(?:{_LIMITS[0]})\b", re.I)


def _polarity_signals(sentences: list[str]) -> dict[tuple[str, ...], set[bool]]:
    """Bind explicit negatives to unchanged clauses and to the words they modify."""
    signals: dict[tuple[str, ...], set[bool]] = {}
    for sentence in sentences:
        for clause in [sentence, *re.split(r"[,;:!?]|\b(?:and|but|et|mais|i|però|y|pero)\b", sentence, flags=re.I)]:
            words = re.findall(r"\w+", clause.casefold())
            plain = tuple(w for w in words if not _NEGATIVE.fullmatch(w))
            if plain:
                signals.setdefault(plain, set()).add(bool(_NEGATIVE.search(clause)))
            for i, word in enumerate(words):
                if len(word) >= 4 and not _NEGATIVE.fullmatch(word):
                    negative = i > 0 and bool(_NEGATIVE.fullmatch(words[i - 1]))
                    signals.setdefault((word,), set()).add(negative)
    return signals


def _preserves_polarity(parts: list[str], sentences: list[str]) -> bool:
    # Counting negatives per draft alone misses a moved "no" when the same
    # paragraph includes a positive rule and a negative qualification.
    if not any(_NEGATIVE.search(s) for s in parts + sentences):
        return True
    before, after = _polarity_signals(parts), _polarity_signals(sentences)
    return all(before[k] == after[k] for k in before.keys() & after.keys())


def _explanation(parts: list[str], other: set[str], sentences: list[str], minimum: int) -> set[int] | None:
    """Locate substantive support outside vocabulary common to both inputs."""
    distinctive = terms(" ".join(parts)) - other
    if len(distinctive) < 2:
        return None  # Close paraphrases can have very little distinctive vocabulary.
    # A single sentence can combine a positive assertion with a negative
    # qualification. Compare each draft's polarity only when it is uniform.
    polarity = {bool(_NEGATIVE.search(part)) for part in parts}
    matched = set()
    anchors: set[str] = set()
    for part in parts:
        original = terms(part) & distinctive
        if not original:
            continue
        overlap = set()
        for i, sentence in enumerate(sentences):
            common = terms(sentence) & original
            if not common:
                continue
            # A positive rule cannot borrow a negative from its example or
            # vice versa. A rewritten sentence may cover several originals.
            if bool(_NEGATIVE.search(sentence)) in polarity:
                overlap.update(common)
                matched.add(i)
        if len(original) >= 2 and not overlap:
            return set()
        anchors.update(overlap)
    return matched if len(anchors) >= min(minimum, len(distinctive)) else set()


def _retains_claims(inputs: list[dict[str, Any]], output: dict[str, Any], *, merging: bool) -> bool:
    """Keep distinct explanations identifiable even when every citation ID is listed."""
    parts = [[s for i, s in item["sentences"] if i in output["sentences"]] for item in inputs]
    titles = (item["title"] for item, group in zip(inputs, parts, strict=True) if group)
    if degree_changed(titles, output["title"]) or degree_changed(parts[0] + parts[1], output["body_md"]):
        return False
    original = [" ".join(group) for group in parts]
    if len(_NEGATIVE.findall(output["body_md"])) > sum(len(_NEGATIVE.findall(text)) for text in original):
        return False
    if _NEGATIVE.search(output["title"]) and not any(
            group and _NEGATIVE.search(item["title"]) for item, group in zip(inputs, parts, strict=True)):
        return False
    sentences = original_spans(output["body_md"])
    if not _preserves_polarity(parts[0] + parts[1], sentences):
        return False
    support = [_explanation(group, terms(original[1 - i]), sentences, 3 if merging else 2)
               for i, group in enumerate(parts)]
    if any(group == set() for group in support):
        return False
    # In a merge both ideas must remain identifiable. Moving an illustration
    # to the right principle may put them in the same sentence.
    first, second = support
    return not merging or first is None or second is None or len(first | second) > 1


def resolve_titles(pair: list[dict[str, Any]], edit: dict[str, Any], *, standalone: bool = True) -> dict[str, Any] | None:
    """A doubtful title without evidence abstains from the whole edit, never from a single sentence."""
    if "questions" not in edit:
        return edit  # Previously approved legacy format.
    outputs = []
    for i, output in enumerate(edit["outputs"]):
        originals = pair if len(edit["outputs"]) == 1 else [pair[i]]
        title = reviewed_title(output["title"], [n["title"] for n in originals],
                               output["body_md"], output["citations"], standalone=standalone)
        if title is None:
            return None
        outputs.append({**output, "title": title})
    return {**edit, "outputs": outputs}


def approved(pair: list[dict[str, Any]], edit: dict[str, Any], language: str, *, standalone: bool = True) -> bool:
    outputs = edit["outputs"]
    count = 1 if edit["action"] == "same_claim" else 2
    if "questions" in edit:
        questions = [re.sub(r"[^\w]+", " ", q.casefold()).strip() for q in edit["questions"]]
        if len(questions) != count or len(set(questions)) != count or not all(questions):
            return False
    inputs = view(pair)
    if len(outputs) != count or not edit["reason"].strip():
        return False
    for field in ("sentences", "citations"):
        if not _complete(outputs, field, sum(len(item[field]) for item in inputs)):
            return False
    if count == 2:
        if not any(set(out["sentences"]) - {i for i, _ in item["sentences"]}
                   for out, item in zip(outputs, inputs, strict=True)):
            return False
        if outputs[0]["body_md"] == outputs[1]["body_md"]:
            return False
    elif all(n["body_md"] in outputs[0]["body_md"] for n in pair) and pair[0]["body_md"] != pair[1]["body_md"]:
        return False
    before = " ".join(n["title"] + " " + n["body_md"] for n in pair)
    after = " ".join(n["title"] + " " + n["body_md"] for n in outputs)
    if set(_ANCHOR.findall(before)) != set(_ANCHOR.findall(after)):
        return False
    if not all(_preserved(n["title"], outputs[i % count]["title"] + " " + outputs[i % count]["body_md"])
               for i, n in enumerate(pair)):
        return False
    from backend.domains.llm_wiki.note_language import mismatched_fields
    return all(not mismatched_fields(out, language) and _retains_claims(inputs, out, merging=count == 1)
               and _grounded(out, inputs, i, language, standalone) for i, out in enumerate(outputs))


def rewrite(pair: list[dict[str, Any]], outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    citations = [c for n in pair for c in n["citations"]]
    result = []
    for index, output in enumerate(outputs):
        selected = []
        for number, citation in enumerate(citations, 1):
            if number in output["citations"] and citation not in selected:
                selected.append(citation)
        result.append({**pair[index], "title": output["title"].strip(), "body_md": output["body_md"].strip(),
                       "citations": selected})
    return result
