import pytest

from pilot316ter import combine, foreign_numbers, recover, reconcile

QUOTE = "El riu passa per la ciutat i continua fins a la desembocadura del delta."
CASE = dict(claims=[[8, "El riu continua."]], quotes=[QUOTE], note="«El riu passa [...] desembocadura del delta.»")


def test_recovery_requires_same_unique_segment_and_preserves_input():
    text = QUOTE + " El riu passa també per la desembocadura del delta."
    assert len(recover(CASE, [text])["quotes"]) == 2
    assert recover(CASE, [text, text]) == CASE
    assert recover(CASE, [text[len(QUOTE):]]) == CASE
    assert CASE["quotes"] == [QUOTE]


def test_dense_binding_and_source_veto():
    support = dict(results=[dict(id=8, support="uncertain", ref=1, reason="Tall")])
    coverage = dict(results=[dict(id=8, coverage="present", excerpt=2, reason="Sí")])
    args = ([CASE], {8: {1: "A", 4: "B"}}, support, coverage)
    row, = combine(*args)["results"]
    assert row["sentence"] == 4 and row["anchor"] == "B" and row["verdict"] == "uncertain"
    for pos in (0, True, 4):
        coverage["results"][0]["excerpt"] = pos
        with pytest.raises(ValueError):
            combine(*args)


def test_foreign_statistic_and_reference():
    assert foreign_numbers(CASE, dict(reason="La cita 1 diu 45,5 %.")) == {"45.5"}
    with pytest.raises(ValueError):
        foreign_numbers(CASE, dict(reason="La cita 2."))


def test_unbound_arbitration(monkeypatch, tmp_path):
    support = dict(results=[dict(id=8, support="supported", reason="99%")])
    retry = dict(id=8, ref=1, passage="X"*40, reason="Absent", support="unsupported")
    monkeypatch.setattr("pilot316ter.receipt", lambda *_: dict(results=[retry]))
    with pytest.raises(ValueError):
        reconcile([CASE], support, tmp_path)
    retry["passage"] = QUOTE
    assert reconcile([CASE], support, tmp_path)["results"] == [retry]
