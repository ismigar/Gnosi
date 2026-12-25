"""Reproduce the eight blind trials from private receipts, including failed readings.

Run from the private phase root with the checkout and tests/manual on PYTHONPATH.
The raw replies, PDFs and reference answers must stay outside the repository.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.parallel_contrast import bilingual_trial
from backend.services.reading_local_model import offline
from backend.services.reading_local_trial import _decode, _groups
from backend.services.reading_receipt_recovery import reconcile
from calibrate_semantic_review import calibrate, fingerprint, read
from quater_replay import consolidate
from quater_selection import options
from replay_unseen_reading import drafts, passages_for, run
from semantic_receipts import cycle, evidence, validate

ROOT = Path("Etapa-3.5")
INPUTS = "0beecc10a88e5dca988b60ecaaa177ad4055871b53477d8925b4a1d45e999656"
EXPECTED = "0063fdfe258d3799656068e08f57142240f3178728c28435764d41c120cb78ab"


def reproduce(case, row, origin, receipts):
    if sha256(Path(row["pdf"]).read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("Changed source PDF")
    try:
        base = run(case, row, origin, receipts, recover=True)
    except ValueError as exc:
        return {"blocked": str(exc)}
    if base["issues"]:
        return {"issues": base["issues"], "base": fingerprint(base)}
    extraction, answers = drafts(case, origin, receipts)
    if origin != base["source"]:
        corrected, aligned = reconcile(origin, Path(row["pdf"]), row["sha256"], answers)
        if corrected != base["source"]:
            raise ValueError("Source changed during recovery")
        extraction = passages_for(corrected, aligned)
    plan = _groups(base["source"], extraction)[0]
    raw = {}

    def invoke(tag):
        def saved(prompt, specification):
            name = f"{tag}-{case}"
            record = receipts[name + ".raw"]
            cached = read(ROOT / (name + ".json"))
            reply = _decode(record["text"])
            if (fingerprint([record["model"], prompt, specification]) != cached["fp"]
                    or reply != cached["answer"]):
                raise ValueError("Request or response changed")
            raw[name] = reply
            return reply
        return saved

    # Calibration consumes the serialized audit, whose page keys are strings.
    result = json.loads(json.dumps(cycle(base, plan, row, invoke)))
    sources = [(tag, item, kind) for tag, reply in raw.items() if tag.endswith("-"+case)
               for kind in ("issues", "changes") for item in reply.get(kind, [])]
    if base["source"] == origin:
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
    def full(edition):
        return validate(base, edition, row, plan)

    def probe(edition):
        try:
            return full(edition)["issues"]
        except ValueError as exc:
            return [str(exc)]

    with bilingual_trial(h["text"] for h in base["running_heads"]):
        revised = consolidate(result, alerts, candidates, probe, full)
    return {"pending": revised["pending"], "edition": fingerprint(revised)}


def main():
    sys.addaudithook(offline)
    receipts = {p.name: read(p) for p in ROOT.glob("*.raw")}
    rows = read(ROOT / "inputs.json")
    origins = {k: read(Path(row["origin"])) for k, row in rows.items()}
    manifest = {k: [row["sha256"], row["language"], origins[k]] for k, row in rows.items()}
    if len(rows) != 8 or fingerprint([manifest, receipts]) != INPUTS:
        raise ValueError("Changed holdout inputs")
    results = {}
    for case, row in rows.items():
        results[case] = reproduce(case, row, origins[case], receipts)
        print(case, results[case], flush=True)
    if fingerprint(results) != EXPECTED:
        raise ValueError("Holdout outcomes changed")


if __name__ == "__main__":
    main()
