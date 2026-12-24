"""Reconcile a frozen external review without treating its prose as approved."""
from copy import deepcopy
import json
from pathlib import Path
import sys

from calibrate_semantic_review import fingerprint, read

BASE = Path("Etapa-3.11/Validated")
FREEZE = "1c3ed4eebe4dd39b8c430647cca0e389e5df8b96f6b4586a46c6dba4373afe4a"
CACHE = Path("Etapa-3.10-quater/local")
ROOT = Path("Etapa-3.12")


def bind(case, page):
    """IDs are local to the frozen request. No missing or invented evidence."""
    if case["id"] != page["id"] or not isinstance(page["body"], str):
        raise ValueError("Wrong page")
    for (number, _), record in zip(case["claims"], page["claims"], strict=True):
        if (type(record["id"]) is not int or record["id"] != number
                or record["verdict"] not in ("missing", "present", "uncertain", "unsupported")
                or not record["why"].strip() or not record["refs"]
                or any(type(i) is not int or not 1 <= i <= len(case["evidence"]) for i in record["refs"])):
            raise ValueError("Unbound verdict")


def adjudication():
    request = read(ROOT/"request.json")
    receipt = read(ROOT/"review.raw")
    pages = json.loads(receipt["text"])["pages"]
    if (fingerprint(request) != "6194a381818fe66e3f2e3d9aff74425e7336a560fad9e3d150971a7ba9ccc645"
            or receipt["model"] != "gpt-6.2-sol"
            or fingerprint(dict(pages=pages)) != "7fc712ffd5759cc8ba5532af663ad82379596f814efd7f1fa62c6e16e5273607"):
        raise ValueError("Changed review")
    pairs = {}
    for case, page in zip(request["cases"], pages, strict=True):
        bind(case, page)
        pairs[case["id"]] = case, page
    return pairs


def run(k, row, origin, raw, prior, ask):
    from recover_holdout import prepare
    from replay_editor36 import review_summary
    from replay_repair37 import audit
    from semantic_receipts import validate

    def cached(query):
        for folder in ("Etapa-3.8/local", "Etapa-3.10-ter/local"):
            path = Path(folder)/(fingerprint(query)+".json")
            if path.exists():
                return read(path)
        return ask(query)

    base, plan, _ = prepare(k, row, origin, raw)
    edition = prior["edition"]
    reviews = audit(edition, prior["claims"], cached)
    checks = validate(base, edition, row, plan)
    summary = review_summary(edition, cached)
    if (reviews != prior["revisions"] or checks != prior["checks"] or checks["issues"]
            or json.loads(json.dumps(summary)) != prior["summary_review"] or summary["pending"]):
        raise ValueError(f"Changed baseline {k}")
    trace = []
    pairs = adjudication()
    for pos, (edit, record) in enumerate(zip(edition["edits"], reviews, strict=True)):
        if not record["pending"]:
            continue
        key = f'{k}-{record["page"]}'
        case, page = pairs[key]
        if (case["title"] != edit["title"] or case["draft"] != edit["body_md"]
                or case["evidence"] != [[j, c["quote"]] for j, c in enumerate(edit["citations"], 1)]
                or [text for _, text in case["claims"]] != record["losses"]):
            raise ValueError("Changed evidence")
        trial = deepcopy(edition)
        trial["edits"][pos].update(body_md=page["body"], reason="Independent review proposal")
        issues = validate(base, trial, row, plan)["issues"] if page["body"].strip() else ["no proposal"]
        trace.append(dict(page=record["page"], claims=page["claims"], issues=issues,
                          candidate=fingerprint(trial), automatic_approval=False))
        print(key, len(issues), flush=True)
    return dict(prior, adjudication=trace, previous=fingerprint(prior), automatic_approval=False)


if __name__ == "__main__":
    from replay_quater37 import main
    main(Path(sys.argv[1]), strategy=sys.modules[__name__])
