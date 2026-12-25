from decimal import Decimal as D

import pytest

import hybrid317 as pilot


def test_new_labels_not_exposed_and_frozen(monkeypatch):
    cases = pilot.probes()
    assert len(cases) == 8
    assert all(set(c) == {"note", "quotes", "claims"} for c in cases)
    monkeypatch.setattr(pilot, "PROBES", tuple(reversed(pilot.PROBES)))
    with pytest.raises(ValueError):
        pilot.probes()


@pytest.mark.parametrize("pilot_cost,spent,held,reservation", [
    (".03001", ".04", "0", ".01"), (".01", ".28", "0", ".02001"),
    (".01", ".01", ".01", ".01"), (".02", ".01", "0", ".01"), ("NaN", ".01", "0", ".01"),
])
def test_no_expansion_on_bad_budget(tmp_path, pilot_cost, spent, held, reservation):
    with pytest.raises(ValueError):
        pilot.authorize(tmp_path, *map(D, (pilot_cost, spent, held, reservation)))


@pytest.mark.parametrize("passed,count", [(False, 36), (True, 35)])
def test_stop_even_with_forged_file(tmp_path, monkeypatch, passed, count):
    (tmp_path / "gate.json").write_text('{"passed":true}')
    monkeypatch.setattr(pilot, "evaluate", lambda *_: (dict(passed=passed, checks=[{}]*count), {}))
    with pytest.raises(ValueError):
        pilot.authorize(tmp_path, D(".01"), D(".01"), D(0), D(".01"))


def test_joint_review_requires_every_link_and_local_citation():
    from batch317 import corroborated, ordered, suffix

    packet = dict(body="Primer. Segon.", targets=["A", "B"], quotes=["Font"])
    good = dict(id=1, faithful=True, anchors=[1, 2], refs=[1, 1])
    assert corroborated(packet, good)
    for change in (dict(anchors=[1]), dict(anchors=[1, 3]), dict(refs=[1, True]),
                   dict(refs=[1, 0]), dict(refs=[1, 2]), dict(faithful=False)):
        assert not corroborated(packet, dict(good, **change))
    with pytest.raises(ValueError):
        ordered(dict(results=[good, good]), [packet, packet])
    assert suffix(packet, dict(text="Tercer.", ref=1)) == "Primer. Segon. Tercer."
    assert suffix(packet, dict(text="Tercer.", ref=0)) is None


def test_keyed_fallback_preserves_order_and_rejects_missing_ideas():
    from batch317 import unpack

    batch = [dict(targets=["A", "B"])]
    links = dict(t1=dict(sentence=2, source=1), t0=dict(sentence=1, source=3))
    reply = dict(n0=dict(faithful=True, links=links))
    assert list(unpack(batch, reply)) == [dict(id=1, faithful=True, anchors=[1, 2], refs=[3, 1])]
    del links["t0"]
    with pytest.raises(ValueError):
        list(unpack(batch, reply))
