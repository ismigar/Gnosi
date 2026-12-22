"""Private, network-disabled stage 3.6 bis. Does not read reference answers."""

from pathlib import Path
import json
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import read, fingerprint
import coverage_review
from draft_recovery import reconstruct
from recover_holdout import prepare
from replay_holdout36 import ROOT, sources
from replay_local_editor import local
from semantic_receipts import validate

CAPTURE = "31311598ce3c58dcc531033f5a06ee2ad43a7790b4e476074731548815ffff26"


def recover(case, row, origin, raw, previous, ask):
    base, plan, answers = prepare(case, row, origin, raw)
    edition, audit = reconstruct(base, answers, row["language"])
    checks = validate(base, edition, row, plan)
    summary = edition["answer"]["summary"].partition("<resource-thesis>")[0]
    if len(summary.strip().splitlines()) != 4:
        checks["issues"].append("Incomplete summary")
    if checks["issues"] or checks["edition_hash"] != fingerprint(edition):
        raise ValueError(f"{case}: invalid recovery {checks['issues']}")
    if len(edition["edits"]) != len(origin["segments"]):
        raise ValueError("Changed note count")
    reviews = coverage_review.review(edition, audit, ask)
    return dict(
        edition=edition,
        checks=checks,
        claims=audit,
        coverage=reviews,
        previous=previous,
        review_pages=[x["page"] for x in reviews if x["pending"]],
        summary_requires_review=True,
        automatic_approval=False,
    )


def main(out, model=None):
    sys.addaudithook(offline)
    rows, origins, raw = sources()
    prior = read(ROOT / "Captura/freeze.json")
    if fingerprint(prior) != CAPTURE or prior["inputs"] != fingerprint([origins, raw]):
        raise ValueError("Changed trial")
    out.mkdir(mode=0o700)
    hashes = {}
    cache = Path("Etapa-3.6-bis/local")

    def saved(messages):
        return read(cache / (fingerprint(messages) + ".json"))

    from contextlib import nullcontext

    with whole_page_trial(), local(model, cache) if model else nullcontext(saved) as ask:
        coverage_review.controls(ask)
        for k, row in rows.items():
            value = recover(k, row, origins[k], raw, prior["results"][k], ask)
            hashes[k] = fingerprint(value)
            (out / (k + ".json")).write_text(json.dumps(value, ensure_ascii=False))
            print(k, value["review_pages"], flush=True)
    (out / "freeze.json").write_text(json.dumps(hashes))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
