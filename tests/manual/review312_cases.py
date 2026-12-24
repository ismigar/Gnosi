from decimal import Decimal

import pytest
from pilot313 import ORDER, QUALITY, VERSIONS, assess
from replay312 import bind


def test_binding():
    case = dict(id="x", claims=[[1, "claim"]], evidence=[[1, "quote"]])
    claim = dict(id=1, verdict="missing", why="details", refs=[1])
    page = dict(id="x", body="draft", claims=[claim])
    bind(case, page)
    for wrong in [dict(id="y"), dict(claims=[]), dict(claims=[claim, claim]),
                  *(dict(claims=[dict(claim, **change)]) for change in
                    [dict(id=2), dict(refs=[True]), dict(refs=[2]), dict(refs=[]), dict(verdict="ok")])]:
        with pytest.raises(ValueError):
            bind(case, dict(page, **wrong))


def test_sequential_trial():
    plan = {key: dict(run=key, revision=VERSIONS[key[0]], source_digest=key[2:],
                      recovered=[key[2:]+"A", key[2:]+"B"]) for key in ORDER}
    good = [dict(p, pending=[], issues=[], cost=Decimal(".30"), **dict.fromkeys(QUALITY, True))
            for p in plan.values()]

    def verdict(rows, price=".20", held="0"):
        return assess(plan, rows, Decimal(price), Decimal(held))

    assert verdict(good) == "complete"
    assert verdict(good[:1]) == "partial"
    assert verdict(good, ".201") == verdict(good[:1], held=".01") == "stop"
    assert verdict(good[::-1]) == verdict([]) == "stop"
    for change in [dict(cost=Decimal("NaN")), dict(cost=Decimal("-1")), dict(recovered=[]),
                   dict(revision="old"), dict(source_digest="other"), dict(pending=["audit"]),
                   dict(issues=["risk"]), *({k: False} for k in QUALITY)]:
        assert verdict([dict(good[0], **change), *good[1:]]) == "stop"

    class Unreadable(dict):
        def get(self, *args):
            raise AssertionError("Read past a failed arm")

    assert verdict([dict(good[0], run="wrong"), Unreadable()]) == "stop"
