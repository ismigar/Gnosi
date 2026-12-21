"""Replay a private six-sample regression run without a model or network.

From the directory containing Banc-validat.json and the original source paths,
set PYTHONPATH to the checkout and run this file with RUN_DIR MODEL_REVISION.
Run once per model. The same bank and input manifest must be used for both.
Only counts and decision statuses are printed. Exit zero means exact replay,
not editorial approval. Keep the manifests, PDFs and model outputs private.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_local_model import offline
from backend.services.reading_local_score import score
from backend.services.reading_local_trial import run_trial

BANK_SHA256 = "472e9fd026d9bf7589d137bf88480168222f83bd25db0de3850987e03bda53e9"
INPUT_HASH = "3d90e604b171b4222dfade2ee1c9c1919491d2f0807eabb86e01fb743757e612"
CASES = {f"{arm}-{book}" for arm in "AB" for book in ("L02", "L07", "L08")}


def load(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_bytes())


def replay(folder: Path, revision: str) -> None:
    rows = load(folder / "inputs.json")
    frozen = load(folder / "freeze.json")
    if set(rows) != CASES or set(frozen) != CASES:
        raise ValueError("Expected both arms of all three samples")

    def ask(prompt, data):
        key = canonical_hash([revision, prompt, data])
        return (folder / "cache" / key).read_text(encoding="utf-8")

    inputs = {case: [row["sha256"], load(row["origin"]), load(row["extraction"])["answer"]]
              for case, row in rows.items()}
    if canonical_hash(inputs) != INPUT_HASH:
        raise ValueError("Source, PDF digest or extraction changed")
    results = {}
    for case, row in rows.items():
        digest, origin, extraction = inputs[case]
        result = run_trial(origin, Path(row["pdf"]), digest, extraction, ask)
        if canonical_hash(result) != frozen[case] or result != load(folder / f"{case}.json"):
            raise ValueError(f"{case}: reading differs from frozen output")
        results[case] = result

    bank = Path("Banc-validat.json").read_bytes()
    if hashlib.sha256(bank).hexdigest() != BANK_SHA256:
        raise ValueError("Reference bank changed")
    refs = {book["code"]: book["expected"] for book in json.loads(bank)["books"]}
    for case, result in results.items():
        reference = refs[case[2:]]
        saved = load(folder / f"{case}-diagnostic.json")
        decisions = saved["decisions"]
        verdicts = {ref["idea"]: row["verdict"] for ref, row in zip(reference, decisions, strict=True)}

        def judge(prompt, data, answers=verdicts):
            return json.dumps(answers[data["idea"]])

        checked = score(result, frozen[case], reference, judge)
        if checked != saved:
            raise ValueError(f"{case}: decision differs from recorded diagnostic")
        reviews = result["reviews"]
        print(case, sum(r["note"] is not None for r in reviews), "/", len(reviews),
              "checks", bool(result.get("checks")), "issues", len(result["issues"]),
              "passed", checked["passed"], [d["status"] for d in checked["decisions"]])


if __name__ == "__main__":
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("revision")
    args = parser.parse_args()
    replay(args.folder, args.revision)
