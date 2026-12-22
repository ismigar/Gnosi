"""Reconstruct pending pages offline. No local vote can override a final gate."""
from copy import deepcopy
from pathlib import Path
import re
import sys

from backend.domains.llm_wiki.editorial_inventory import anchors, ranked_spans
from backend.domains.llm_wiki.editorial_variants import candidates
from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.reading_evidence import search_text
from backend.domains.llm_wiki.reading_quality import prose_issues
from backend.domains.llm_wiki.synthesis_grounding import supported_note
from backend.services.editorial_reconstruction import draft_query, evidence_for, inventory
from calibrate_semantic_review import fingerprint, read
from coverage_review import compare
from local_editor import AUDIT, request
from recover_holdout import prepare
from replay310ter import covers_names, preserves_groups
from replay_editor36 import review_summary
from replay_quater37 import keeps_literals, main
from replay_repair37 import audit
from semantic_receipts import validate
from units38 import split_units

BASE = Path("Etapa-3.10-ter/Validated")
FREEZE = "2ab48fd3df94a3c9628ed2e92f912d397ec02775da8d3226b10bd698d5094160"
CACHE = Path("Etapa-3.10-quater/local")


def rebuild(note, units, claims, draft, source, segments):
    # The original direct quotes must remain anchored. Local output is untrusted.
    quotes = source["evidence"]
    for text in (draft.strip(), " ".join(dict.fromkeys(claims))):
        if (not text or len(text) > 1250 or not text.endswith((".", "!", "?", ".”"))
                or any(tag in text for tag in ("\0", ".sc/", "://", "[[", "]]", "REFUSE"))
                or not supported_note(text, [note], "ca")):
            continue
        new = dict(note, body_md=text)
        if not mismatched_fields(new, "ca") and not prose_issues(new, segments, "ca"):
            yield text
    # Retain short explanatory prose around independently checked evidence.
    groups = []
    for line in units:
        options = [] if ".sc/" in line else [line]
        # Never copy glyph transport codes into prose. Require visual and text agreement.
        names = re.findall(r"[A-Z](?:/[a-z]\.sc)+", line)
        if names and all(search_text(name).casefold() in source["terms"] for name in names):
            options.append(re.sub(r"[A-Z](?:/[a-z]\.sc)+", lambda m: search_text(m[0]), line))
        for i in ranked_spans(line, quotes)[:3]:
            q = quotes[i]
            if (q and q[0].isupper() and q.endswith(".") and not any(s in q for s in ("\0", ".sc/", "\n"))
                    and len(anchors(q) & anchors(line)) >= 2 and q not in note["body_md"]):
                options.append("“"+q+"”")
        groups.append(options)
    yield from candidates(note, groups, segments)
    # Give preference to the restored evidence when a long quote duplicates a
    # draft sentence. All removed material must pass the old-vs-new review.
    if len(units) == 1:
        for literal in groups[0][1:]:
            sentences = re.split(r"(?<=[.!?]) +", note["body_md"])
            if len(sentences) < 3 or "“" in note["body_md"]:
                continue
            order = ranked_spans(units[0], sentences)
            text = " ".join(x for i, x in enumerate(sentences) if i not in order[:2])
            if text:
                yield from candidates(dict(note, body_md=text), [[literal]], segments, preserve=True)


def run(k, row, origin, raw, prior, ask):
    def cached(query):
        for folder in ("Etapa-3.8/local", "Etapa-3.10-ter/local"):
            path = Path(folder)/(fingerprint(query)+".json")
            if path.exists():
                return read(path)
        return ask(query)

    base, plan, answers = prepare(k, row, origin, raw)
    result = deepcopy(prior)
    edition, claims = result["edition"], result["claims"]
    if validate(base, edition, row, plan) != prior["checks"] or audit(edition, claims, cached) != prior["revisions"]:
        raise ValueError("Stale baseline")
    segments = base["source"]["segments"]
    evidence = dict(evidence_for(edition, prior["revisions"], origin["segments"], row))
    trace = []
    for pos, (edit, record, note) in enumerate(zip(edition["edits"], prior["revisions"], prior["checks"]["notes"], strict=True)):
        if not record["pending"]:
            continue
        page = record["page"]
        source = evidence[page]
        ids = next(d["ids"] for d in answers[0]["notes"] if d["page"] == page)
        lines = [x["claim"] for x in claims if x["page"] == page]
        units = split_units(record["losses"], ids)
        before = inventory(units, source, edit["body_md"])
        attempts = []
        trace.append(dict(page=page, before=before, attempts=attempts, context=source["context"],
                          ocr=source["ocr"], terms=source["terms"]))
        draft = cached(draft_query(edit, lines, record["losses"], source))
        seen = set()
        for text in rebuild(note, units, lines, draft, source, segments):
            if text in seen or text == edit["body_md"]:
                continue
            seen.add(text)
            if len(seen) > 8:
                break
            after = inventory(units, source, text)
            attempt = dict(candidate=fingerprint(text), outcome="structure", after=after)
            attempts.append(attempt)
            if (not all(u["structure"] for u in after) or not covers_names(units, text)
                    or not preserves_groups(units, text) or not keeps_literals(edit["body_md"], text, lines)):
                continue
            trial = deepcopy(edition)
            new = trial["edits"][pos]
            new.update(body_md=text, reason="Reconstruct from original claims and verified citations")
            attempt["outcome"] = "grounding"
            if validate(base, trial, row, plan)["issues"]:
                continue
            attempt["outcome"] = "unit"
            for unit, item in zip(units, after, strict=True):
                order = ranked_spans(unit, source["evidence"])
                spans = [[i+1, source["evidence"][i]] for i in order[:3]]
                item["spans"] = [i for i, _ in spans]
                item["supported"] = cached(request(AUDIT, spans, unit)).strip() == "YES"
                item["retained"] = item["literal"] or cached(compare(unit, text)).strip() == "YES"
            if not all(item["supported"] and item["retained"] for item in after):
                continue
            attempt["outcome"] = "retention"
            if edit["body_md"] not in text and cached(compare(edit["body_md"], text)).strip() != "YES":
                continue
            attempt["outcome"] = "audit"
            if audit(dict(edits=[new]), claims, cached)[0]["pending"] or review_summary(trial, cached)["pending"]:
                continue
            edition["edits"][pos] = new
            attempt["outcome"] = "recovered"
            break
        print(k, page, [a["outcome"] for a in attempts], flush=True)
    reviews = audit(edition, claims, cached)
    checks = validate(base, edition, row, plan)
    summary = review_summary(edition, cached)
    if checks["issues"] or summary["pending"] or any(
        new != old and (new["pending"] or not old["pending"])
        for old, new in zip(prior["revisions"], reviews, strict=True)
    ):
        raise ValueError("Regression")
    result.update(checks=checks, revisions=reviews, summary_review=summary,
                  review_pages=[r["page"] for r in reviews if r["pending"]],
                  recovery=trace, previous=fingerprint(prior), automatic_approval=False)
    return result


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv)>2 else None, strategy=sys.modules[__name__])
