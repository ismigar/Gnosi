"""Re-use a bound reading idea across extraction batches without sacrificing new evidence."""
from __future__ import annotations

from collections import Counter
import math
import re
from typing import Any
from collections.abc import Callable

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.editorial_similarity import _claim_words
from backend.domains.llm_wiki.reading_contracts import validate_notes
from backend.domains.llm_wiki.technical_terms import symbols
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

GUIDANCE = (
    " Decide before drafting each passage: new independently useful claim, support for an existing claim,"
    " or no note (give a grounded reason). Ask what a reader would learn or do differently. One rule, its"
    " rationale, illustrations and qualifications can belong together. A repeated explanation under a different"
    " heading is not a new idea. Keep distinct criteria, speakers, results, mechanisms and cases that change the"
    " decision. Preserve all supported conditions; density and page counts never control how many notes to make."
)
REUSE = (
    " known_ideas are candidate drafts from earlier passages of the SAME original, not authorities."
    " For a passage that does nothing except support an already expressed claim, use reason exactly"
    " 'Covered by idea_ID' (copy the supplied identifier). Return one provisional note with the exact existing"
    " title and body, the same classification and its own exact primary quotation. Gnosi attaches the literal"
    " evidence to the earlier draft rather than publishing a second note. If the passage changes the scope,"
    " adds a distinct answer or introduces a qualification not stated in that draft, do not use this shortcut."
    " Write an ordinary source-grounded draft, or use Covered by passage_N for a same-batch synthesis"
    " that actually explains and cites the passage. Never omit an uncertain claim or change its attribution."
)
_CONTRIBUTOR = re.compile(r"(?<![.!?] )(?<=\s)[A-ZÀ-Þ][a-zà-ÿ]+\s+[A-ZÀ-Þ][a-zà-ÿ]+|\b[A-Z]{2,6}\b")
_HANDLE = re.compile(r"Covered by (idea_[a-f0-9]{20})\Z")
# These are conservative tripwires for genuinely different scope; the independent
# reviewer still determines meaning. Ordinary drafts remain eligible on doubt.
_CONDITION = re.compile(
    r"\b(?:salvo|excepto|except|unless|sauf|tret|llevat|solamente|només|únicamente|only|seulement|"
    r"si|if|quan|cuando|when|lorsque|sin embargo|en cambio|however|però|pero|mais|"
    r"no|not|never|nunca|mai|jamais|without|sin|sense|sans)\b", re.I)


def _identity(owner: str, note: dict[str, Any]) -> str:
    fields = [note.get(k) for k in ("source_segment_id", "title", "body_md", "dimensions")]
    return "idea_" + canonical_hash([owner, *fields])[:20]


def _catalog(chunks: list[dict[str, object]], plans: dict[str, Any], origins: set[object]
             ) -> dict[str, list[tuple[str, dict[str, object], dict[str, Any]]]]:
    from backend.domains.llm_wiki.interpretation_context import usable
    result: dict[str, list[tuple[str, dict[str, object], dict[str, Any]]]] = {}
    for chunk in chunks:
        owner = str(chunk["id"])
        if not chunk.get("origin_id") or chunk["origin_id"] not in origins or owner not in plans:
            continue
        originals = {s["id"]: s for s in records(chunk.get("segments"))}
        for note in records(plans[owner]["notes"]):
            if note.get("source_segment_id") not in originals or not usable(note):
                continue
            result.setdefault(_identity(owner, note), []).append((owner, originals[note["source_segment_id"]], note))
    return result


def offer(chunks: list[dict[str, object]], selected: list[dict[str, object]], plans: dict[str, Any],
          count: Callable[[str], int], limit: int, dimensions: list[dict[str, object]],
          *, original_quotes: bool = False,
          ) -> tuple[list[dict[str, Any]], list[dict[str, object]]]:
    from backend.domains.llm_wiki.semantic_contracts import semantic_note

    origins = {c.get("origin_id") for c in selected if c.get("origin_id")}
    if not plans or not origins or limit <= 0:
        return [], []
    positions = {str(c["id"]): i for i, c in enumerate(chunks)}
    selected_at = {origin: min(positions[str(c["id"])] for c in selected if c.get("origin_id") == origin)
                   for origin in origins}
    origins_by_owner = {str(c["id"]): c.get("origin_id") for c in chunks}
    queries = [(c["origin_id"], set(_claim_words(str(s["text"])))) for c in selected if c.get("origin_id")
               for s in records(c.get("segments"))]
    candidates = []
    for key, entries in _catalog(chunks, plans, origins).items():
        if len(entries) != 1:
            continue
        owner, primary, note = entries[0]
        origin = origins_by_owner[owner]
        if positions[owner] >= selected_at[origin] or len(str(note["body_md"])) > 1200:
            continue
        title = set(_claim_words(note["title"]))
        body = set(_claim_words(note["body_md"]))
        originals = [primary, *records(plans[owner].get("evidence_segments"))]
        verified = [
            (c, source) for c in records(note["citations"]) for source in originals
            if c["segment_id"] == source["id"] and str(c["quote"]) in str(source["text"])
            and c.get("source_locator", source.get("locator")) == source.get("locator")
        ]
        quoted = ({word for citation, src in verified
                   if src["id"] == primary["id"] and src.get("locator") == primary.get("locator")
                   for word in _claim_words(str(citation["quote"]))} if original_quotes else set())
        support = {segment_source_key(source): source for _, source in verified}
        candidates.append((key, primary, note, origin, title, body, quoted, support))
    frequency = Counter((origin, word) for _, _, _, origin, title, body, quoted, _ in candidates
                        for word in title | body | quoted)
    ranked = []
    for key, primary, note, origin, title, body, quoted, support in candidates:
        score = 0.
        for doc, words in queries:
            overlap = (title | body) & words
            lexical = overlap if len(overlap) >= 3 and title & words else set()
            literal = quoted & words
            # A matching quotation can recover a concept even when earlier
            # prose is in another language. This only nominates a candidate.
            literal_match = literal if len(literal) >= 3 else set()
            if doc == origin:
                score = max(score, math.fsum((1.6 if w in literal_match else 1.5 if w in title else 1.)
                                       / frequency[origin, w] ** .5 for w in sorted(lexical | literal_match)))
        if score:
            ranked.append((score, key, primary, note, support))
    offered: list[dict[str, Any]] = []
    evidence: dict[str, dict[str, object]] = {}
    for _, key, primary, note, extra in sorted(ranked, key=lambda row: (-row[0], row[1])):
        candidate = {"id": key, "title": note["title"], "body_md": note["body_md"],
                     "location": primary.get("locator"),
                     "properties": semantic_note(note, dimensions)["properties"]}
        total = count(encoded([*offered, candidate, *{**evidence, **extra}.values()]))
        if total <= limit and extra:
            offered.append(candidate)
            evidence.update(extra)
            if len(offered) >= 6:
                break
    return offered, list(evidence.values())


def attach(plans: dict[str, Any], fresh: dict[str, Any], chunks: list[dict[str, object]],
           offered: list[str], flagged: set[str]) -> None:
    """Consolidate only a verbatim, explicitly selected restatement from the same original."""
    scope = {str(c["id"]): c for c in chunks}
    order = {owner: i for i, owner in enumerate(scope)}
    candidates = _catalog(chunks, plans, {c.get("origin_id") for c in chunks})
    offered_keys = set(offered)
    for owner, plan in fresh.items():
        current = scope[owner]
        sources = {s["id"]: s for s in records(current.get("segments"))}
        coverage = records(plan["coverage"])
        for row in coverage:
            match = _HANDLE.fullmatch(str(row.get("reason", "")).strip())
            if not match:
                continue
            key = match[1]
            new_original = sources.get(row["segment_id"])
            rows = candidates.get(key, [])
            if (key not in offered_keys or len(rows) != 1 or new_original is None
                    or row["segment_id"] in flagged or row.get("source_limitations")):
                continue
            first_owner, first_original, old = rows[0]
            if (order[first_owner] >= order[owner]
                    or current.get("origin_id") != scope[first_owner].get("origin_id")):
                continue
            draft = [n for n in records(plan["notes"]) if n["source_segment_id"] == row["segment_id"]]
            if (len(draft) != 1 or any(draft[0].get(k) != old.get(k) for k in ("title", "body_md", "dimensions"))
                    or draft[0].get("source_limitations") or draft[0].get("_review_omission")):
                continue
            existing_text = str(first_original["text"]) + " " + str(old["body_md"])
            fresh_text = str(new_original["text"])
            def tokens(text: str) -> set[str]:
                return {m.group().casefold() for m in _CONDITION.finditer(text)}
            if (symbols(fresh_text) - symbols(str(first_original["text"]))
                    or tokens(fresh_text) - tokens(existing_text)
                    or set(_CONTRIBUTOR.findall(fresh_text)) - set(_CONTRIBUTOR.findall(existing_text))
                    or set(re.findall(r"\b\d+(?:[.,]\d+)*", fresh_text))
                    - set(re.findall(r"\b\d+(?:[.,]\d+)*", existing_text))):
                continue
            grounds = [*records(old["citations"])]
            new_citations = records(draft[0]["citations"])
            if (not any(c["segment_id"] == new_original["id"] for c in new_citations)
                    or any(c not in grounds and c["segment_id"] != new_original["id"] for c in new_citations)):
                continue
            updated = {**old, "citations": grounds + [c for c in new_citations if c not in grounds]}
            previous = plans[first_owner]
            originals = [*records(scope[first_owner].get("segments")), *records(previous.get("evidence_segments")), new_original]
            merged_evidence = list({segment_source_key(s): s for s in originals}.values())
            notes = records(previous["notes"])
            slots = [i for i, n in enumerate(notes) if _identity(first_owner, n) == key]
            if len(slots) != 1:
                continue
            old = notes[slots[0]]
            grounds = records(old["citations"])
            updated["citations"] = grounds + [c for c in new_citations if c not in grounds]
            notes[slots[0]] = updated
            try:
                validate_notes({**previous, "notes": notes}, records(scope[first_owner]["segments"]), merged_evidence)
            except ValueError:
                continue
            previous["notes"] = notes
            previous["evidence_segments"] = merged_evidence
            plan["notes"] = [n for n in records(plan["notes"]) if n["source_segment_id"] != row["segment_id"]]
            row["unit_anchor"] = [first_owner, first_original["id"], first_original.get("locator")]
            row["claim_memory"] = True
            row["retained_claim"] = old["body_md"]
            row["reason"] = "Covered by an earlier note: " + str(old["title"])
        plan["coverage"] = coverage
