"""Offline-only inspection of the sequential trial. Never authorizes dispatch."""
from decimal import Decimal
import json
from pathlib import Path

from pilot310 import BANK, QUALITY, canonical_hash, prepare

ORDER = ("B-L06", "A-L06", "B-L12", "A-L12", "A-L11", "B-L11")
VERSIONS = {
    "A": "575c7c2421737442b2c22b66d0a953be9dc1750c",
    "B": "bd99eecfebb8fccb5b38a6d0e73845da52361b54",
}
LIMIT = Decimal("2")


def freeze(root: Path):
    rows, sources = prepare((root / "Banc-validat.json").read_bytes(), BANK)
    result = {}
    for key in ORDER:
        code = key[2:]
        source = json.loads((root / f"Etapa-3.1/Fonts/{code}.json").read_bytes())
        row, = (r for r in rows if r["run"] == key)
        if source != sources[code] or canonical_hash(source) != row["digest"]:
            raise ValueError("Source mismatch")
        result[key] = dict(run=key, revision=VERSIONS[key[0]], source_digest=row["digest"],
                           recovered=[code + "A", code + "B"])
    return result


def assess(protocol, receipts, review_cost, held):
    """Check settled costs in USD, including the preceding editorial review."""
    if (not receipts or len(receipts) > len(ORDER)
            or not isinstance(held, Decimal) or not held.is_zero()):
        return "stop"
    if (not isinstance(review_cost, Decimal) or not review_cost.is_finite()
            or not 0 < review_cost < LIMIT):
        return "stop"
    total = review_cost
    for key, record in zip(ORDER, receipts):
        cost = record.get("cost")
        if not isinstance(cost, Decimal) or not cost.is_finite() or not 0 < cost <= LIMIT - total:
            return "stop"
        total += cost
        expected = protocol[key]
        if (any(record.get(k) != expected[k] for k in ("run", "revision", "source_digest", "recovered"))
                or record.get("pending") != [] or record.get("issues") != []
                or any(record.get(field) is not True for field in QUALITY)):
            return "stop"
    if len(receipts) == len(ORDER):
        return "complete"
    return "partial" if total < LIMIT else "stop"
