"""Synthetic cumulative ledger snapshots, no provider calls."""
from decimal import Decimal

import pytest

from backend.services.reading_trial_cost import comparable_savings, stage_cost


def reconcile(**changes):
    args = dict(schedule=[{"run": "B"}, {"run": "A"}], baseline="0.55", spent="0.75",
                held="0", cap="2", receipts={"B": dict(start="0.55", end="0.75", cost="0.20")})
    return stage_cost(**{**args, **changes})


def test_stage_charges_partial_work_and_excludes_prior_phase():
    assert reconcile() == {"B": Decimal("0.20")}
    assert reconcile(spent="2.55", receipts={
        "B": dict(start="0.55", end="0.75", cost="0.2"),
        "A": dict(start="0.75", end="2.55", cost="1.8")}) == {"B": Decimal("0.2"), "A": Decimal("1.8")}


@pytest.mark.parametrize("changes", [
    dict(spent="NaN"), dict(spent="0.76"), dict(held="0.01"), dict(cap="0.19"),
    dict(schedule=[{"run": "B"}, {"run": "B"}]),
    dict(receipts={"A": dict(start="0.55", end="0.75", cost="0.20")}),
    dict(receipts={"B": dict(start="0.56", end="0.75", cost="0.19")}),
    dict(receipts={"B": dict(start="0.55", end="0.75", cost="0.21")}),
])
def test_unreconciled_receipts_are_rejected(changes):
    with pytest.raises(ValueError):
        reconcile(**changes)


def test_partial_results_never_earn_savings():
    args = dict(approved={"x", "y"}, recovered_a={"x", "y"}, recovered_b={"x", "y"},
                passed_a=True, passed_b=True)
    assert comparable_savings(Decimal(5), Decimal(4), **args) == Decimal("0.2")
    for changes in (dict(passed_b=False), dict(passed_a=False), dict(recovered_b={"x"})):
        assert comparable_savings(Decimal(5), Decimal(1), **{**args, **changes}) is None
