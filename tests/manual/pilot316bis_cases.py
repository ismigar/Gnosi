from decimal import Decimal
import json

import pytest

from pilot316bis import evidence, judge, locate, resolve, score

CASES = [dict(note="El bosc és verd. Plou.", quotes=["La pluja cau."], claims=[[1, "Plou."]]),
         dict(note="Fa sol.", quotes=["El dia és clar."], claims=[[2, "Dia clar."]])]


def choices(first):
    return dict(results=[dict(id=1, sentences=first), dict(id=2, sentences=[])])


def test_separated_evidence():
    assert "La pluja cau." not in locate(CASES)[0]
    linked = evidence(CASES, choices([2]))
    inputs = json.loads(judge(CASES, linked)[0].split("\n")[-1])
    assert inputs[0]["checks"][0]["note_evidence"] == [[2, "Plou."]]
    assert inputs[1]["checks"][0]["note_evidence"] == []


@pytest.mark.parametrize("ids", [[0], [-1], [True], [3], [1, 1], "1"])
def test_unbound_selection(ids):
    with pytest.raises(ValueError):
        evidence(CASES, choices(ids))


@pytest.mark.parametrize("sentence", [1, 2, 0, True])
def test_no_approval_for_unselected_text(sentence):
    linked = evidence(CASES, choices([2]))
    response = dict(results=[dict(id=1, verdict="present", sentence=sentence, ref=1, reason="Sí"),
                             dict(id=2, verdict="missing", sentence=0, ref=1, reason="Falta")])
    result = resolve(CASES, linked, response)
    assert score(CASES, ["present", "missing"], result, Decimal(".05"), Decimal(0))["passed"] == (sentence == 2)
    response["results"][1].update(verdict="present", sentence=1, anchor="Fa sol.")
    assert resolve(CASES, linked, response)["results"][1]["anchor"] is None


def test_order_and_completeness():
    for rows in [[], choices([])["results"][::-1], choices([])["results"][:1]]:
        with pytest.raises(ValueError):
            evidence(CASES, dict(results=rows))
