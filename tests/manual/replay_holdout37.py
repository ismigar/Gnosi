"""Private 3.7 trial. Freeze the first run, reproduce it from saved replies only."""

import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
import coverage_review
from local_editor import controls
from replay_editor36 import run as edit
from replay_local_editor import local
from replay_recovery36 import recover
from replay_unseen_reading import run as consolidate

ROOT = Path("Etapa-3.7")
CASES = tuple(f"L{i}" for i in range(29, 41))
INPUTS = "4b6fdd10e7023e70a3f5c0c5b7aacaa39e5e6af4277e7a4d169a27a9f8558c66"
ORIGINS = "ba219f0c5077c00e50dff625f965c661cf53066a72016bec5c4ef5e214dce782"


def sources(cases):
    path = ROOT / "inputs.json"
    if sha256(path.read_bytes()).hexdigest() != INPUTS:
        raise ValueError("Changed inputs")
    rows = read(path)
    origins = {k: read(Path(row["origin"])) for k, row in rows.items()}
    if fingerprint(origins) != ORIGINS or set(rows) != set(CASES):
        raise ValueError("Changed passages")
    raw = {}
    for k in cases:
        row = rows[k]
        if sha256(Path(row["pdf"]).read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Changed PDF")
        receipt = read(ROOT / (k + ".raw"))
        if receipt["model"] != "gpt-5.6-luna" or not receipt["text"].strip():
            raise ValueError("Invalid receipt")
        raw[k + ".raw"] = receipt
    return rows, origins, raw


def trial(k, row, origin, raw, ask):
    result = {}
    try:
        initial = consolidate(k, row, origin, raw, recover=True)
        result["initial"] = dict(issues=initial["issues"], digest=fingerprint(initial))
    except ValueError as exc:
        result["initial"] = dict(blocked=str(exc))
    stage = "recovery"
    try:
        with whole_page_trial():
            prior = recover(k, row, origin, raw, fingerprint(result["initial"]), ask)
            result["recovery"] = prior
            stage = "editorial"
            final = edit(k, row, origin, raw, prior, ask)
            result["final"] = final
    except ValueError as exc:
        result.update(blocked=str(exc), stage=stage)
    return result


def eligible(result):
    final = result.get("final")
    if not final or "blocked" in result:
        return False
    return (
        not final["review_pages"]
        and not final["summary_requires_review"]
        and not final["checks"]["issues"]
        and len(final["edition"]["edits"]) == 4
        and final["automatic_approval"] is False
    )


def main(out, model=None, freeze=None, pilot=False):
    sys.addaudithook(offline)
    cases = CASES[:4] if pilot else CASES
    rows, origins, raw = sources(cases)
    manifest = dict(inputs=fingerprint([origins, raw]), results={})
    expected = read(freeze) if freeze else None
    if model is None and (not expected or manifest["inputs"] != expected["inputs"]):
        raise ValueError("Missing or altered capture")
    cache = ROOT / "local"

    def saved(query):
        return read(cache / (fingerprint(query) + ".json"))

    out.mkdir(mode=0o700)
    with local(model, cache) if model else nullcontext(saved) as ask:
        controls(ask)
        coverage_review.controls(ask)
        for k in cases:
            result = trial(k, rows[k], origins[k], raw, ask)
            manifest["results"][k] = fingerprint(result)
            (out / (k + ".json")).write_text(json.dumps(result, ensure_ascii=False))
            print(k, eligible(result), result.get("blocked", "")[:76], flush=True)
    if expected is not None and manifest != expected:
        raise ValueError("Changed trial results")
    (out / "freeze.json").write_text(json.dumps(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pilot", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model", type=Path)
    mode.add_argument("--freeze", type=Path)
    main(**vars(parser.parse_args()))
