"""Private offline editorial pass over the frozen 3.6 bis corpus. Never publish."""

from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import read, fingerprint
from backend.domains.llm_wiki.quantity_checks import _values
import coverage_review
from grounded_revision import revise
from local_editor import controls, AUDIT, request
from recover_holdout import prepare
from replay_holdout36 import sources, ROOT
from replay_local_editor import local
from replay_recovery36 import CAPTURE
from semantic_receipts import evidence, validate
from semantic_retention import retention_issues, index_pages
from summary_review import summary_request

BASE = Path("Etapa-3.6-bis/Resultats")
FREEZE = "3fb8d23783bd98d1adc55cbd79ab61ea3f3b957d535a460e90792c591cd7559a"


def review_summary(edition, ask):
    answer = edition["answer"]
    body, sep, thesis = answer["summary"].partition("<resource-thesis>")
    claims = (
        body.strip().splitlines()
        + thesis.strip().removesuffix("</resource-thesis>").strip().splitlines()
    )
    if (
        not sep
        or not thesis.strip().endswith("</resource-thesis>")
        or len(body.strip().splitlines()) != 4
        or len(claims) != 8
        or not all(c.strip() for c in claims)
    ):
        raise ValueError("Incomplete synthesis")
    ids = {i: [] for i in range(1, 9)}
    findings = edition["findings"]
    for pair in answer["support"]:
        n, i = pair["sentence"], pair["finding"]
        if type(n) is not int or type(i) is not int or n not in ids or not 1 <= i <= len(findings):
            raise ValueError("Invalid synthesis support")
        ids[n].append(i)
    if not all(ids.values()):
        raise ValueError("Unbound sentence")
    for n, line in enumerate(claims, 1):
        quotes = [findings[i - 1]["quote"] for i in ids[n]]
        if not _values(line) <= _values("\n".join(quotes)):
            raise ValueError(f"Unverified number in sentence {n}")
    query = summary_request(edition)
    reply = ask(query).strip()
    return dict(
        prompt=fingerprint(query),
        response=reply,
        links=ids,
        reviewed=fingerprint([answer, findings]),
        pending=reply != "YES",
    )


def finish(prior, edition, check, ask):
    old, new = (index_pages(e["edits"]) for e in [prior["edition"], edition])
    pages = set(prior["review_pages"])
    if (
        retention_issues(prior, edition)
        or not pages <= old.keys()
        or any(new[p] != old[p] for p in old.keys() - pages)
    ):
        raise ValueError("Changed protected content")
    checks = check(edition)
    if checks["issues"] or checks["edition_hash"] != fingerprint(edition):
        raise ValueError("Invalid final edition")
    subset = dict(edits=[new[p] for p in sorted(pages)])
    records = coverage_review.review(subset, prior["claims"], ask)
    for record in records:
        p = record["page"]
        edit = new[p]
        query = request(
            AUDIT, [[i, c["quote"]] for i, c in enumerate(edit["citations"], 1)], edit["body_md"]
        )
        reply = ask(query).strip()
        record.update(support=reply, support_prompt=fingerprint(query))
        if edit["body_md"] == old[p]["body_md"] or reply != "YES":
            record["pending"] = True
    summary = review_summary(edition, ask)
    return dict(
        edition=edition,
        checks=checks,
        revisions=records,
        summary_review=summary,
        review_pages=[x["page"] for x in records if x["pending"]],
        summary_requires_review=summary["pending"],
        automatic_approval=False,
        previous=fingerprint(prior),
    )


def run(k, row, origin, raw, prior, ask):
    base, plan, answers = prepare(k, row, origin, raw)
    edition = deepcopy(prior["edition"])
    pending = set(prior["review_pages"])
    for i, edit in enumerate(edition["edits"]):
        (page,) = edit["pages"]
        if page in pending:
            (draft,) = [n for n in answers[0]["notes"] if n["page"] == page]
            edition["edits"][i] = revise(edit, draft, answers[0]["summary"], evidence(base))
    return finish(prior, edition, lambda e: validate(base, e, row, plan), ask)


def main(out, model=None):
    sys.addaudithook(offline)
    rows, origins, raw = sources()
    capture = read(ROOT / "Captura/freeze.json")
    hashes = read(BASE / "freeze.json")
    if (
        fingerprint(hashes) != FREEZE
        or fingerprint(capture) != CAPTURE
        or fingerprint([origins, raw]) != capture["inputs"]
    ):
        raise ValueError("Changed trial")
    out.mkdir(mode=0o700)
    cache = Path("Etapa-3.6-ter/local")

    def saved(messages):
        return read(cache / (fingerprint(messages) + ".json"))

    results = {}
    with whole_page_trial(), local(model, cache) if model else nullcontext(saved) as ask:
        controls(ask)
        coverage_review.controls(ask)
        for k, row in rows.items():
            prior = read(BASE / (k + ".json"))
            if fingerprint(prior) != hashes[k]:
                raise ValueError("Changed edition")
            value = run(k, row, origins[k], raw, prior, ask)
            print(k, value["review_pages"], value["summary_requires_review"], flush=True)
            results[k] = fingerprint(value)
            (out / (k + ".json")).write_text(json.dumps(value, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
