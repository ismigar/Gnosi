from decimal import Decimal
import pytest

from pilot316 import score


def check(**changes):
    rows = [dict(id=i, verdict=v, ref=1, anchor=a, reason="Contrast")
            for i, (v, a) in enumerate([("missing", ""), ("contradiction", "error"),
                                       ("present", "bé"), ("uncertain", "")], 1)]
    body = dict(note="error bé", quotes=["original"], claims=list(enumerate("abcd", 1)))
    cost = Decimal(changes.pop("cost", ".05"))
    held = Decimal(changes.pop("held", "0"))
    i = changes.pop("pos", 0)
    rows[i].update(changes)
    return score([body], ["missing", "critical", "present", "unsupported"],
                 dict(results=rows), cost, held)["passed"]


def test_settled_pilot():
    assert check()


@pytest.mark.parametrize("change", [
    dict(cost=".051"), dict(held=".001"), dict(cost="NaN"), dict(cost="0"), dict(id=True), dict(ref=2),
    dict(verdict="present", anchor="bé"), dict(pos=1, verdict="uncertain"), dict(pos=2, verdict="missing"),
    dict(pos=3, verdict="present", anchor="bé"), dict(pos=2, anchor="absent"), dict(pos=2, anchor=""),
    dict(pos=1, id=1), dict(reason=""),
])
def test_no_expansion_on_bad_control(change):
    assert not check(**change)
