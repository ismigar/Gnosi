"""Reversible, request-local shortcuts for the semantic reviewer."""
from __future__ import annotations

from typing import Any

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.editorial_titles import GUIDANCE, JUSTIFIED, reviewed_title
from backend.domains.llm_wiki.section_response import _NOTE, _rename, _translate


_CATALOG = (
    " source_quotes rows are [source,page,paragraph,section_path_ref,quotes,extra_location?,extra_source?]."
    " Null means absent. A shared path supplies its final title when section is omitted."
    " Quote arrays are [quote_id,text]. Excerpt objects and retained_quotes keep their fields."
    " Cite only quote IDs, never source, paragraph or page numbers."
)


def pack_review_sources(payload: dict[str, Any]) -> None:
    """Pack only after binding the catalog. Keep document labels and all PDF alternatives."""
    rows = []
    for original in payload["source_quotes"]:
        if not isinstance(original.get("location"), dict):
            return
        entry = dict(original)
        loc = dict(entry.pop("location"))
        if any(k in loc and loc[k] is None for k in ("page", "paragraph", "section_path_ref")):
            return
        ref = loc.pop("section_path_ref", None)
        if ref is not None:
            path = payload.get("section_paths", {}).get(ref)
            if not path or not isinstance(path[-1], dict) or "section" not in loc:
                return
            if loc["section"] and loc["section"] == path[-1].get("title"):
                del loc["section"]
        quotes = [[q["quote_id"], q["text"]] if set(q) == {"quote_id", "text"} else q
                  for q in entry.pop("quotes")]
        row = [entry.pop("source"), loc.pop("page", None), loc.pop("paragraph", None), ref, quotes]
        if loc or entry:
            row.append(loc)
        if entry:
            row.append(entry)
        rows.append(row)
    if len(encoded(rows)) + len(_CATALOG) < len(encoded(payload["source_quotes"])):
        payload["source_quotes"] = rows
        payload["instruction"] += _CATALOG


def review_fields(payload: dict[str, Any], schema: dict[str, Any]) -> tuple[str, ...]:
    """Bind the title retention option to each draft, never to a sibling or prior amendment."""
    if payload.get("phase") != "verify" or not payload.get("autonomous_units"):
        return ()
    pack_review_sources(payload)
    drafts = tuple(entry["note"].get("title") for entry in payload["notes"])
    if not drafts or not all(isinstance(t, str) and t.strip() for t in drafts):
        return ()
    compact = len(drafts) >= 3
    schema["$defs"]["title_change"] = JUSTIFIED
    for name, spec in schema["$defs"].items():
        if name.startswith("reading_primary_note_"):
            fields = spec["properties"]
            fields["title"] = {"anyOf": [fields["title"], {"type": "null"}, {"$ref": "#/$defs/title_change"}]}
            if compact:
                _rename(spec, _NOTE)
    # Stable rules precede optional visual, repair and classification hints.
    payload["instruction"] = (
        "title=null keeps that draft's title. Prefer it if accurate, informative and in the requested language."
        " Preserve the supported lesson and limits. Keep illustrative names in the body unless they are the subject."
        " Never generalize from a case alone. Separate independently applicable criteria."
        + (GUIDANCE.replace("final predicate", "predicate verbatim, including an internal predicate")
           if payload.get("standalone_review") else GUIDANCE)
        + " Without proof the draft title stays. If inaccurate, correct it or report the issue. " + payload["instruction"])
    if compact:
        payload["instruction"] += (
            " In replacement fields only, body=body_md, why=classification_reason, own=primary_quote_ids,"
            " also=context_quote_ids. All evidence rules apply.")
    return drafts


def normalize_review_aliases(answer: object, schema: dict[str, Any]) -> None:
    """Canonicalize redundant names only in an explicitly compact review slot.

    This runs before strict validation. Never select between different values
    or touch dimensions, evidence IDs, unrelated fields or an omission.
    """
    if not isinstance(answer, dict) or not isinstance(answer.get("changes"), dict):
        return
    definitions = schema.get("$defs", {})
    slots = schema.get("properties", {}).get("changes", {}).get("properties", {})
    for name, fields in answer["changes"].items():
        if not isinstance(fields, dict) or "omit_reason" in fields:
            continue
        options = slots.get(name, {}).get("anyOf", [])
        for option in options:
            ref = option.get("$ref", "")
            if not ref.startswith("#/$defs/reading_primary_note_"):
                continue
            allowed = definitions.get(ref.rsplit("/", 1)[-1], {}).get("properties", {})
            # The outer transport slot already owns its one-based identity.
            # An equal integer is redundant, never a licence to remap the note.
            inner = fields.get("note")
            if ("note" not in allowed and type(inner) is int and inner > 0
                    and name == f"note_{inner}"):
                del fields["note"]
            for long, short in _NOTE.items():
                if short not in allowed or long in allowed or long not in fields:
                    continue
                if short not in fields or encoded(fields[short]) == encoded(fields[long]):
                    fields[short] = fields.pop(long)
            break


def restore_review_fields(note: dict[str, Any], titles: tuple[str, ...], index: int, *, standalone: bool) -> dict[str, Any]:
    """Called after strict provider schema validation, before canonical evidence checks."""
    result = dict(note)
    if len(titles) >= 3:
        _translate(result, _NOTE, unpack=True)
    cited = result["primary_quote_ids"] + result["context_quote_ids"]
    title = reviewed_title(result["title"], [titles[index]], result["body_md"], cited, standalone=standalone)
    if standalone and title is None and result["title"] is not None:
        result["_declined_title"] = True
    result["title"] = title or titles[index]
    return result


def pack_pairs(blocks: list[list[dict[str, Any]]]) -> tuple[list[list[dict[str, Any]]], str]:
    """Preserve pair-local citation numbers and the existing duplicate-quote bindings."""
    rule = (" Each sentence starts with its number and a space. Section=1 repeats the first section."
            " Citations=[number,quote text or same_quote_as number], add 0 for context.")
    rows = []
    for pair in blocks:
        row = []
        for i, item in enumerate(pair):
            citations = [[c["number"], c.get("quote", c.get("same_quote_as"))] + ([] if c["primary"] else [0])
                         for c in item["citations"]]
            sentences = [f"{number} {text}" for number, text in item["sentences"]]
            entry = {**item, "sentences": sentences, "citations": citations}
            if i and entry.get("section") and entry["section"] == pair[0].get("section"):
                entry["section"] = 1
            row.append(entry)
        rows.append(row)
    if len(encoded(rows)) + len(rule) < len(encoded(blocks)):
        return rows, rule
    return blocks, ""
