"""Blind offline replay from the phase directory. No answer key or publication.

Pass a fresh output directory and either --model with the local MLX directory
for first capture, or --freeze with the trusted private capture manifest.
"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import read, fingerprint
import recover_holdout
import replay_contrasts
import replay_holdout35
from replay_local_editor import local, run

ROOT = Path("Etapa-3.6")
CASES = {f"L{i}" for i in range(21, 29)}
INPUTS = "1be91748801da746c90b0f229d67099d1800dc65438597eafbccb5698ebaa57e"


def sources():
    path = ROOT / "inputs.json"
    if sha256(path.read_bytes()).hexdigest() != INPUTS:
        raise ValueError("Changed source list")
    rows = read(path)
    raw = {p.name: read(p) for p in ROOT.glob("*.raw")}
    if rows.keys() != CASES or any(k + ".raw" not in raw for k in CASES):
        raise ValueError("Incomplete trial")
    origins = {k: read(Path(row["origin"])) for k, row in rows.items()}
    if fingerprint(origins) != "631e9dd808801bb9d6fd0d612772a7812f3e56d93ff2deda2537756c959a4a3e":
        raise ValueError("Changed source text")
    for row in rows.values():
        if sha256(Path(row["pdf"]).read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Changed PDF")
    return rows, origins, raw


def replay(case, row, origin, raw, ask):
    initial = replay_holdout35.reproduce(case, row, origin, raw)
    result = dict(initial=initial)
    with whole_page_trial():
        try:
            recovered = recover_holdout.recover(case, row, origin, raw, initial)
            result["recovered"] = recovered
            if recovered["checks"]["issues"]:
                return dict(result, blocked=recovered["checks"]["issues"])
            extended = replay_contrasts.recover(case, row, origin, raw, recovered)
            result["extended"] = extended
            result["final"] = run(case, row, origin, raw, extended, ask)
        except ValueError as exc:
            result["blocked"] = [str(exc)]
    return result


@contextmanager
def reviewer(model):
    cache = ROOT / "local"
    if model is not None:
        with local(model, cache) as ask:
            yield ask
    else:
        from local_editor import controls

        def saved(messages):
            return read(cache / (fingerprint(messages) + ".json"))

        controls(saved)
        yield saved


def main(out, model=None, freeze=None):
    sys.addaudithook(offline)
    rows, origins, raw = sources()
    expected = read(freeze) if freeze else None
    manifest = dict(inputs=fingerprint([origins, raw]), results={})
    if model is None and (not expected or manifest["inputs"] != expected["inputs"]):
        raise ValueError("Missing or altered capture")
    out.mkdir(mode=0o700)
    with (reviewer(model) as ask, patch.object(replay_holdout35, "ROOT", ROOT),
          patch.object(recover_holdout, "ROOT", ROOT)):
        for case, row in rows.items():
            value = replay(case, row, origins[case], raw, ask)
            print(case, value.get("blocked", [])[:1], value.get("final", {}).get("review_pages"), flush=True)
            manifest["results"][case] = fingerprint(value)
            (out / (case + ".json")).write_text(json.dumps(value, ensure_ascii=False))
    if expected is not None and manifest != expected:
        raise ValueError("Changed trial outcomes")
    (out / "freeze.json").write_text(json.dumps(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model", type=Path)
    mode.add_argument("--freeze", type=Path)
    main(**vars(parser.parse_args()))
