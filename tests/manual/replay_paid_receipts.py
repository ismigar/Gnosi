"""From the private phase directory run with PYTHONPATH set to the repo and a NEW output path.

Only original sources, extraction receipts and paid responses enter generation.
The frozen outputs need separate editorial evaluation, even with no local issues.
"""
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_local_model import offline
from backend.services.reading_receipt_trial import run_receipts


def load(path):
    return json.loads(Path(path).read_bytes())


def inputs():
    rows = load("Etapa-3.2-ter/inputs.json")
    if set(rows) != {f"{arm}-{book}" for arm in "AB" for book in ("L02", "L07", "L08")}:
        raise ValueError("Incomplete batch")
    for case, row in rows.items():
        book = case[2:]
        other = rows[("A-" if case.startswith("B") else "B-") + book]
        if any(other[k] != row[k] for k in ("pdf", "sha256", "origin")):
            raise ValueError("Unpaired source")
        answers = [json.loads(load(f"Etapa-3.3/{prefix}{book}.raw")["text"]) for prefix in ("", "fix-")]
        path = Path(f"runs/B-{book}/independent-synthesis.json")
        yield case, dict(origin=load(row["origin"]), pdf=Path(row["pdf"]), digest=row["sha256"],
                         extraction=load(row["extraction"])["answer"], answers=answers,
                         alternate=load(other["extraction"])["answer"],
                         archived_summary=load(path)["answer"]["summary"] if path.exists() else "")


def main(out):
    sys.addaudithook(offline)
    out.mkdir(mode=0o700)
    hashes = {}
    batch = dict(inputs())
    fingerprint = canonical_hash({k: {a: b for a, b in d.items() if a != "pdf"} for k, d in batch.items()})
    if fingerprint != "35d9261b0e654d7d9f9ac1ae4b27969b96bcdc51c23d14926b2f0696a7a6ace0":
        raise ValueError("Source or paid receipt changed")
    for case, data in batch.items():
        result = run_receipts(**data)
        hashes[case] = canonical_hash(result)
        (out / f"{case}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(case, len(result["issues"]), "local issues")
    (out / "freeze.json").write_text(json.dumps(hashes))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
