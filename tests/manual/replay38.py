"""Private 3.8 replay. Original claims, audit and checks remain authoritative."""

from copy import deepcopy
from pathlib import Path
import sys
import re

from calibrate_semantic_review import fingerprint
from coverage_review import compare
from local_editor import AUDIT, request
from recover_holdout import prepare
from replay_editor36 import review_summary
from replay_editor37 import improves
from replay_quater37 import keeps_literals
from replay_repair37 import audit
from semantic_receipts import validate
from units38 import (
    proposals,
    split_units,
    numeric_proof,
    bilingual,
    ranked,
    normal,
    adjacent,
    alignment,
    keys,
    overlap,
)

BASE = Path("Etapa-3.7-quinquies/Validated")
FREEZE = "f6b4627dc7385870b7f10a3bc9209554bf6ae993f6e137df5d5eab2d11401eb4"
CACHE = Path("Etapa-3.8/local")


def prove(line, edit, addition, ask):
    if len(overlap(keys(normal(line)), keys(normal(addition)))) < 2:
        return False
    links = ranked(line, edit["citations"])
    pair = re.fullmatch(r"(.+): “([^“”]+)”", addition)
    if pair and (
        pair[2] not in [c["quote"] for c in links]
        or ask(request(AUDIT, [[1, pair[2]]], pair[1] + ".")).strip() != "YES"
    ):
        return False
    eligible = [links[i - 1] for i in numeric_proof(line, links)]
    if not eligible or not numeric_proof(line, [dict(quote=addition)]):
        return False
    if ask(compare(line, normal(addition))).strip() != "YES":
        return False
    return (
        ask(request(AUDIT, [[i, c["quote"]] for i, c in enumerate(eligible[:3], 1)], line)).strip()
        == "YES"
    )


def run(k, row, origin, raw, prior, ask):
    base, plan, answers = prepare(k, row, origin, raw)
    result = deepcopy(prior)
    edition = result["edition"]
    claims = result["claims"]

    def check(e):
        v = validate(base, e, row, plan)
        if v["edition_hash"] != fingerprint(e):
            raise ValueError("Changed edition")
        return v

    if check(edition)["issues"] or audit(edition, claims, ask) != prior["revisions"]:
        raise ValueError("Invalid baseline")
    segments = {s["locator"]["page"]: s["text"] for s in base["source"]["segments"]}
    changes = []
    for pos, (edit, r) in enumerate(zip(edition["edits"], prior["revisions"], strict=True)):
        if not r["pending"]:
            continue
        page = r["page"]
        ids = next(d["ids"] for d in answers[0]["notes"] if d["page"] == page)
        lines = split_units(r["losses"], ids)
        trace = dict(page=page, units=lines, attempts=[], matches=[], diagnostics=[])
        changes.append(trace)
        for line in lines:
            ledger = next(t["ledger"] for t in prior["changes"] if t["page"] == page)
            original = next((x["source_review"] for x in ledger if x["claim"] == line), None)
            proof = bilingual(line, edit, ask) if original == "YES" else None
            adjacent_links = []
            if not proof:
                for other, citation in adjacent(edit, edition["edits"], line):
                    adjacent_links.append(citation)
                    proof = bilingual(line, dict(other, citations=[citation]), ask)
                    if proof:
                        break
            context = alignment(line, edit["citations"])
            source = original
            if original != "YES":
                primary = ranked(line, edit["citations"])[:3] + adjacent_links
                source = ask(
                    request(AUDIT, [[i, c["quote"]] for i, c in enumerate(primary, 1)], line)
                ).strip()
            trace["diagnostics"].append(
                dict(
                    unit=line,
                    source=source,
                    original=original,
                    adjacent=adjacent_links,
                    aligned=context,
                    normalized=normal(line),
                    status="source_disagreement"
                    if source != "YES" or original not in (None, "YES") and not adjacent_links
                    else "quoted"
                    if proof
                    else "numeric_review"
                    if not context
                    else "verify_source",
                )
            )
            if proof:
                trace["matches"].append(dict(claim=line, citation=proof))
        choices = []
        for new, addition, removed in proposals(edit, lines, edition["edits"], segments):
            body = new["body_md"]
            attempt = dict(candidate=fingerprint(new))
            trace["attempts"].append(attempt)
            if not keeps_literals(
                edit["body_md"], body, [x["claim"] for x in claims if x["page"] == page]
            ):
                continue
            if removed and (
                any(c.isnumeric() for c in removed)
                or "\0" in removed
                or ask(compare(removed, body)).strip() != "YES"
                or ask(compare(edit["body_md"], body)).strip() != "YES"
            ):
                continue
            if not any(ask(compare(line, body)).strip() == "YES" for line in r["losses"]):
                continue
            (record,) = audit(dict(edits=[new]), claims, ask)
            if not improves(r, record):
                continue
            recovered = [s for s in r["losses"] if s not in record["losses"]]
            if any(
                (
                    d["source"] != "YES"
                    or (
                        d["original"] != "YES"
                        and not any(link in new["citations"] for link in d["adjacent"])
                    )
                )
                and d["unit"] in recovered
                for d in trace["diagnostics"]
            ):
                continue
            if not recovered or not all(prove(s, new, addition, ask) for s in recovered):
                continue
            trial = deepcopy(edition)
            trial["edits"][pos] = new
            if check(trial)["issues"] or review_summary(trial, ask)["pending"]:
                continue
            choices.append(((len(record["losses"]), bool(removed), len(body)), new, attempt))
        if choices:
            _, edition["edits"][pos], selected = min(choices, key=lambda x: x[0])
            selected["accepted"] = True
        print(k, page, len(trace["attempts"]), len(trace["matches"]), len(choices), flush=True)
    reviews = audit(edition, claims, ask)
    checks = check(edition)
    summary = review_summary(edition, ask)
    if (
        checks["issues"]
        or summary["pending"]
        or any(
            a != b and not improves(a, b) for a, b in zip(prior["revisions"], reviews, strict=True)
        )
    ):
        raise ValueError("Regression")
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


if __name__ == "__main__":
    from replay_quater37 import main

    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]) if len(sys.argv) > 2 else None,
        strategy=sys.modules[__name__],
    )
