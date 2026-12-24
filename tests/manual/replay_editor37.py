"""Offline-only revision of the frozen 3.7 bis batch. No approval or publication."""

from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
import coverage_review
from editorial_recovery import suggestions, variants
from local_editor import controls
from recover_holdout import prepare
from replay_editor36 import review_summary
from replay_holdout37 import ROOT, CASES, sources
from replay_local_editor import local
from replay_repair37 import audit
from semantic_receipts import validate

BASE = Path("Etapa-3.7-bis/Final")
FREEZE = "474375ce6291b71dae7f890df85eddc9fa0dac9603f73f1ea42fecf1fa55e60b"


def improves(old, new):
    return (
        old["pending"]
        and old["page"] == new["page"]
        and not new["extractive"]
        and new["support"] == "YES"
        and new["response"] in {"YES", "verbatim"}
        and set(new["losses"]) <= set(old["losses"])
        and (not new["pending"] or len(new["losses"]) < len(old["losses"]))
    )


def run(k, row, origin, raw, prior, ask):
    base, plan, answers = prepare(k, row, origin, raw)
    result = deepcopy(prior)
    edition = result["edition"]
    claims = result["claims"]
    changes = []

    def check(e):
        v = validate(base, e, row, plan)
        if v["edition_hash"] != fingerprint(e):
            raise ValueError("Invalid edition hash")
        return v

    if check(edition)["issues"] or audit(edition, claims, ask) != prior["revisions"]:
        raise ValueError("Changed baseline")
    for pos, (n, r) in enumerate(zip(edition["edits"], prior["revisions"], strict=True)):
        if not r["pending"]:
            continue
        page = r["page"]
        focus = [x["claim"] for x in claims if x["page"] == page]
        draft = next(d for d in answers[0]["notes"] if d["page"] == page)
        summaries = [x["text"] for x in answers[0]["summary"] if set(x["ids"]) <= set(draft["ids"])]
        reply = suggestions(n, r, ask)
        trace = dict(page=page, reply=fingerprint(reply), attempts=[])
        changes.append(trace)
        best = r
        # Retry only on a strict decrease in unresolved claims. Do not
        # regenerate text or re-open an edition that already passed.
        while best["pending"]:
            previous = best
            n = edition["edits"][pos]
            for candidate in variants(n, previous, reply, focus, summaries):
                attempt = dict(candidate=fingerprint(candidate))
                trace["attempts"].append(attempt)
                if not candidate["body_md"].startswith(n["body_md"] + " "):
                    raise ValueError("Protected text changed")
                trial = deepcopy(edition)
                trial["edits"][pos] = candidate
                issues = check(trial)["issues"]
                if issues:
                    attempt.update(issues=issues)
                    continue
                (record,) = audit(dict(edits=[candidate]), claims, ask)
                attempt.update(review=record)
                if improves(best, record):
                    edition["edits"][pos] = candidate
                    trace["selected"] = fingerprint(candidate)
                    best = record
                    if not best["pending"]:
                        break
            if previous is best:
                break
        print(k, page, len(trace["attempts"]), len(best["losses"]), best["pending"], flush=True)
    reviews = audit(edition, claims, ask)
    summary = review_summary(edition, ask)
    checks = check(edition)
    if checks["issues"] or summary["pending"]:
        raise ValueError("Unverified final edition")
    result.update(
        checks=checks,
        revisions=reviews,
        review_pages=[x["page"] for x in reviews if x["pending"]],
        summary_review=summary,
        summary_requires_review=False,
        automatic_approval=False,
        previous=fingerprint(prior),
        changes=changes,
    )
    return result


def main(out, model=None):
    sys.addaudithook(offline)
    rows, origins, raw = sources(CASES)
    frozen = read(BASE / "freeze.json")
    if fingerprint(frozen) != FREEZE or fingerprint([origins, raw]) != frozen["inputs"]:
        raise ValueError("Changed trial")
    cache = Path("Etapa-3.7-ter/local")

    def missing(query):
        return read(cache / (fingerprint(query) + ".json"))

    out.mkdir(mode=0o700)
    hashes = {}
    with whole_page_trial(), local(model, cache) if model else nullcontext(missing) as infer:

        def ask(query):
            old = ROOT / "local" / (fingerprint(query) + ".json")
            return read(old) if old.exists() else infer(query)

        controls(ask)
        coverage_review.controls(ask)
        for k in CASES:
            prior = read(BASE / (k + ".json"))
            if fingerprint(prior) != frozen["results"][k]:
                raise ValueError("Changed prior")
            value = run(k, rows[k], origins[k], raw, prior, ask)
            hashes[k] = fingerprint(value)
            (out / (k + ".json")).write_text(json.dumps(value, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps(dict(inputs=frozen["inputs"], results=hashes)))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
