"""Recheck privately curated edits from archived drafts. No automatic editorial approval.

Run from Fase3 with the trial checkout and tests/manual on PYTHONPATH.
The source fragments document provenance. Only the separately reviewed selection is applied.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys

from calibrate_semantic_review import fingerprint, read


def selected(case, edition, changes, pages, receipts, evidence):
    revised = deepcopy(edition)
    todo = set(pages)
    for row in changes:
        page, tag = row["page"], row["tag"]
        if type(page) is not int or page not in todo or not tag.endswith("-" + case):
            raise ValueError("Unexpected selection")
        todo.remove(page)
        edit, = [e for e in revised["edits"] if e["pages"] == [page]]
        if fingerprint(edit["body_md"]) != row["original"]:
            raise ValueError("Stale selection")
        response = json.loads(receipts[tag]["text"])
        texts = [item[field] for key, field in (("changes", "body"), ("issues", "reason"))
                 for item in response.get(key, []) if item["page"] == page]
        if not row["fragment"].strip() or not any(row["fragment"] in s for s in texts):
            raise ValueError("Untraceable fragment")
        if not row["body"].strip() or row["body"] == edit["body_md"] or not row["ids"]:
            raise ValueError("Missing revision or evidence")
        for i in row["ids"]:
            if type(i) is not int or not 1 <= i <= len(evidence) or evidence[i-1]["page"] != page:
                raise ValueError("Invalid local citation")
            if evidence[i-1] not in edit["citations"]:
                edit["citations"].append(evidence[i-1])
        edit.pop("selected", None)
        edit.update(body_md=row["body"], reason="Assisted editorial revision from " + tag)
    if todo:
        raise ValueError("Unaddressed pages")
    return revised


def replay(out):
    from backend.services.reading_local_model import offline
    from semantic_receipts import evidence, samples, validate

    sys.addaudithook(offline)
    raw = {p.stem: read(p) for p in Path("Etapa-3.4-ter").glob("*.raw")}
    folder = Path("Etapa-3.4-cal")
    flags = read(folder / "calibrated.json")
    hashes = read(folder / "replay/freeze.json")
    selections = read(Path("Etapa-3.4-rec/selection.json"))
    for data, digest in (
        (raw, "fa810cda1936295a3014d04877654efe6b99e74774c2fcd65cf536ae5691c8ab"),
        (flags, "896d7f69df24728cf60faa9c782a31e0f4108991693b1b33123ac7ce775f79f7"),
        (hashes, "3ca7cd15600fed7fed6a51a9a26ca102cb1704ac397b7c5b388392fd67f1c444"),
        (selections, "4c2d4fbc82d9485eb893c05c4577c020c61bd99e750bd8903f684670bde60a1e"),
    ):
        if fingerprint(data) != digest:
            raise ValueError("Changed private inputs")
    out.mkdir(mode=0o700)
    results = {}
    for case, row, base, plan in samples():
        original = read(folder / "replay" / f"{case}.json")
        if fingerprint(original) != hashes[case]:
            raise ValueError("Changed frozen reading")
        pages = [item["page"] for item in flags[case]["review"]]
        edition = selected(case, original["edition"], selections[case], pages, raw, evidence(base))
        checks = validate(base, edition, row, plan)
        if checks["issues"]:
            raise ValueError((case, checks["issues"]))
        result = dict(edition=edition, checks=checks, automatic_approval=False, prior=hashes[case],
                      assisted=True, selections=selections[case])
        results[case] = fingerprint(result)
        (out / f"{case}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(case, len(pages), "revised")
    if results.keys() != hashes.keys():
        raise ValueError("Incomplete trial")
    (out / "freeze.json").write_text(json.dumps(results))


if __name__ == "__main__":
    replay(Path(sys.argv[1]))
