"""Offline-only Damasio protocol. No network, job queue or spending authority."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_comparison import prepare

BANK = "472e9fd026d9bf7589d137bf88480168222f83bd25db0de3850987e03bda53e9"
ORDER = ("B-L06", "A-L06")
REFERENCES = {"L06A", "L06B"}
QUALITY = (
    "automatic",
    "complete",
    "citations_resolved",
    "annotations_active",
    "no_severe_errors",
    "no_redundancy",
    "summary_verified",
    "independent_review",
)


def freeze(root: Path, baseline: str, candidate: str) -> dict:
    """Bind the baseline and integrated candidate to the same blind input."""
    if (
        not baseline.startswith("575c7c242")
        or baseline == candidate
        or not all(re.fullmatch("[0-9a-f]{40}", value) for value in (baseline, candidate))
    ):
        raise ValueError("Invalid version pair")
    bank = (root / "Banc-validat.json").read_bytes()
    rows, sources = prepare(bank, BANK)
    pair = [r for r in rows if r["source"] == "L06"]
    source = json.loads((root / "Etapa-3.1/Fonts/L06.json").read_bytes())
    if (
        tuple(r["run"] for r in pair) != ORDER
        or source != sources["L06"]
        or any(canonical_hash(source) != r["digest"] for r in pair)
    ):
        raise ValueError("Changed Damasio source or order")
    forecasts = {}
    for key in ORDER:
        estimate = json.loads((root / f"Etapa-3.10/Previsio-{key[0]}.json").read_bytes())[key]
        if (
            estimate["priced"] is not True
            or type(estimate["planned_calls"]) is not int
            or estimate["planned_calls"] < 1
            or any(
                not Decimal(str(estimate[f])).is_finite() or Decimal(str(estimate[f])) <= 0
                for f in ("cost_usd", "cost_with_repairs_usd")
            )
        ):
            raise ValueError("Unpriced comparison")
        forecasts[key] = estimate
    return dict(
        dispatch=False,
        authorized_usd=0,
        versions={"A-L06": baseline, "B-L06": candidate},
        order=list(ORDER),
        source_digest=canonical_hash(source),
        bank_sha256=sha256(bank).hexdigest(),
        forecasts=forecasts,
        quality=list(QUALITY),
        required_references=sorted(REFERENCES),
    )


def assess(protocol: dict, receipts: list[dict]) -> str:
    """Reject missing, out-of-order or unapproved arms before considering another."""
    if len(receipts) > len(ORDER):
        return "stop"
    for key, receipt in zip(ORDER, receipts):
        if (
            receipt.get("run") != key
            or receipt.get("revision") != protocol["versions"][key]
            or receipt.get("source_digest") != protocol["source_digest"]
            or receipt.get("pending") != []
            or receipt.get("issues") != []
            or any(receipt.get(field) is not True for field in QUALITY)
            or receipt.get("recovered") != sorted(REFERENCES)
        ):
            return "stop"
    return "complete" if len(receipts) == len(ORDER) else "awaiting_authorization"


def review_in_order(protocol: dict, results) -> str:
    """Consume only as far as the first failure. Results are supplied offline."""
    checked = []
    for receipt in results:
        checked.append(receipt)
        if assess(protocol, checked) == "stop":
            return "stop"
    return assess(protocol, checked)
