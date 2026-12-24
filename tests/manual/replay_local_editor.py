"""Run in the offline replay directory. Private model directory needs model/ and venv/."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services import reading_local_model
from calibrate_semantic_review import read, fingerprint
from local_editor import controls, review
from recover_holdout import prepare
from replay_holdout35 import ROOT, INPUTS
from semantic_receipts import evidence, validate, apply

START = "c6507e5008a1dbe496310a1e7b91e3ea258735dc463a73df6b7dd3c35f04aeb1"


@contextmanager
def local(directory, cache):
    cache.mkdir(mode=0o700, exist_ok=True)
    command = [directory / "venv/bin/python", reading_local_model.__file__, directory / "model"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as worker:
        def ask(messages):
            path = cache / (fingerprint(messages) + ".json")
            if not path.exists():
                print(json.dumps(messages), file=worker.stdin, flush=True)
                reply = json.loads(worker.stdout.readline())
                path.write_text(json.dumps(reply))
            return read(path)

        try:
            controls(ask)
            yield ask
        finally:
            worker.stdin.close()


def run(case, row, origin, raw, prior, ask):
    base, plan, _ = prepare(case, row, origin, raw)
    archive = json.loads(raw.get(f"check1-{case}.raw", {"text": "{}"})["text"])

    def revise(edition, page, body, ids):
        return apply(base, edition, [dict(page=page, body=body, ids=ids)], [page])

    return review(prior, evidence(base), archive, ask, revise, lambda e: validate(base, e, row, plan))


def main(start, directory, cache, out):
    sys.addaudithook(reading_local_model.offline)
    raw = {p.name: read(p) for p in ROOT.glob("*.raw")}
    rows = read(ROOT / "inputs.json")
    origins = {k: read(Path(r["origin"])) for k, r in rows.items()}
    manifest = {k: [r["sha256"], r["language"], origins[k]] for k, r in rows.items()}
    hashes = read(start / "freeze.json")
    if fingerprint([manifest, raw]) != INPUTS or fingerprint(hashes) != START:
        raise ValueError("Inputs changed")
    out.mkdir(mode=0o700)
    results = {}
    with local(directory, cache) as ask, whole_page_trial():
        for k, row in rows.items():
            prior = read(start / (k + ".json"))
            if fingerprint(prior) != hashes[k]:
                raise ValueError("Baseline changed")
            value = run(k, row, origins[k], raw, prior, ask)
            print(k, len(value["decisions"]), value["review_pages"], flush=True)
            results[k] = fingerprint(value)
            (out / (k + ".json")).write_text(json.dumps(value, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
