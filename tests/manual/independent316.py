"""Read-only independent replay. Only text, linked source evidence and indices reach NLI."""
from pathlib import Path
import json
import sys

from backend.domains.llm_wiki.independent_semantics import LocalNLI, MODEL, TOKENIZER, audit_edition, sentences, verify
from backend.services.reading_local_model import offline
from contrast316 import fingerprint, originals, read

BATCH = "a4c8466b4d961377dc084eb5009d82c7c16dd6a9a14dcf52a042afd0758607a8"


def pilot(model):
    """Labels are used for scoring only, after inference on the 28 frozen checks."""
    from pilot316ter import enrich, frozen

    cases, labels = frozen()
    decisions = [dict(id=i, **verify(model, c["quotes"], text, sentences(c["note"])))
                 for c in enrich(cases) for i, text in c["claims"]]
    false_positive, missed = [], []
    for row, label in zip(decisions, labels, strict=True):
        if row["supported"] != (label == "present"):
            (false_positive if row["supported"] else missed).append(row["id"])
    return dict(decisions=decisions, false_positive=false_positive, missed=missed,
                passed=len(decisions) == 28 and not false_positive and not missed)


def run(root, weights, output):
    sys.addaudithook(offline)
    folder = root / "Verified"
    index = read(folder / "index.json")
    if fingerprint(index) != BATCH:
        raise ValueError("Changed benchmark")
    output.mkdir(exist_ok=False)
    model = LocalNLI(weights)
    controls = pilot(model)
    (output / "pilot.json").write_text(json.dumps(controls))
    results = {}
    for key, baseline, origin, _ in originals(root):
        packet = read(folder / (key + ".json"))
        edition = packet["edition"]
        plan = read(Path("Etapa-3.15/Plans") / (edition["plan_hash"] + ".json"))
        if (fingerprint(packet) != index["results"][key] or packet["before"] != fingerprint(baseline)
                or fingerprint(origin) != edition["origin_hash"] or fingerprint(plan) != edition["plan_hash"]
                or fingerprint(edition) != packet["checks"]["edition_hash"]):
            raise ValueError("Changed inputs")
        result = audit_edition(model, origin, plan["notes"], packet["checks"]["notes"],
                               edition["answer"], edition["findings"])
        results[key] = fingerprint(result)
        (output / (key + ".json")).write_text(json.dumps(result))
        print(key, len(model.cache), flush=True)
    if set(results) != set(index["results"]) or len(results) != 42:
        raise ValueError("Incomplete batch")
    (output / "index.json").write_text(json.dumps(dict(
        batch=BATCH, model=MODEL, tokenizer=TOKENIZER, results=results, pilot=fingerprint(controls),
        calibration_passed=controls["passed"], automatic_approval=False)))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
