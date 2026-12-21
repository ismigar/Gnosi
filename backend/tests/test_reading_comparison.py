"""Synthetic source fixtures only."""
from decimal import Decimal
import hashlib
import json

import pytest

from backend.services.reading_comparison import check_balance, prepare


def bank():
    return dict(books=[dict(code=code, pages={"10": "Later.", "9": "Earlier."},
                            expected=[dict(id=code+"A", status="validated_by_codex",
                                           page=9, anchor="Earlier", idea="SECRET")])
                       for code in ("L01", "L02")],
                pilot=[f"Books & thoughts <{i}>." for i in range(25)])


def freeze(value):
    data = json.dumps(value).encode()
    return data, hashlib.sha256(data).hexdigest()


def test_blind_sources_and_paired_insertions():
    data, digest = freeze(bank())
    runs, sources = prepare(data, digest)
    assert "SECRET" not in repr((runs, sources))
    assert [r["arm"] for r in runs[:4]] == list("ABBA")
    assert sources["L01"]["segments"][0]["text"] == "Earlier."
    assert len({r["digest"] for r in runs if r["source"] == "short"}) == 1
    assert [r["run"] for r in runs if r["pilot"]] == ["B-pilot"]
    assert {r["parent"] for r in runs[-4:]} == {"A-short", "B-short"}
    texts = {k: [s["text"] for s in v["segments"]] for k, v in sources.items()}
    assert texts["first"][1:] == texts["short"] == texts["last"][:-1] == bank()["pilot"][:-1]
    with pytest.raises(ValueError):
        prepare(data+b" ", digest)


@pytest.mark.parametrize("changes", [dict(status="pending"), dict(page=10), dict(id="L01A")])
def test_unreviewed_or_unbound(changes):
    b = bank()
    b["books"][1]["expected"][0].update(changes)
    with pytest.raises(ValueError):
        prepare(*freeze(b))


def test_budget_bound_before_dispatch():
    row = dict(id="same", limit_usd=16, spent_usd="15.70", reserved_usd=0, remaining_usd=".30")
    options = dict(budget_id="same", cap=Decimal("16"), planned=Decimal(".30"))
    check_balance(row, **options)
    for change in (dict(id="new"), dict(limit_usd=17), dict(reserved_usd=.01),
                   dict(spent_usd=15.71), dict(remaining_usd=.29), dict(spent_usd="NaN")):
        with pytest.raises(ValueError):
            check_balance({**row, **change}, **options)
