"""Revalidate a frozen paid corpus locally. Never publish or assume missing checks passed."""

from contextlib import nullcontext
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
import coverage_review
from local_editor import AUDIT, request, controls
from repair_holdout import repair
from replay_editor36 import review_summary
from replay_holdout37 import ROOT, CASES, sources
from replay_local_editor import local


def audit(edition, claims, ask):
    records = coverage_review.review(edition, claims, ask)
    for edit, record in zip(edition["edits"], records, strict=True):
        body = edit["body_md"]
        record["losses"] = []
        for line in record["missing"]:
            query = coverage_review.compare(line, body)
            if ask(query).strip() != "YES":
                record["losses"].append(line)
        query = request(
            AUDIT,
            [[i, c["quote"]] for i, c in enumerate(edit["citations"], 1)],
            edit["title"] + "\n" + body,
        )
        record["support"] = ask(query).strip()
        record["pending"] |= bool(record["losses"]) or record["support"] != "YES"
    return records


def run(k, row, origin, raw, ask):
    edition, claims, checks, _, _ = repair(k, row, origin, raw, ask)
    if checks["edition_hash"] != fingerprint(edition) or len(edition["edits"]) != len(
        origin["segments"]
    ):
        raise ValueError("Invalid edition")
    reviews = audit(edition, claims, ask)
    try:
        summary = review_summary(edition, ask)
    except ValueError as exc:
        summary = dict(pending=True, reason=str(exc))
    return dict(
        edition=edition,
        checks=checks,
        claims=claims,
        revisions=reviews,
        review_pages=[r["page"] for r in reviews if r["pending"]],
        summary_review=summary,
        summary_requires_review=summary["pending"],
        automatic_approval=False,
    )


def main(out, model=None):
    sys.addaudithook(offline)
    rows, origins, raw = sources(CASES)
    capture = read(ROOT / "Captura/freeze.json")
    if fingerprint([origins, raw]) != capture["inputs"]:
        raise ValueError("Changed capture")
    cache = ROOT / "local"

    def saved(query):
        return read(cache / (fingerprint(query) + ".json"))

    out.mkdir(mode=0o700)
    hashes = {}
    with whole_page_trial(), local(model, cache) if model else nullcontext(saved) as ask:
        controls(ask)
        coverage_review.controls(ask)
        for k in CASES:
            try:
                result = run(k, rows[k], origins[k], raw, ask)
            except ValueError as exc:
                result = dict(blocked=str(exc))
            hashes[k] = fingerprint(result)
            (out / (k + ".json")).write_text(json.dumps(result, ensure_ascii=False))
            print(
                k,
                result.get("blocked", "")[:55],
                str(result.get("checks", {}).get("issues"))[:65],
                result.get("review_pages"),
                result.get("summary_requires_review"),
                flush=True,
            )
    (out / "freeze.json").write_text(json.dumps(dict(inputs=capture["inputs"], results=hashes)))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
