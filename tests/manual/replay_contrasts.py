"""Offline-only, additive pass over independently reproduced holdout editions."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sys

import pypdfium2 as pdfium

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
from contrast_recovery import candidates
from recover_holdout import prepare
from replay_holdout35 import ROOT, INPUTS
from semantic_receipts import evidence, validate
from semantic_retention import retention_issues

BASE_HASH = "33371dbb7dcd35a07e069ce0ef0be4f3d5013be0c72aed81789128660a31b4bc"


def extend(prior, proposals, check):
    """Keep earlier notes intact; validate every addition in the entire edition."""
    edition = deepcopy(prior["edition"])
    audit = []
    for pos, original in enumerate(edition["edits"]):
        page, = original["pages"]
        for kind, line, links in proposals(original):
            if (not links or any(x["page"] != page for x in links)
                    or not line.strip() or line in original["body_md"]):
                continue
            trial = deepcopy(edition)
            note = trial["edits"][pos]
            note["body_md"] += " " + line
            note.pop("selected", None)
            for link in links:
                if link not in note["citations"]:
                    note["citations"].append(link)
            issues = retention_issues(prior, trial)
            if not issues:
                try:
                    issues = check(trial)["issues"]
                except ValueError as exc:
                    issues = [str(exc)]
            audit.append(dict(page=page, kind=kind, line=line, links=links, issues=issues))
            if not issues:
                edition = trial
                break
    checks = check(edition)
    if checks["issues"] or checks["edition_hash"] != fingerprint(edition):
        raise ValueError("Invalid final consolidation")
    pending = set(prior["review_pages"])
    pending.update(x["page"] for x in audit if not x["issues"])
    return dict(edition=edition, checks=checks, audit=audit, previous=fingerprint(prior),
                review_pages=sorted(pending), automatic_approval=False)


def recover(case, row, origin, raw, prior):
    base, plan, answers = prepare(case, row, origin, raw)
    spans = evidence(base)
    reasons = json.loads(raw.get(f"check1-{case}.raw", {"text": "{}"})["text"]).get("issues", [])
    with closing(pdfium.PdfDocument(row["pdf"])) as doc:
        def propose(edit):
            page, = edit["pages"]
            with closing(doc[page-1]) as p, closing(p.get_textpage()) as tp:
                native = tp.get_text_bounded().replace("\x02", "\xad")
            pool = [c for c in spans if c["page"] == page]
            drafts = [(n, [spans[i-1] for i in n["ids"] if spans[i-1]["page"] == page])
                      for a in answers for n in a["notes"] if n["page"] == page]
            findings = [x["reason"] for x in reasons if x["page"] == page]
            return candidates(edit, pool, drafts, findings, native)

        return extend(prior, propose, lambda e: validate(base, e, row, plan))


def main(out):
    sys.addaudithook(offline)
    raw = {p.name: read(p) for p in ROOT.glob("*.raw")}
    rows = read(ROOT / "inputs.json")
    origins = {k: read(Path(r["origin"])) for k, r in rows.items()}
    manifest = {k: [r["sha256"], r["language"], origins[k]] for k, r in rows.items()}
    hashes = read(Path("baseline/freeze.json"))
    if fingerprint([manifest, raw]) != INPUTS or fingerprint(hashes) != BASE_HASH:
        raise ValueError("Inputs changed")
    out.mkdir(mode=0o700)
    results = {}
    with whole_page_trial():
        for k, row in rows.items():
            prior = read(Path("baseline") / (k+".json"))
            if fingerprint(prior) != hashes[k]:
                raise ValueError("Baseline changed")
            value = recover(k, row, origins[k], raw, prior)
            print(k, [(x["page"], x["kind"], str(x["issues"])[:58]) for x in value["audit"]], flush=True)
            results[k] = fingerprint(value)
            (out / (k+".json")).write_text(json.dumps(value, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
