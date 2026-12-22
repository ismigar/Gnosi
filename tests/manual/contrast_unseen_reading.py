"""Compare frozen drafts with a separate, privately reviewed edition. Never publish."""
from copy import deepcopy
import json
from pathlib import Path
import sys

from replay_unseen_reading import RECEIPTS, ROOT, drafts, inputs, load
from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.resource_thesis import extract
from backend.services.reading_edition import revalidate
from backend.services.reading_local_model import offline
from backend.services.reading_local_trial import _groups
from backend.services.reading_receipt_sources import verify_attributions


def contrast(answers, original, revised):
    rows = []
    for before, after in zip(original, revised, strict=True):
        page, = before["pages"]
        if after["pages"] != [page] or before["replaces"] != after["replaces"]:
            raise ValueError("Changed page or draft lineage")
        rows.append(dict(page=page, drafts=[dict(stage=i, note=n) for i, a in enumerate(answers)
                                           for n in a["notes"] if n["page"] == page],
                         frozen=before["body_md"], reviewed=after["body_md"]))
    return rows


def review(case, row, source, receipts, frozen, patch):
    if canonical_hash(frozen) != patch["base"]:
        raise ValueError("Stale review")
    extraction, answers = drafts(case, source, receipts)
    plan, _ = _groups(source, extraction)
    pdf, digest = Path(row["pdf"]), row["sha256"]
    origin = deepcopy(source)
    edition = deepcopy(frozen["edition"])
    if canonical_hash(plan) != edition["plan_hash"] or canonical_hash(source) != edition["origin_hash"]:
        raise ValueError("Stale source or plan")
    if patch.get("ocr"):
        for segment in origin["segments"]:
            segment["text"] = patch["ocr"][str(segment["locator"]["page"])]
        for item in edition["findings"]:
            item["quote"] = patch["quotes"][item["quote"]]
        for edit in edition["edits"]:
            for citation in edit["citations"]:
                citation["quote"] = patch["quotes"][citation["quote"]]
        edition["origin_hash"] = canonical_hash(origin)
    if patch.get("thesis"):
        answer = edition["answer"]
        lines = list(extract(answer["summary"]))
        for index, replacement in patch["thesis"].items():
            old = lines[int(index)]
            if answer["summary"].count(old) != 1 or "\n" in replacement:
                raise ValueError("Ambiguous thesis edit")
            answer["summary"] = answer["summary"].replace(old, replacement)
    changes = patch["changes"].copy()
    for edit in edition["edits"]:
        edit.pop("selected", None)  # Original sentence provenance belongs to the frozen edition.
        change = changes.pop(str(edit["pages"][0]), None)
        if change:
            edit["body_md"] = change["body"]
            edit["reason"] = change["reason"]
            for quote in change["quotes"]:
                link = dict(page=edit["pages"][0], quote=quote)
                if link not in edit["citations"]:
                    edit["citations"].append(link)
    if changes:
        raise ValueError("Unapplied review")
    rows = contrast(answers, frozen["edition"]["edits"], edition["edits"])
    verify_attributions(edition["edits"], origin, pdf, digest)
    checks = revalidate(plan, edition, origin, pdf, digest, "ca")
    thesis = extract(edition["answer"]["summary"])
    if len(thesis or []) != 4 or mismatched_fields({"body_md": " ".join(thesis)}, row["language"]):
        checks["issues"].append("Invalid thesis")
    if any(n.get("review_status") == "pending" or mismatched_fields(n, "ca") for n in checks["notes"]):
        checks["issues"].append("Pending or wrong note language")
    if checks["issues"]:
        raise ValueError(f"{case} failed review: {checks['issues']}")
    return dict(base=patch["base"], comparison=rows, edition=edition, checks=checks, automatic_approval=False)


def main(folder):
    sys.addaudithook(offline)
    receipts = {p.name: load(p) for p in ROOT.glob("*.raw")}
    if canonical_hash(receipts) != RECEIPTS:
        raise ValueError("Changed receipts")
    patches = load(folder / "reviews.json")
    out = folder / "checked"
    out.mkdir(mode=0o700)
    for case, row, source in inputs():
        frozen = load(ROOT / "Resultats" / f"{case}.json")
        result = review(case, row, source, receipts, frozen, patches[case])
        (out / f"{case}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(case, result["checks"]["issues"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
