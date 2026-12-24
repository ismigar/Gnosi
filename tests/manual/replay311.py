"""Frozen draft reconstruction and independent diagnostics. Cache misses stay open."""
from copy import deepcopy
from pathlib import Path
import re
import sys

from backend.domains.llm_wiki.claim_final import _issues
from backend.domains.llm_wiki.editorial_inventory import anchors, structural_match
from backend.domains.llm_wiki.parallel_contrast import bilingual_trial
from backend.domains.llm_wiki.synthesis_grounding import supported_note
from calibrate_semantic_review import fingerprint, read
from coverage_review import compare
from local_editor import AUDIT, request
from recover_holdout import prepare
from replay310ter import covers_names, preserves_groups
from replay_editor36 import review_summary
from replay_quater37 import keeps_literals, main
from replay_repair37 import audit
from semantic_receipts import validate

BASE = Path("Etapa-3.10-quater/Validated")
FREEZE = "785bf1f154a83143f2dfc210952fcb39b9cfc27de6b2bd6f4a6704efd4fd6001"
CACHE = Path("Etapa-3.10-quater/local")


def without_refs(text, ids):
    def marker(match):
        if set(map(int, re.findall(r"\d+", match[0]))) <= set(ids):
            return ""
        return match[0]
    return re.sub(r" \(\d+(?:, *\d+)*\)(?=\.)", marker, text)


def inspect_claim(line, original, edit, ids, ask):
    body = edit["body_md"]
    quotes = [c["quote"] for c in edit["citations"]]
    prompt = request(AUDIT, [[i, q] for i, q in enumerate(quotes, 1)], line)
    try:
        vote = ask(prompt).strip()
    except FileNotFoundError:
        vote = ""
    with bilingual_trial():
        problems = _issues(line, quotes)
    return dict(claim=line, original=line in original, reference_normalized=line in without_refs(original, ids),
                present=line in body, retained=ask(compare(line, body)).strip() == "YES",
                source="confirmed" if vote == "YES" else "disputed" if vote else "unverified",
                review=fingerprint(prompt), issues=problems, names=covers_names([line], body),
                groups=preserves_groups([line], body), quantities=structural_match(line, body),
                overlap=sorted(anchors(line) & anchors(body)))


def drafts(original, edit, losses, ids):
    # Never split an unsupported sentence into a new managed note. A true
    # pair of existing notes is recoverable by the live reducer.
    seen = {edit["body_md"]}
    for text in (original, without_refs(original, ids), edit["body_md"]+" "+" ".join(losses)):
        if text in seen or len(text) > 1250 or any(s in text for s in ("\0", ".sc/", "://", "[[")):
            continue
        seen.add(text)
        yield text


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
    trace = []
    for pos, (edit, record, note) in enumerate(zip(edition["edits"], prior["revisions"], prior["checks"]["notes"], strict=True)):
        if not record["pending"]:
            continue
        page = record["page"]
        ids = next(d["ids"] for d in answers[0]["notes"] if d["page"] == page)
        lines = [x["claim"] for x in claims if x["page"] == page]
        original = " ".join(plan["notes"][i-1]["body_md"] for i in edit["replaces"])
        losses = record["losses"]
        findings = [inspect_claim(line, original, edit, ids, cached) for line in losses]
        attempts = []
        trace.append(dict(page=page, findings=findings, originals=edit["replaces"], attempts=attempts))
        for text in drafts(original, edit, losses, ids):
            attempt = dict(candidate=fingerprint(text), outcome="integrity")
            attempts.append(attempt)
            if (not covers_names(losses, text) or not preserves_groups(losses, text)
                    or not keeps_literals(edit["body_md"], text, lines)
                    or not all(structural_match(line, text) for line in losses)):
                continue
            attempt["outcome"] = "grounding"
            if not supported_note(text, [note], "ca"):
                continue
            trial = deepcopy(edition)
            new = trial["edits"][pos]
            new.update(body_md=text, reason="Restore verified original draft")
            if validate(base, trial, row, plan)["issues"]:
                continue
            attempt["outcome"] = "source"
            if not findings or any(f["source"] != "confirmed" or f["issues"] for f in findings):
                continue
            try:
                attempt["outcome"] = "retention"
                if edit["body_md"] not in text and cached(compare(edit["body_md"], text)).strip() != "YES":
                    continue
                attempt["outcome"] = "audit"
                if audit(dict(edits=[new]), claims, cached)[0]["pending"] or review_summary(trial, cached)["pending"]:
                    continue
            except FileNotFoundError:
                attempt["outcome"] = "missing_receipt"
                continue
            edition["edits"][pos] = new
            attempt["outcome"] = "recovered"
            break
        print(k, page, [x["source"] for x in findings], [a["outcome"] for a in attempts], flush=True)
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
    main(Path(sys.argv[1]), strategy=sys.modules[__name__])
