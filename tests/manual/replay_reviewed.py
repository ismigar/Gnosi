"""Replay the private post-trial editorial packet. This is not a blind benchmark."""
from pathlib import Path
import json
import sys

from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
from recover_holdout import prepare
from replay_holdout35 import ROOT, INPUTS
from semantic_receipts import evidence, validate
from semantic_retention import apply_reviews, verified_snapshot

BASE = Path("Etapa-3.5-bis/Resultats")
BASE_HASH = "33371dbb7dcd35a07e069ce0ef0be4f3d5013be0c72aed81789128660a31b4bc"
REVIEW_HASH = "373b88beab68bbb8b2b540673796f5e1a21cc341cf6a980740f6faa06b6f02e6"


def main(out):
    sys.addaudithook(offline)
    raw = {p.name: read(p) for p in ROOT.glob("*.raw")}
    rows = read(ROOT / "inputs.json")
    origins = {k: read(Path(r["origin"])) for k, r in rows.items()}
    manifest = {k: [r["sha256"], r["language"], origins[k]] for k, r in rows.items()}
    reviews = read(Path("Etapa-3.5-ter/review.json"))
    hashes = read(BASE / "freeze.json")
    if (fingerprint([manifest, raw]) != INPUTS or fingerprint(hashes) != BASE_HASH
            or fingerprint(reviews) != REVIEW_HASH or set(rows) != set(reviews)):
        raise ValueError("Changed inputs or editorial packet")
    results = {}
    with whole_page_trial():
        for k, row in rows.items():
            prior = read(BASE / (k+".json"))
            if fingerprint(prior) != hashes[k]:
                raise ValueError("Changed prior consolidation")
            base, plan, _ = prepare(k, row, origins[k], raw)
            spans = evidence(base)
            candidate, _ = apply_reviews(prior, reviews[k], spans)
            results[k] = verified_snapshot(
                prior, reviews[k], spans, candidate,
                lambda edition: validate(base, edition, row, plan),
            )
            print(k, len(prior["review_pages"]), "reviews resolved", flush=True)
    out.mkdir(mode=0o700)
    for k, result in results.items():
        (out / (k+".json")).write_text(json.dumps(result, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps({k: fingerprint(v) for k, v in results.items()}))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
