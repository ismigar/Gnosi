"""Private 3.7 quater. Re-evaluate only outstanding claims; never authorize publication."""

from contextlib import nullcontext
from copy import deepcopy
import json
import re
from pathlib import Path
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
import coverage_review
from claim_recovery37 import (
    keys,
    overlap,
    inside_quote,
    protected,
    anchors,
    numeric_context,
    retains_values,
    options,
    query,
)
from local_editor import controls, request, AUDIT
from recover_holdout import prepare
from replay_editor36 import review_summary
from replay_editor37 import improves
from replay_holdout37 import ROOT, CASES, sources
from replay_local_editor import local
from replay_repair37 import audit
from semantic_receipts import validate

BASE = Path("Etapa-3.7-ter/Validated")
FREEZE = "37cac2369e00956cb19afb9b1721c7723d27ddf98a244c5e2af91d24b8fce1fe"


def diagnose(line, edit, ids, ask):
    links = anchors(line, edit)
    evidence = [[i, c["quote"]] for i, c in enumerate(links, 1)]
    check = request(AUDIT, evidence, line)
    answer = ask(check).strip()
    proposal = ask(query(line, edit)).strip()
    return dict(
        claim=line,
        evidence=fingerprint(evidence),
        source_review=answer,
        numeric=numeric_context(line, ids, links),
        proposal=proposal,
    )


def keeps_literals(before, after, claims):
    for line in claims:
        for quote in re.findall(r'«([^»]+)»|“([^”]+)”|"([^"]+)"', line):
            literal = "".join(quote)
            if literal in before and literal not in after:
                return False
    return True


def preserves(old, new, removed, ask):
    links = old["citations"]
    if old["pages"] != new["pages"] or new["citations"][: len(links)] != links:
        return False
    for extra in new["citations"][len(links) :]:
        if (
            not extra.get("quote")
            or extra["quote"][:-1] not in new["body_md"]
            or not any(
                extra.get("page") == c["page"] and c["quote"].count(extra["quote"]) == 1
                for c in links
            )
        ):
            return False
    before = old["body_md"]
    after = new["body_md"]
    if not removed:
        return after.startswith(before + " ")
    left, sep, right = before.partition(removed)
    if (
        not sep
        or before.count(removed) != 1
        or inside_quote(left)
        or protected(removed)
        or not after.startswith(left.rstrip())
        or not after.endswith(right.lstrip())
    ):
        return False
    return all(
        ask(coverage_review.compare(text, after)).strip() == "YES" for text in (removed, before)
    )


def contributions(before, after, addition, ask):
    """A changed page verdict must be attributable to the actual new text."""
    evidence = []
    for line in before["losses"]:
        if line in after["losses"]:
            continue
        other = set().union(*(keys(x) for x in before["losses"] if x != line))
        hits = overlap(keys(line) - other, keys(addition))
        if len(hits) < 2:
            return []
        query = coverage_review.compare(line, addition)
        if ask(query).strip() != "YES":
            return []
        evidence.append(dict(claim=line, prompt=fingerprint(query), addition=fingerprint(addition)))
    return evidence


def run(k, row, origin, raw, prior, ask, strategy=None):
    base, plan, answers = prepare(k, row, origin, raw)
    result = deepcopy(prior)
    edition = result["edition"]
    claims = result["claims"]

    def check(e):
        v = validate(base, e, row, plan)
        if v["edition_hash"] != fingerprint(e):
            raise ValueError("Invalid edition hash")
        return v

    if check(edition)["issues"] or audit(edition, claims, ask) != prior["revisions"]:
        raise ValueError("Changed baseline")
    changes = []
    for pos, (n, r) in enumerate(zip(edition["edits"], prior["revisions"], strict=True)):
        if not r["pending"]:
            continue
        page = r["page"]
        draft = next(d for d in answers[0]["notes"] if d["page"] == page)
        ledger = [
            strategy.diagnose(line, n, draft["ids"], ask, row["pdf"])
            if strategy
            else diagnose(line, n, draft["ids"], ask)
            for line in r["losses"]
        ]
        trace = dict(page=page, ledger=ledger, attempts=[])
        changes.append(trace)
        best = r
        replaced = []
        while best["losses"]:
            old = edition["edits"][pos]
            remaining = [
                (d["claim"], d["proposal"]) for d in ledger if d["claim"] in best["losses"]
            ]
            choices = []
            proposals = (
                strategy.candidates(old, remaining, ledger) if strategy else options(old, remaining)
            )
            for candidate, removed, addition in proposals:
                attempt = dict(candidate=fingerprint(candidate), replaced=removed)
                trace["attempts"].append(attempt)
                body = candidate["body_md"]
                if not keeps_literals(
                    old["body_md"], body, [x["claim"] for x in claims if x["page"] == page]
                ):
                    attempt.update(rejected="lost_literal")
                    continue
                if not any(
                    line in body or ask(coverage_review.compare(line, body)).strip() == "YES"
                    for line in best["losses"]
                ):
                    attempt.update(rejected="losses")
                    continue
                if not preserves(old, candidate, removed, ask) or any(
                    ask(coverage_review.compare(text, body)).strip() != "YES" for text in replaced
                ):
                    attempt.update(rejected="retention")
                    continue
                (record,) = audit(dict(edits=[candidate]), claims, ask)
                attempt.update(review=record)
                if any(
                    d["source_review"] != "YES" and d["claim"] not in record["losses"]
                    for d in ledger
                ):
                    attempt.update(rejected="source_disagreement")
                    continue
                if not improves(best, record) or not retains_values(ledger, record, body):
                    continue
                attempt["contributions"] = contributions(best, record, addition, ask)
                if not attempt["contributions"]:
                    attempt.update(rejected="unsubstantiated recovery")
                    continue
                if strategy and not strategy.grounded(
                    old, addition, [x["claim"] for x in attempt["contributions"]], ask
                ):
                    attempt.update(rejected="unconfirmed addition")
                    continue
                trial = deepcopy(edition)
                trial["edits"][pos] = candidate
                issues = check(trial)["issues"]
                if issues:
                    attempt.update(issues=issues)
                    continue
                score = strategy.rank(record, body, addition) if strategy else ()
                choices.append((score, attempt, candidate, removed, record))
                if not strategy:
                    break
                attempt["score"] = list(score)
            if not choices:
                break
            _, attempt, candidate, removed, best = min(choices, key=lambda item: item[0])
            edition["edits"][pos] = candidate
            if removed:
                replaced.append(removed)
            attempt["accepted"] = True
        print(k, page, len(trace["attempts"]), len(best["losses"]), best["pending"], flush=True)
    reviews = audit(edition, claims, ask)
    summary = review_summary(edition, ask)
    checks = check(edition)
    if checks["issues"] or summary["pending"]:
        raise ValueError("Unverified final edition")
    for before, after in zip(prior["revisions"], reviews, strict=True):
        if before != after and not improves(before, after):
            raise ValueError("Editorial regression")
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


def main(out, model=None, strategy=None):
    sys.addaudithook(offline)
    rows, origins, raw = sources(CASES)
    base = strategy.BASE if strategy else BASE
    frozen = read(base / "freeze.json")
    if (
        fingerprint(frozen) != (strategy.FREEZE if strategy else FREEZE)
        or fingerprint([origins, raw]) != frozen["inputs"]
    ):
        raise ValueError("Changed trial")
    cache = strategy.CACHE if strategy else Path("Etapa-3.7-quater/local")

    def missing(query):
        return read(cache / (fingerprint(query) + ".json"))

    out.mkdir(mode=0o700)
    hashes = {}
    with whole_page_trial(), local(model, cache) if model else nullcontext(missing) as infer:

        def ask(query):
            old = ROOT / "local" / (fingerprint(query) + ".json")
            if not old.exists():
                old = Path("Etapa-3.7-ter/local") / old.name
            if strategy and not old.exists():
                old = Path("Etapa-3.7-quater/local") / old.name
            if hasattr(strategy, "run") and not old.exists():
                old = Path("Etapa-3.7-quinquies/local") / old.name
            return read(old) if old.exists() else infer(query)

        controls(ask)
        coverage_review.controls(ask)
        for k in CASES:
            prior = read(base / (k + ".json"))
            if fingerprint(prior) != frozen["results"][k]:
                raise ValueError("Changed prior")
            if hasattr(strategy, "run"):
                value = strategy.run(k, rows[k], origins[k], raw, prior, ask)
            else:
                value = run(k, rows[k], origins[k], raw, prior, ask, strategy)
            hashes[k] = fingerprint(value)
            (out / (k + ".json")).write_text(json.dumps(value, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps(dict(inputs=frozen["inputs"], results=hashes)))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
