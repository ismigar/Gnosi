import pytest
from pilot310 import ORDER, QUALITY, assess, review_in_order

P = dict(versions=dict(zip(ORDER, ["new", "base"])), source_digest="source")


def receipt(key):
    return dict(
        run=key,
        revision=P["versions"][key],
        source_digest="source",
        recovered=["L06A", "L06B"],
        issues=[],
        pending=[],
        **dict.fromkeys(QUALITY, True),
    )


@pytest.mark.parametrize(
    "bad",
    [
        dict(recovered=["L06A"]),
        dict(issues=["broken quote"]),
        dict(pending=[1]),
        dict(revision="old"),
        dict(source_digest="other"),
        dict(independent_review=False),
        dict(automatic=False),
        dict(summary_verified=1),
    ],
)
def test_bad_first_result_does_not_consume_second(bad):
    def results():
        yield {**receipt(ORDER[0]), **bad}
        pytest.fail("Second arm consumed after failed control")

    assert review_in_order(P, results()) == "stop"


def test_no_implicit_authorization_and_no_unpaired_success():
    first, last = map(receipt, ORDER)
    assert assess(P, []) == assess(P, [first]) == "awaiting_authorization"
    assert assess(P, [last]) == assess(P, [first, first]) == "stop"
    assert review_in_order(P, [first, last]) == "complete"
    assert review_in_order(P, [first, dict(last, pending=[2])]) == "stop"


@pytest.mark.parametrize("count", [-1, 0, True, 1.5])
def test_unusable_forecast_never_freezes(tmp_path, monkeypatch, count):
    import json
    import pilot310
    import hashlib

    (tmp_path / "Banc-validat.json").write_bytes(b"{}")
    monkeypatch.setattr(pilot310, "BANK", hashlib.sha256(b"{}").hexdigest())
    source = tmp_path / "Etapa-3.1/Fonts"
    source.mkdir(parents=True)
    (source / "L06.json").write_text("{}")
    rows = [dict(source="L06", run=k, digest=pilot310.canonical_hash({})) for k in ORDER]
    monkeypatch.setattr(pilot310, "prepare", lambda *_: (rows, {"L06": {}}))
    dest = tmp_path / "Etapa-3.10"
    dest.mkdir()
    for arm in "BA":
        (dest / f"Previsio-{arm}.json").write_text(
            json.dumps(
                {
                    arm + "-L06": dict(
                        priced=True, planned_calls=count, cost_usd=1, cost_with_repairs_usd=2
                    )
                }
            )
        )
    with pytest.raises(ValueError, match="Unpriced"):
        pilot310.freeze(tmp_path, "575c7c242" + "1" * 31, "2" * 40)
