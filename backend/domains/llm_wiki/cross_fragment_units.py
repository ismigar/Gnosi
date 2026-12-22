"""Nominate related notes across a document. Only the final reviewer can edit them."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.editorial_rewrites import INDEPENDENT, INSTRUCTION, approved, edits_schema, resolve_titles, rewrite, view
from backend.domains.llm_wiki.editorial_similarity import phrase_restatements, related_claims
from backend.domains.llm_wiki.editorial_titles import GUIDANCE
from backend.domains.llm_wiki.review_transport import pack_pairs
from backend.domains.llm_wiki.semantic_context import terms
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj
from backend.domains.llm_wiki.source_structure import section_path


def _evidence(note: dict[str, Any]) -> list[list[object]]:
    # Reduction normalizes whitespace and enriches citation locators. Bind each
    # choice to its original position, passage, words and any slice offsets.
    evidence = []
    for c in records(note["citations"]):
        locator = record(c.get("source_locator") or c.get("locator"))
        evidence.append([c["segment_id"], " ".join(str(c["quote"]).split()),
                         locator.get("char_start"), locator.get("char_end")])
    return evidence


def signature(note: dict[str, Any]) -> str:
    return fingerprint([note.get("origin_id"), note["source_segment_id"], note["title"], note["body_md"], _evidence(note)])


def _quotes(note: dict[str, Any]) -> set[tuple[str, str]]:
    return {(str(c["segment_id"]), " ".join(str(c["quote"]).split())) for c in records(note["citations"])}


def _eligible(note: dict[str, Any]) -> bool:
    return bool(note.get("citations") and "_review_omission" not in note
                and note.get("review_status") != "pending"
                and not note.get("source_limitations")
                and not re.search(r"(?im)^(?:The source reports|La font afirma|La fuente afirma|La source rapporte)\s*:",
                                  note["body_md"]))


_EXAMPLE = re.compile(r"\b(?:ejemplo|exemple|example|ilustra|illustrates?|il·lustra|exemplifica|caso|cas|case)\b", re.I)


def _candidates(reviewed: list[tuple[dict[str, object], dict[str, object]]]) -> list[tuple[object, dict[str, Any]]]:
    # Supporting examples have a literal-coverage proof. Their wording cannot be freely replaced.
    protected = {row["segment_id"] for _, plan in reviewed for row in records(plan.get("coverage"))
                 if row.get("source_limitations") or row.get("reason") == "Supporting example"}
    items: list[tuple[object, dict[str, Any]]] = []
    for chunk, plan in reviewed:
        origin = chunk.get("origin_id")
        if not origin:
            continue
        paths = {s["id"]: section_path(s.get("locator")) for s in records(chunk.get("segments"))}
        for note in records(plan["notes"]):
            if not _eligible(note) or note.get("origin_id", origin) != origin:
                continue
            if any(c["segment_id"] in protected for c in records(note["citations"])):
                continue
            path = paths.get(note["source_segment_id"])
            section = {"_section": [level["title"] for level in path],
                       "_section_key": [level["key"] for level in path]} if path else {}
            items.append((origin, {**note, "origin_id": origin, **section}))
    return items


def _ranked(items: list[tuple[object, dict[str, Any]]], single: set[str]) -> list[tuple[float, int, int]]:
    from backend.domains.llm_wiki.reading_evidence import search_text

    # Expand retrieval only. Preserve literal evidence for the independent review.
    titles = [terms(n["title"]) for _, n in items]
    quotes = [_quotes(n) for _, n in items]
    words = [titles[i] | terms(n["body_md"]) | terms(search_text(" ".join(q for _, q in quotes[i])))
             for i, (_, n) in enumerate(items)]
    counts = Counter(w for row in words for w in row)
    examples = [bool(_EXAMPLE.search(n["title"] + " " + n["body_md"])) for _, n in items]
    # A specific case mentioned in both bodies is more informative than
    # a shared chapter topic. Discount names repeated throughout the book.
    names = [{word.casefold() for word in re.findall(r"(?<=\s)[^\W\d_]+", n["body_md"])
              if len(word) > 3 and word[0].isupper() and counts[word.casefold()] <= 6}
             for _, n in items]
    inverted: dict[object, list[int]] = defaultdict(list)
    ranked: list[tuple[float, int, int]] = []
    for i, (origin, note) in enumerate(items):
        rare = {w for w in words[i] if counts[w] <= max(6, min(64, len(items) // 12))}
        keys: set[object] = {*rare, *quotes[i]}
        prior = Counter(j for key in keys for j in inverted[key][-64:])
        if note.get("_section") and i > 0 and note["_section"] == items[i - 1][1].get("_section"):
            prior.setdefault(i - 1, 0)
        for key in keys:
            inverted[key].append(i)
        for j, overlap in prior.items():
            doc, other = items[j]
            if doc != origin or any(record(note.get("dimensions")).get(k) !=
                                    record(other.get("dimensions")).get(k) for k in single):
                continue
            cited = bool(quotes[i] & quotes[j])
            title = len(titles[i] & titles[j]) / max(1, min(len(titles[i]), len(titles[j])))
            shared = len(words[i] & words[j]) / max(1, min(len(words[i]), len(words[j])))
            illustration = examples[i] != examples[j]
            if cited or (illustration and (title or overlap >= 2 or i - j == 1)) or (overlap >= 2 and (shared >= .28 or title >= .4)):
                example = illustration and bool(names[i] & names[j])
                ranked.append((shared + title + .75 * cited + .5 * illustration + .5 * example, j, i))
    return ranked


def _repeated_evidence(
    items: list[tuple[object, dict[str, Any]]], single: set[str],
) -> list[tuple[float, int, int]]:
    """Nominate same-title explanations using the same source spans, including page continuations."""
    by_title: dict[tuple[object, str], list[int]] = defaultdict(list)
    def anchors(note: dict[str, Any]) -> set[tuple[object, ...]]:
        result: set[tuple[object, ...]] = set()
        for citation in records(note["citations"]):
            locator = record(citation.get("source_locator") or citation.get("locator"))
            result.add((citation["segment_id"], locator.get("page"), locator.get("paragraph"),
                        locator.get("char_start"), locator.get("char_end")))
        return result

    spans = [anchors(note) for _, note in items]
    quotes = [_quotes(note) for _, note in items]
    ranked = []
    for i, (origin, note) in enumerate(items):
        key = origin, " ".join(str(note["title"]).casefold().split())
        for j in by_title[key][-24:]:
            other = items[j][1]
            if (not spans[i] or spans[i] != spans[j]
                    or any(record(note.get("dimensions")).get(k) !=
                           record(other.get("dimensions")).get(k) for k in single)):
                continue
            # One reviewer may cite an entire sentence while another splits
            # it into exact shorter spans. Compare only inside the same source.
            overlap = {key for key, text in quotes[i] for other_key, phrase in quotes[j]
                       if key == other_key and min(len(text.split()), len(phrase.split())) >= 5
                       and (text == phrase or " " + text + " " in " " + phrase + " "
                            or " " + phrase + " " in " " + text + " ")}
            if overlap:
                ranked.append((2. + len(overlap) / len(spans[i]), j, i))
        by_title[key].append(i)
    return sorted(ranked, reverse=True)


def proposals(reviewed: list[tuple[dict[str, object], dict[str, object]]],
              dimensions: list[dict[str, object]], distant_sections: bool = True, *,
              claims: list[tuple[str, str]] | None = None,
              repeated_titles: bool = False, phrase_pairs: bool = False,
              repeated_evidence: bool = False, document_editorial: bool = False,
              sample_policy: bool = False) -> list[list[dict[str, Any]]]:
    """The review windows can split even one chunk. Search within each origin, in both directions."""
    items = _candidates(reviewed)
    single = {str(d["field_id"]) for d in dimensions if not d.get("multiple") or d.get("value_schema")}
    selected = []
    used: set[int] = set()
    ranked = sorted(_ranked(items, single), reverse=True)
    # Reserve one opportunity for a distant restatement. Sharing literal
    # quotations strongly favours local pairs in the usual ranking.
    distant = (related_claims(items, single, [_quotes(n) for _, n in items], repeated_titles=repeated_titles)
               if distant_sections else [])
    from backend.domains.llm_wiki.review_claims import shared_questions
    priority = shared_questions(items, single, claims) if claims is not None else []
    preferred = {(i, j) for _, i, j in priority}
    # Reserve a distant comparison without consuming a reviewed rule or its illustration.
    local = {idx for pair_ids in preferred for idx in pair_ids}
    reserved = next(([row] for row in distant if row[1] not in local and row[2] not in local), [])
    phrased = phrase_restatements(items, single, [_quotes(n) for _, n in items]) if phrase_pairs else []
    priority_phrases = [row for row in phrased if row[1] not in local and row[2] not in local][:3]
    for _, item in items:
        item.pop("_section_key", None)  # Ranking only. Keep the original display and checkpoint shape.
    phrase_ids = {(i, j) for _, i, j in priority_phrases}
    repeated = _repeated_evidence(items, single) if repeated_evidence else []
    # Give a genuine distant restatement and independent local findings a chance
    # without letting generic similarity consume the exact-evidence pair.
    repeated_ids = {(i, j) for _, i, j in repeated[:4]}
    document: list[tuple[float, int, int]] = []
    from backend.domains.llm_wiki.document_editorial import distinct_writing_actions, nominations, sample_support_pair
    if document_editorial:
        document = nominations(items, single, sample_policy=sample_policy)
    document_ids = {(i, j) for _, i, j in document}
    examples = [row for row in document
                if sample_policy and sample_support_pair(items[row[1]][1], items[row[2]][1])]
    for _, first, second in [*priority_phrases, *reserved, *repeated[:4], *examples,
                             *document, *priority, *ranked, *distant]:
        if first in used or second in used:
            continue
        pair = [items[first][1], items[second][1]]
        if sample_policy and distinct_writing_actions(*pair):
            continue
        if sum(len(encoded(n).encode()) for n in pair) > 14000:
            continue
        if (first, second) in preferred:
            # Only a ranking signal on a copy. Neither the wire nor the note carries it.
            pair[0] = {**pair[0], "_question_pair": True}
        if (first, second) in phrase_ids:
            pair[0] = {**pair[0], "_restated_function_pair": True}
        if (first, second) in repeated_ids:
            pair[0] = {**pair[0], "_same_source_spans": True}
        if (first, second) in document_ids or sample_policy:
            pair[0] = {**pair[0], "_document_editorial": True}
            if (first, second) not in document_ids:
                # A legacy priority candidate must also justify a merge, but
                # does not add a separately billed editorial cohort.
                pair[0]["_editorial_in_synthesis_only"] = True
            if sample_policy and sample_support_pair(*pair):
                from backend.domains.llm_wiki.document_editorial import sample_evidence
                # Preserve the method's stable ID/primary citation, never the sample's.
                if sample_evidence(pair[0]):
                    pair = [{**pair[1], "_document_editorial": True}, items[first][1]]
                pair[0]["_source_example_pair"] = True
        selected.append(pair)
        used.update((first, second))
        if not document_editorial and len(selected) == 24:
            break
    return selected


def across_reviews(pairs: list[list[dict[str, Any]]], windows: dict[str, str],
                   reviewed: list[tuple[dict[str, object], dict[str, object]]]) -> list[list[dict[str, Any]]]:
    """Promote eligible pairs converging on the same evidence, never authorize a merge."""
    from backend.domains.llm_wiki.editorial_similarity import prose_vectors
    if not windows or len(pairs) < 2:
        return pairs
    items = _candidates(reviewed)
    vectors, _ = prose_vectors(items)
    by_note = {signature(note): vector for (_, note), vector in zip(items, vectors, strict=True)}

    def priority(pair: list[dict[str, Any]]) -> float:
        first, second = map(signature, pair)
        if not windows.get(first) or not windows.get(second) or windows[first] == windows[second]:
            return -1
        # A repeated phrase at another offset is not the same piece of evidence.
        if len(_quotes(pair[0])) < 2 or sorted(map(encoded, _evidence(pair[0]))) != sorted(map(encoded, _evidence(pair[1]))):
            return -1
        return sum(w * by_note[second].get(k, 0) for k, w in by_note[first].items())

    # Keep the reserved opportunity to compare distant claims with disjoint evidence.
    start = int(not (_quotes(pairs[0][0]) & _quotes(pairs[0][1])))
    return pairs[:start] + sorted(pairs[start:], key=priority, reverse=True)


def offer(payload: dict[str, Any], pairs: list[list[dict[str, Any]]], *,
          questions: bool = False) -> dict[str, Any]:
    choices = {"type": "array", "maxItems": len(pairs),
               "items": {"type": "integer", "minimum": 1, "maximum": len(pairs)}}
    schema = obj({"summary": TEXT, "combine": choices, "covered": choices, "edits": edits_schema(len(pairs), questions=questions)})
    schema["required"] = ["summary"]  # A legacy answer abstains from every rewrite.
    blocks = [view(pair) for pair in pairs]
    guidance = ""
    if questions and any("_idea_field" in pair[0] for pair in pairs):
        from backend.domains.llm_wiki.editorial_classification import GUIDANCE as type_rule, PROOF
        schema["properties"]["edits"]["items"]["properties"]["reason"] = {"anyOf": [TEXT, PROOF]}
        guidance = type_rule
    shared = False
    for pair, block in zip(pairs, blocks, strict=True):
        seen: dict[str, int] = {}
        for note, item in zip(pair, block, strict=True):
            if "_idea_type" in note:
                item["idea_type"] = note["_idea_type"]
            for source, citation in zip(note["citations"], item["citations"], strict=True):
                key = encoded(source)
                if key in seen and len(citation["quote"]) > 32:
                    citation["same_quote_as"] = seen[key]
                    del citation["quote"]
                    shared = True
                else:
                    seen[key] = citation["number"]
    hint = " same_quote_as repeats that citation's text within this pair. Keep both numbers." if shared else ""
    if questions:
        blocks, rule = pack_pairs(blocks)
        hint += rule + (
            " List the distinct questions answered before editing. One for same_claim, two in output order"
            " for redistribute_examples. Keep the supported principle over a case title.") + GUIDANCE
    if any(pair[0].get("_restated_function_pair") for pair in pairs):
        hint += (
            " Compare the functions explained in the prose even if the titles use different words."
            " A second passage applying the same function to another format or giving a concrete case"
            " can belong in one note; keep that scope and detail, all literal quotes from the drafts,"
            " and every citation ID. Keep independent selection criteria separate."
        )
    examples = [i for i, pair in enumerate(pairs, 1) if pair[0].get("_source_example_pair")]
    if examples:
        from backend.domains.llm_wiki.document_editorial import SAMPLE_GUIDANCE
        hint += SAMPLE_GUIDANCE + " source_example pair numbers: " + ", ".join(map(str, examples)) + "."
    editorial = [i for i, pair in enumerate(pairs, 1) if pair[0].get("_document_editorial")]
    if editorial:
        from backend.domains.llm_wiki.document_editorial import TRIAGE_GUIDANCE
        schema["properties"]["editorial_choices"] = {
            "type": "array", "maxItems": len(editorial),
            "items": obj({"pair": {"type": "integer", "enum": editorial},
                          "disposition": {"type": "string", "enum": ["independent", "support", "redundant"]}}),
        }
        hint += TRIAGE_GUIDANCE + " document_triage pair numbers: " + ", ".join(map(str, editorial)) + "."
    if any(pair[0].get("_same_source_spans") for pair in pairs):
        hint += (
            " Some same-title candidates use the same anchored source spans, including a sentence"
            " that can cross a physical page break. Do not count the continuation as a second claim."
            " Same title or evidence alone is not proof: confirm the same answer and preserve each"
            " part's exact citation. Keep distinct conclusions and conditions separate."
        )
    return {**payload, "output_schema": schema, "possible_equivalents": blocks,
            "instruction": payload["instruction"] + (INDEPENDENT if questions else INSTRUCTION) + hint + guidance +
                " Leave covered empty. Use combine only for identical titles and bodies, otherwise leave it empty."}


def review_decisions(pairs: list[list[dict[str, Any]]], answer: dict[str, Any], language: str, *,
                     standalone: bool = True, flag_declined: bool = False) -> list[list[Any]]:
    from backend.domains.llm_wiki.document_editorial import choices
    answer = choices(pairs, answer)
    # Legacy choices cannot authorize new concatenation or deletion of distinct prose.
    duplicates = [i for i in answer.get("combine", []) if "_idea_field" not in pairs[i - 1][0] and all(
        pairs[i - 1][0][k] == pairs[i - 1][1][k] for k in ("title", "body_md"))]
    return decisions(pairs, {"combine": duplicates, "edits": answer.get("edits", [])},
                     language=language, standalone=standalone, flag_declined=flag_declined)


def decisions(pairs: list[list[dict[str, Any]]], answer: dict[str, Any], *,
              language: str = "", standalone: bool = True, flag_declined: bool = False) -> list[list[Any]]:
    """Bind current edits and decode previously approved, numbered legacy choices."""
    result: list[list[Any]] = [[signature(n) for n in pairs[i - 1]] + [kind]
                              for kind in ("combine", "covered") for i in dict.fromkeys(answer.get(kind, []))]
    for edit in records(answer.get("edits")):
        pair = pairs[int(str(edit["pair"])) - 1]
        from backend.domains.llm_wiki.editorial_classification import resolve
        checked = resolve(pair, edit)
        if checked is not None and pair[0].get("_source_example_pair"):
            from backend.domains.llm_wiki.document_editorial import preserves_example_framing
            if not preserves_example_framing(checked["outputs"][0]["body_md"]):
                checked = None
        resolved = resolve_titles(pair, checked, standalone=standalone) if checked is not None else None
        if resolved is not None and approved(pair, resolved, language, standalone=standalone):
            result.append([signature(pair[0]), signature(pair[1]), "rewrite", resolved])
        elif standalone and flag_declined:
            result.append([signature(pair[0]), signature(pair[1]), "pending"])
    return result


def _same_evidence(left: dict[str, Any], right: dict[str, Any]) -> bool:
    def segments(note: dict[str, Any]) -> set[str]:
        return {key for key, _ in _quotes(note)}

    def anchors(note: dict[str, Any]) -> set[str]:
        return set(re.findall(r"\d+(?:[.,]\d+)*|\[\[.*?\]\]|https?://\S+", note["title"] + " " + note["body_md"]))

    return (right["dimensions"] == left["dimensions"] and segments(right) <= segments(left)
            and anchors(right) <= anchors(left) and bool(_quotes(left) & _quotes(right)))


def _merged_fields(pair: list[dict[str, Any]], multi: set[str]) -> dict[str, Any] | None:
    left, right = pair
    fields = dict(left["dimensions"])
    for k in dict.fromkeys([*fields, *right["dimensions"]]):
        v = right["dimensions"].get(k)
        if fields.get(k) == v:
            continue
        if k not in multi:
            return None
        values = list(fields.get(k) or [])
        for item in v or []:
            if item not in values:
                values.append(item)
        fields[k] = values
    return fields


def _apply(pair: list[dict[str, Any]], decision: list[Any], multi: set[str]) -> list[dict[str, Any]]:
    left, right = pair
    kind = decision[2]
    fields = _merged_fields(pair, multi)
    if fields is None:
        return []
    if kind == "rewrite":
        changed = rewrite(pair, decision[3]["outputs"])
        if len(changed) == 2:
            return changed
        merged = changed[0]
    else:
        if kind != "combine" and (kind != "covered" or not _same_evidence(left, right)):
            return []
        body = str(left["body_md"])
        if kind == "combine" and right["body_md"] != body:
            body += "\n\n### " + str(right["title"]) + "\n\n" + str(right["body_md"])
        merged = {**left, "body_md": body,
                  "citations": left["citations"] + [c for c in right["citations"] if c not in left["citations"]]}
    merged["dimensions"] = fields
    if right.get("classification_reason") and left.get("classification_reason") != right["classification_reason"]:
        merged["classification_reason"] = "\n".join(filter(None, (left.get("classification_reason"), right["classification_reason"])))
    return [merged]


def _safe(pair: list[dict[str, Any]], changed: list[dict[str, Any]], notes: list[dict[str, Any]],
          *, retained_title_links: bool = False) -> bool:
    if not changed or not pair[0].get("origin_id") or pair[0]["origin_id"] != pair[1].get("origin_id"):
        return False
    if not all(_eligible(n) for n in pair):
        return False
    titles = [n["title"].casefold() for n in changed]
    others = {n["title"].casefold() for n in notes if n is not pair[0] and n is not pair[1]}
    if len(set(titles)) != len(titles) or set(titles) & others:
        return False
    for i, n in enumerate(pair):
        old = n["title"].casefold()
        if i >= len(titles) or titles[i] != old:
            # A title-only link still resolves to the surviving note. An explicit
            # target ID may refer to a different page and must not be discarded.
            def link_body(item: dict[str, Any]) -> str:
                body: str = item["body_md"].casefold()
                return body.replace("[[" + old + "]]", "") if retained_title_links and old in titles else body
            if any("[[" + old in link_body(item) for item in notes):
                return False
    return True


def _checked_edit(pair: list[dict[str, Any]], decision: list[Any], dimensions: list[dict[str, object]],
                  multi: set[str], notes: list[dict[str, Any]], *,
                  retained_title_links: bool = False) -> list[dict[str, Any]]:
    if decision[2] == "pending":
        return []
    inputs = pair
    if decision[2] == "rewrite" and "_classification" in decision[3]:
        from backend.domains.llm_wiki.editorial_classification import reconcile
        inputs = reconcile(pair, decision[3], dimensions)
        if not inputs:
            return []
    changed = _apply(inputs, decision, multi)
    return changed if _safe(pair, changed, notes, retained_title_links=retained_title_links) else []


def editorial_selection(notes: list[dict[str, Any]], joins: list[list[Any]],
                        dimensions: list[dict[str, object]], *,
                        unfinished: set[str] | None = None) -> list[dict[str, Any]]:
    """Project approved whole-source findings without deleting or rewriting any note."""
    ids = [signature(note) for note in notes]
    counts = Counter(ids)
    index = dict(zip(ids, notes, strict=True))
    dispositions: dict[str, tuple[str, str]] = {}
    used: set[str] = set()
    multi = {str(d["field_id"]) for d in dimensions if d.get("multiple") and not d.get("value_schema")}
    for decision in joins:
        first, second = decision[:2]
        if first == second or counts[first] != 1 or counts[second] != 1 or used.intersection((first, second)):
            continue
        pair = [index[first], index[second]]
        main_key = str(pair[0].get("managed_key") or "")
        support_key = str(pair[1].get("managed_key") or "")
        if not main_key or not support_key or main_key == support_key or not all(_eligible(n) for n in pair):
            continue
        changed = _checked_edit(pair, decision, dimensions, multi, notes, retained_title_links=True)
        if len(changed) == 1:
            dispositions[second] = ("support", main_key)
        elif not changed and decision[2] in {"pending", "rewrite"}:
            dispositions[first] = dispositions[second] = ("review", "")
        else:
            continue
        used.update((first, second))
    return [
        {**n, "editorial_selection": state, "editorial_primary_key": main}
        for key, n in zip(ids, notes, strict=True)
        for state, main in [("review", "") if not _eligible(n) else dispositions.get(
            key, ("review", "") if key in (unfinished or set()) else ("principal", ""))]
    ]


def consolidate(notes: list[dict[str, Any]], joins: list[list[Any]],
                dimensions: list[dict[str, object]], *, flag_declined: bool = False,
                recovery: tuple[list[dict[str, Any]], str] | None = None,
                retained_title_links: bool = False) -> list[dict[str, Any]]:
    """Fold only verified pairs after reduction so every citation keeps its own original locator."""
    if not joins:
        return notes
    ids = [signature(n) for n in notes]
    counts = Counter(ids)
    index = dict(zip(ids, notes))
    merged_pairs = {}
    removed: set[str] = set()
    used: set[str] = set()
    multi = {str(d["field_id"]) for d in dimensions if d.get("multiple") and not d.get("value_schema")}
    for decision in joins:
        first, second = decision[:2]
        if first == second or counts[first] != 1 or counts[second] != 1 or used.intersection((first, second)):
            continue
        pair = [index[first], index[second]]
        changed = _checked_edit(pair, decision, dimensions, multi, list(index.values()),
                                retained_title_links=retained_title_links)
        if not changed:
            if decision[2] == "pending" or (flag_declined and decision[2] == "rewrite"):
                from backend.domains.llm_wiki.editorial_pending import flag
                for key in (first, second):
                    if _eligible(index[key]):
                        index[key] = flag(index[key], "pair")
                used.update((first, second))
            continue
        if recovery and decision[2] == "rewrite" and len(changed) == 1:
            from .editorial_rollback import rollback_required
            if rollback_required(pair, changed[0], notes, *recovery):
                used.update((first, second))
                continue
        index[first] = changed[0]
        if len(changed) == 1:
            removed.add(second)
            if recovery and decision[2] == "rewrite":
                merged_pairs[first] = pair
        else:
            index[second] = changed[1]
        used.update((first, second))
    retained = [(k, index[k] if counts[k] == 1 else n)
                for k, n in zip(ids, notes, strict=True) if k not in removed]
    result = [{**note, "position": i} for i, (_, note) in enumerate(retained, 1)]
    if recovery and merged_pairs:
        from .editorial_recovery import recover
        pairs = {i: merged_pairs[k] for i, (k, _) in enumerate(retained) if k in merged_pairs}
        return recover(pairs, result, *recovery)
    return result
