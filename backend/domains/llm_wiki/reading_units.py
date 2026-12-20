"""Plan autonomous claims. Similarity nominates pairs, never authorizes deletion."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.semantic_context import terms

AUTONOMY = (
    " Read each title alone. State the actual relationship, decision or consequence in concrete words,"
    " avoiding topic labels, empty abstractions and unexplained references. Read the body without the"
    " title, book, adjacent notes, links or quotes. Name the subject, explain the claim and why it holds,"
    " its scope and limits as supported. When the source gives a useful example, explain exactly how it"
    " illustrates the general rule. Never invent examples, causes or implications. Keep independent uses separate."
)
PLAN = (
    " Before drafting, group the primary passages by the question they answer. Write one answer for a"
    " principle, its rationale, example, steps and exceptions. Cite the supporting originals directly."
    " For each absorbed passage use an empty notes list and reason 'Covered by passage_N' with the one-based"
    " anchor in this batch. If unsure, retain distinct claims. Counts are never quotas."
    " Point directly to the note that explains and cites the passage, never a chain of omissions."
    " Reassign an illustration to the claim it actually clarifies. The source remains authoritative."
)
REVIEW_SUMMARY = (
    " Keep assessment concise: give decisions and reasons for corrections and findings."
    " Do not repeat unchanged note bodies or quote catalogs in assessment. Preserve all proofs.")
CHECK = (
    " In assessment tie each central action, actor, recipient and condition to the note and its exact original."
    " Treat unsupported substitutions as unresolved."
    " For each draft ask whether its title answers a question and its body explains that answer"
    " without the title. If the body echoes the title, develop it using available evidence. Correct failures. Check that the body actually explains"
    " each absorbed original, including how each example supports the principle. If evidence cannot"
    " resolve a defect, request it or report the affected note in unresolved_issues."
)
JOIN = (
    " Inspect unit_candidates (pairs of one-based note positions). Only if one is entirely an illustration"
    " or restatement of the same claim, integrate both in a rewritten replacement with an informative title,"
    " explaining the connection and retaining all claims, qualifications and original citations from both."
    " This shortcut is only for already accurate, concise drafts with identical classifications. The replacement"
    " body must retain both complete bodies verbatim and add a sentence explaining their connection."
    " If that would repeat text or either draft needs correction, keep and improve each note separately."
    " A candidate may only be removed here through JOIN. Report any policy exclusion or unsupported"
    " candidate in unresolved_issues for separate review of that note."
    " To consolidate, set the other note's omit_reason to exactly 'JOIN N' where N is the replacement"
    " position. Use disjoint pairs. Keep separate if either idea is independently useful or uncertain."
)
_DEPENDENT = re.compile(
    r"^(?:com a la nota anterior|como en la nota anterior|comme dans la note précédente|as (?:noted|explained) above|as in the previous note|com (?:hem vist|s.ha dit) abans|"
    r"como (?:vimos|se dijo) antes|comme indiqué plus haut|(?:aquesta|esta|this|cette) (?:nota|note) anterior)\b", re.I)
_EXAMPLE = re.compile(r"\b(?:ejemplo|exemple|example|ilustra|illustrates?|il·lustra|exemplifica|muestra con)\b", re.I)


def isolation_issues(note: dict[str, Any], *, rewrite: bool = False, standalone: bool = True) -> list[str]:
    from backend.domains.llm_wiki.review_claims import relies_on_context
    title, body = (str(note.get(k, "")).strip() for k in ("title", "body_md"))
    if rewrite and title and re.sub(r"[\W_]+", "", title.casefold()) == re.sub(r"[\W_]+", "", body.casefold()):
        return ["Explain the claim in the body instead of repeating the title."]
    if re.fullmatch(r"(?i:exemple (?:de|d[’'])|ejemplo de|example of|exemple d[eu])\s*"
                    r"[A-ZÀ-Þ][^\W\d_]*(?:\s+[A-ZÀ-Þ][^\W\d_]*){0,3}[.:]?", title):
        return ["State the lesson of the example in the title."]
    if _DEPENDENT.search(title) or _DEPENDENT.search(body):
        return ["Replace the opening reference to previous material with the actual subject and claim."]
    if standalone and (relies_on_context(title) or relies_on_context(body)):
        return ["Give the missing explanation or condition here instead of referring to another passage."]
    if re.fullmatch(r"(?:exemple|ejemplo|example|conclusió|conclusión|conclusion|introducció|introducción|introduction|"
                    r"consideracions generals|consideraciones generales|general considerations)(?: \d+)?[.:]?", title, re.I):
        return ["The title must say what the reader learns, not just label a section."]
    return []


def candidates(entries: list[dict[str, object]], targets: list[Any]) -> list[list[int]]:
    pairs = []
    for i, entry in enumerate(entries):
        a = record(entry["note"])
        for j in range(i + 1, min(i + 4, len(entries))):
            b = record(entries[j]["note"])
            if targets[i][0] != targets[j][0]:
                continue
            left, right = (record(targets[k][3].get("locator")) for k in (i, j))
            if any(left.get(k) != right.get(k) for k in ("section", "section_path")):
                continue
            titles = terms(str(a["title"])) & terms(str(b["title"]))
            bodies = terms(str(a["body_md"])) & terms(str(b["body_md"]))
            if (len(titles) >= 2 or (len(bodies) >= 3 and
                    _EXAMPLE.search(str(a["body_md"]) + " " + str(b["body_md"])))):
                pairs.append([i + 1, j + 1])
    return pairs


def check_units(batch: Any, notes: list[dict[str, object]]) -> None:
    if not batch.payload.get("autonomous_units"):
        return
    from backend.domains.llm_wiki.editorial_pending import flag
    standalone = bool(batch.payload.get("standalone_review"))
    used: set[int] = set()
    proposed = {slot for pair in batch.payload.get("unit_candidates", []) for slot in pair}
    for pos, note in enumerate(notes, 1):
        if "_review_omission" not in note:
            problems = isolation_issues(note, standalone=standalone)
            if standalone and (note.pop("_declined_title", False) or problems):
                notes[pos - 1] = flag(note, "context" if problems else "title")
            elif problems:
                raise ValueError(f"note_{pos}: {problems[0]}")
            continue
        reason = str(note["_review_omission"]).strip()
        if not reason.upper().startswith("JOIN"):
            if pos in proposed:
                raise ValueError("A candidate needs JOIN or separate review before exclusion.")
            if re.search(r"(?i)\b(?:consolid\w*|covered by|duplicat\w*|redundan\w*|integrat\w*|merged|absor\w*)\b", reason):
                raise ValueError("A consolidation requires an explicit JOIN and a grounded replacement.")
            continue
        if getattr(batch, "defer_joins", False):
            raise ValueError("Keep both candidates for the independent editorial decision.")
        match = re.fullmatch(r"JOIN ([1-9][0-9]{0,5})", reason)
        target = int(match[1]) if match else 0
        pair = sorted((pos, target))
        if (pair not in batch.payload.get("unit_candidates", []) or used.intersection(pair)
                or target > len(notes) or not target or target == pos):
            raise ValueError("Invalid or overlapping consolidation. Keep independent notes separate.")
        used.update(pair)
        merged = notes[target - 1]
        originals = [batch.targets[k - 1][2] for k in pair]
        remainder = " ".join(str(merged["body_md"]).split())
        for original in sorted(originals, key=lambda n: len(str(n["body_md"])), reverse=True):
            part = " ".join(str(original["body_md"]).split())
            if not part or part not in remainder:
                raise ValueError("Retain both complete bodies in the joined explanation or keep separate notes.")
            remainder = remainder.replace(part, " ", 1)
        if ("_review_omission" in merged or len(remainder.split()) < 4
                or not all(n.get("dimensions") == merged.get("dimensions") for n in originals)):
            raise ValueError("Consolidation needs an explicit explanation and compatible classifications.")
        citations = {encoded(c) for c in records(merged["citations"])}
        if not all(encoded(c) in citations for n in originals for c in records(n["citations"])):
            raise ValueError("Keep every original citation of both notes or retain separate notes.")


def bind_units(plans: dict[str, Any], primary: list[tuple[str, dict[str, object]]]) -> None:
    """Resolve reader-local passage numbers while the exact extraction batch still exists."""
    for owner, source in primary:
        if owner not in plans:
            continue
        for row in plans[owner]["coverage"]:
            if row["segment_id"] != source["id"]:
                continue
            match = re.fullmatch(r"Covered by passage_([1-9][0-9]{0,5})", row["reason"].strip(), re.I)
            if match and int(match[1]) <= len(primary):
                anchor_owner, anchor = primary[int(match[1]) - 1]
                row["unit_anchor"] = [anchor_owner, anchor["id"], anchor.get("locator")]


def _covered(plans: dict[str, Any], chunks: dict[str, dict[str, object]], owner: str,
             source: dict[str, object], row: dict[str, Any]) -> bool:
    anchor = row.get("unit_anchor")
    if not isinstance(anchor, list) or len(anchor) != 3 or anchor[0] not in chunks:
        return False
    chunk = chunks[anchor[0]]
    if chunk.get("origin_id") != chunks[owner].get("origin_id"):
        return False
    if not any(s["id"] == anchor[1] and s.get("locator") == anchor[2] for s in records(chunk["segments"])):
        return False
    for note in records(plans[anchor[0]]["notes"]):
        if note["source_segment_id"] == anchor[1] and any(
                c["segment_id"] == source["id"] and c.get("source_locator", source.get("locator")) == source.get("locator")
                and str(c["quote"]) in str(source["text"]) for c in records(note["citations"])):
            return True
    return False


def _literal_examples(plans: dict[str, Any], chunks: dict[str, dict[str, object]]) -> set[str]:
    """A reviewed note must preserve the entire example both in prose and as a bound citation."""
    from collections import Counter
    sources = {str(s["id"]): (chunk, s) for chunk in chunks.values() for s in records(chunk["segments"])}
    counts = Counter(str(s["id"]) for chunk in chunks.values() for s in records(chunk["segments"]))
    matches: Counter[str] = Counter()
    for owner, chunk in chunks.items():
        if not chunk.get("origin_id"):
            continue
        for note in records(plans[owner]["notes"]):
            if note.get("review_status") == "pending" or "_review_omission" in note:
                continue
            for citation in records(note.get("citations")):
                key = str(citation["segment_id"])
                if counts[key] != 1 or key == note["source_segment_id"]:
                    continue
                other, source = sources[key]
                text = str(source["text"])
                if (chunk["origin_id"] == other.get("origin_id") and len(text.split()) >= 8
                        and citation.get("source_locator", source.get("locator")) == source.get("locator")
                        and citation.get("quote") == text and text in str(note.get("body_md", "")).splitlines()):
                    matches[key] += 1
    return {key for key, count in matches.items() if count == 1}


def _suspect_omission(reason: str, source: dict[str, Any]) -> bool:
    # Free text claiming redundancy is not a proof of absorption.
    text = str(source.get("text", "")).strip()
    return len(text.split()) >= 2 and not re.fullmatch(
        r"(?:(?:next|previous|següent|anterior|siguiente|suivant) (?:page|pàgina|página|chapter|capítol|capítulo|chapitre)"
        r"|table of contents|índex general|tabla de contenidos|table des matières)[.]?", text, re.I)


def missing_claims(coverage: list[dict[str, object]], notes: list[dict[str, object]],
                   chunks: list[dict[str, object]], state: dict[str, Any] | None = None) -> list[str]:
    from backend.domains.llm_wiki.review_selection import passage_occurrence
    from backend.domains.llm_wiki.front_matter import classify_non_substantive_chunks
    automatic = classify_non_substantive_chunks(chunks)
    cited = {str(c.get("segment_id")) for note in notes for c in records(note.get("citations"))}
    rows = {(str(row.get("chunk_id", "")), str(row["segment_id"])): row for row in coverage}
    warnings = []
    for chunk in chunks:
        owner = str(chunk.get("id", ""))
        for source in records(chunk.get("segments")):
            key = str(source["id"])
            row = rows.get((owner, key), rows.get(("", key)))
            if not row or key in cited or (owner in automatic and automatic[owner] == row.get("reason")) or not _suspect_omission(str(row.get("reason", "")), source):
                continue
            message = f"Review omitted passage {key} ({row.get('reason')})"
            warnings.append(message)
            if state is not None:
                occurrence = passage_occurrence(chunk, source)
                state.setdefault("pending_audits", {}).setdefault(occurrence, {
                    "reason": message, "chunk_id": owner, "locator": source.get("locator"),
                    "audit_findings": ["The original lacks a cited note. Restore any independent claim or qualification."]})
    return warnings


def unit_audits(plans: dict[str, Any], chunks: list[dict[str, object]], *, reviewed: bool = False) -> list[str]:
    from backend.domains.llm_wiki.front_matter import opening_index, unverified_deferral
    from backend.domains.llm_wiki.review_selection import passage_key
    owners = {str(c["id"]): c for c in chunks}
    flags = []
    from backend.domains.llm_wiki.front_matter import classify_non_substantive_chunks
    automatic = classify_non_substantive_chunks(chunks)
    roles = opening_index(chunks)
    examples = _literal_examples(plans, owners) if reviewed else set()
    for owner, chunk in owners.items():
        plan = plans[owner]
        primary = {n["source_segment_id"] for n in plan["notes"]}
        rows = {r["segment_id"]: r for r in records(plan["coverage"])}
        for number, source in enumerate(records(chunk["segments"])):
            row = rows.get(source["id"], {})
            if (row.get("reason") == "Supporting example" and "unit_anchor" not in row
                    and str(source["id"]) in examples):
                continue
            reason = str(row.get("reason", ""))
            if owner in automatic and automatic[owner] == reason:
                continue
            absorbed = reason.casefold().startswith(("covered by", "consolidated", "supporting example"))
            if (row.get("claim_memory") or (source["id"] not in primary
                    and (absorbed or unverified_deferral((owner, number) in roles, reason)
                         or (len(str(source.get("text", "")).split()) >= 4 and _suspect_omission(reason, source)))
                    and not _covered(plans, owners, owner, source, row))):
                flags.append(passage_key(source))
    return flags


def prepare_units(state: dict[str, Any], chunks: list[dict[str, object]]) -> None:
    """Resolve coverage against bound evidence before review. Escalate unverifiable absorption."""
    if not state.get("autonomous_units") or state.get("units_prepared"):
        return
    from backend.domains.llm_wiki.consolidation_sources import deduplicate
    deduplicate(state)
    state["unit_audits"] = unit_audits(state["plans"], chunks)
    state["units_prepared"] = True
