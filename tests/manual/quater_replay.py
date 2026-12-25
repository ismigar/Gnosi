"""Reconstruct the last autonomous edition from paid replies, without editorial selections."""
import json
from pathlib import Path
import sys

from calibrate_semantic_review import fingerprint, read


def receipts():
    records = {p.stem: read(p) for p in Path("Etapa-3.4-ter").glob("*.raw")}
    if fingerprint(records) != "fa810cda1936295a3014d04877654efe6b99e74774c2fcd65cf536ae5691c8ab":
        raise ValueError("Archived response changed")
    return {tag: json.loads(item["text"]) for tag, item in records.items()}


def reconstruct(out):
    from backend.services.reading_local_model import offline
    from semantic_receipts import cycle, samples

    sys.addaudithook(offline)
    raw = receipts()
    out.mkdir(mode=0o700)
    hashes = {}
    for case, row, base, plan in samples():
        def invoke(tag, case=case):
            return lambda *_: raw[f"{tag}-{case}"]
        result = cycle(base, plan, row, invoke)
        hashes[case] = fingerprint(result)
        (out / f"{case}.json").write_text(json.dumps(result, ensure_ascii=False))
    if fingerprint(hashes) != "3ca7cd15600fed7fed6a51a9a26ca102cb1704ac397b7c5b388392fd67f1c444":
        raise ValueError("Unexpected baseline")
    (out / "freeze.json").write_text(json.dumps(hashes))





def cases():
    from calibrate_semantic_review import calibrate
    from quater_selection import options
    from semantic_receipts import evidence
    from replay_unseen_reading import RECEIPTS, ROOT, drafts, inputs
    primary = {p.name: read(p) for p in ROOT.glob("*.raw")}
    if fingerprint(primary) != RECEIPTS:
        raise ValueError("Changed original drafts")
    originals = {k: origin for k, _, origin in inputs()}
    raw = receipts()
    hashes = read(Path("baseline/freeze.json"))
    if fingerprint(hashes) != "3ca7cd15600fed7fed6a51a9a26ca102cb1704ac397b7c5b388392fd67f1c444":
        raise ValueError("Changed baseline")
    for case, digest in hashes.items():
        result = read(Path(f"baseline/{case}.json"))
        if fingerprint(result) != digest:
            raise ValueError("Changed edition")
        base = read(Path(f"Etapa-3.4-bis/Resultats/{case}.json"))
        sources = [(tag, item, kind) for tag, reply in raw.items() if tag.endswith("-"+case)
                   for kind in ("issues", "changes") for item in reply.get(kind, [])]
        if base["source"] == originals[case]:
            _, answers = drafts(case, originals[case], primary)
            sources.extend((f"primary-{i}-{case}", item, "changes")
                           for i, answer in enumerate(answers) for item in answer["notes"])
        variants = {}
        initial = {e["pages"][0]: e["body_md"] for e in base["edition"]["edits"]}
        for tag, item, kind in sources:
            if kind == "changes" and not tag.startswith("primary-"):
                page = item["page"]
                variants.setdefault(page, []).append(item["body"])
                if tag.startswith("patch-") and page not in result["history"][0]["rejected"]:
                    initial[page] = item["body"]
        alerts = calibrate(base, result, variants, initial)["review"]
        candidates = {}
        for alert in alerts:
            p = alert["page"]
            edit, = [e for e in result["edition"]["edits"] if e["pages"] == [p]]
            candidates[p] = list(options(edit, alert, sources, evidence(base)))
        yield case, result, alerts, candidates


def consolidate(result, alerts, candidates, check, final):
    """Keep the highest ranked supported candidate for each issue and revalidate the whole."""
    from copy import deepcopy

    from semantic_retention import retention_issues

    edition = deepcopy(result["edition"])
    if "decisions" in result and retention_issues(result, edition):
        raise ValueError("Stale reviewed edition")
    audit = []
    for alert in alerts:
        page = alert["page"]
        pos, = [i for i, e in enumerate(edition["edits"]) if e["pages"] == [page]]
        record = dict(alert=alert, rejected=[], accepted=None)
        for edit, trace in candidates[page]:
            if edit["pages"] != [page] or edit["replaces"] != edition["edits"][pos]["replaces"]:
                raise ValueError("Broken draft lineage")
            trial = deepcopy(edition)
            trial["edits"][pos] = edit
            issues = retention_issues(result, trial) or check(trial)
            if issues:
                record["rejected"].append(dict(tag=trace["tag"], issues=issues))
                continue
            edition = trial
            record["accepted"] = trace
            break
        audit.append(record)
    checks = final(edition)
    if checks["issues"]:
        raise ValueError("Failed complete revalidation")
    output = dict(edition=edition, checks=checks, audit=audit, previous=fingerprint(result),
                pending=[r["alert"]["page"] for r in audit if not r["accepted"]],
                automatic_approval=False)
    if "decisions" in result:
        output["decisions"] = deepcopy(result["decisions"])
    return output


def select(out):
    from backend.domains.llm_wiki.parallel_contrast import bilingual_trial
    from backend.services.reading_local_model import offline
    from semantic_receipts import samples, validate

    sys.addaudithook(offline)
    out.mkdir(mode=0o700)
    hashes = {}
    for batch, sample in zip(cases(), samples(), strict=True):
        case, result, alerts, candidates = batch
        key, row, base, plan = sample
        if key != case or result["checks"]["issues"]:
            raise ValueError("Invalid trial order or starting edition")

        def full(edition):
            return validate(base, edition, row, plan)

        def probe(edition):
            try:
                return full(edition)["issues"]
            except ValueError as exc:
                return [str(exc)]

        with bilingual_trial(h["text"] for h in base["running_heads"]):
            revised = consolidate(result, alerts, candidates, probe, full)
        hashes[case] = fingerprint(revised)
        (out / f"{case}.json").write_text(json.dumps(revised, ensure_ascii=False, indent=1))
        print(case, revised["pending"], flush=True)
    (out / "freeze.json").write_text(json.dumps(hashes))


if __name__ == "__main__":
    if sys.argv[1:] == ["--baseline"]:
        reconstruct(Path("baseline"))
    else:
        select(Path(sys.argv[1]))
