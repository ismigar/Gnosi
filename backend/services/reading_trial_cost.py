"""Reconcile sequential paired reading receipts, including unfinished attempts."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation


def _amount(raw: str) -> Decimal:
    try:
        value = Decimal(raw)
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError("Invalid trial amount") from error
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid trial amount")
    return value


def stage_cost(schedule: Sequence[Mapping[str, object]], receipts: Mapping[str, Mapping[str, str]],
               *, baseline: str, spent: str, held: str, cap: str) -> dict[str, Decimal]:
    """Check a sequential prefix against the shared ledger. This never authorizes payment."""
    start, end, limit = map(_amount, (baseline, spent, cap))
    if _amount(held) or not limit or end < start or end - start > limit:
        raise ValueError("Unsettled or out-of-budget trial")
    ordered = [row["run"] for row in schedule]
    if (not all(isinstance(key, str) and key for key in ordered) or len(set(ordered)) != len(ordered)
            or set(receipts) != set(ordered[:len(receipts)])):
        raise ValueError("Expected one receipt per attempted run in schedule order")
    costs = {}
    cursor = start
    for run in ordered[:len(receipts)]:
        receipt = receipts[str(run)]
        before, after, charge = (_amount(receipt[k]) for k in ("start", "end", "cost"))
        if cursor != before or after - before != charge:
            raise ValueError("Non-contiguous or inconsistent trial cost")
        cursor = after
        costs[str(run)] = charge
    if cursor != end:
        raise ValueError("Missing or unattributed trial spend")
    return costs


def comparable_savings(before: Decimal, after: Decimal, *, approved: set[str],
                       recovered_a: set[str], recovered_b: set[str], passed_a: bool,
                       passed_b: bool) -> Decimal | None:
    """Compare equal reference denominators after the caller validates both final readings."""
    if not before.is_finite() or not after.is_finite() or before < 0 or after < 0:
        raise ValueError("Invalid paired cost")
    if (passed_a is not True or passed_b is not True or not approved or not before
            or recovered_a != approved or recovered_b != approved):
        return None
    return (before - after) / before
