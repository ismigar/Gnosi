"""Paired counterexamples for the isolated source check. Synthetic material only."""
from copy import deepcopy
import json

import pytest

from backend.services.reading_claim_evidence import assess_claim, witnesses
from backend.services.reading_claim_guard import conflict
from backend.services.reading_shadow_verify import assess_note


@pytest.mark.parametrize(("source", "faithful", "wrong"), [
    ("El forn no funciona.", "El forn no funciona.", "El forn funciona."),
    ("El tramvia no circula.", "S’ha suspès el servei de tramvia.", "El tramvia circula."),
    ("The inlet does not leak.", "The inlet is watertight.", "The inlet leaks."),
    ("La comissió va refusar l’acord.", "La comissió no va aprovar l’acord.",
     "La comissió no va refusar l’acord."),
    ("El magatzem obre només si hi ha personal.", "Cal personal perquè obri el magatzem.",
     "El magatzem obre si hi ha personal."),
    ("La lectura requiere permiso.", "Cal permís per llegir.", "La lectura no requiere permiso."),
    ("The bell rings if the hatch opens.", "If the hatch opens, the bell rings.",
     "The hatch opens if the bell rings."),
    ("The gate closes only if the buzzer sounds.", "If the gate closes, the buzzer sounds.",
     "The gate closes."),
    ("Només si hi ha llum, el sensor funciona.", "El sensor requereix llum.",
     "El sensor funciona."),
    ("Sense entrada no es pot accedir.", "Cal una entrada per poder accedir.",
     "No cal cap entrada per accedir."),
])
def test_conditions_and_negation_stay_attached_to_the_event(source, faithful, wrong):
    assert not conflict(faithful, [source])
    assert conflict(wrong, [source])


def test_a_topic_heading_and_an_assertion_have_different_scope():
    source = ["La pista obre només si hi ha vigilància."]
    assert not conflict("La pista", source, heading=True)
    assert conflict("La pista obre", source, heading=True)
    assert conflict("La pista obre", source)


@pytest.mark.parametrize(("source", "topic", "assertion"), [
    ("El laboratori es pot visitar només si hi ha monitor.", "La visita al laboratori",
     "La visita és incondicional"),
    ("The trip can start only if the fog clears.", "The trip", "Departure is guaranteed"),
    ("El curso se puede iniciar solo si hay plazas.", "El curs", "La inscripció és lliure"),
])
def test_factual_heading_keeps_the_condition(source, topic, assertion):
    assert not conflict(topic, [source], heading=True)
    assert conflict(assertion, [source], heading=True)


def test_necessity_is_not_a_blanket_exemption_for_modality():
    source = ["La nau pot sortir només si té autorització."]
    assert not conflict("Sense autorització la nau no pot sortir.", source)
    assert conflict("La nau pot sortir.", source)
    assert conflict("The ferry requires a permit.", ["The ferry might require a permit."])
    assert conflict("It will stop.", ["It may stop."])


def test_unit_selection_preserves_offsets_and_rejects_unbound_replies():
    source = {"S3": dict(page=8, quote="Keep this.  Keep this.\nNo estimate."),
              "S8": dict(page=9, quote="An estimate arrives.")}
    units = witnesses(source)
    assert len(units) == 4 and units["E1"]["start"] != units["E2"]["start"]
    for part in units.values():
        assert source[part["source"]]["quote"][part["start"]:part["end"]] == part["text"]
    for ids in (["S3"], ["E8"], ["E1", "E1"], [], 3):
        def reply(*_):
            return json.dumps(dict(relation="supported", evidence=ids))
        check = assess_claim("body.1", "Keep this.", units, reply)
        assert check["relation"] == "unverified" and not check["refs"]


def test_independent_isolation_and_source_agreement():
    original = dict(title="Topic", body_md="PRIVATE", thesis=["The cover is blue."])
    candidate = dict(original, body_md="The seal is red.")
    spans = {"S2": dict(page=2, quote="The cover is blue. The seal is red."),
             "S6": dict(page=6, quote="The seal is green.")}
    requests = []
    proof = {"title.1": ["S2"], "body.1": ["S2"], "thesis1.1": ["S2"]}

    def judge(task, data):
        if "candidate" in data:
            assert set(data) == {"original", "candidate", "source"}
            return json.dumps(dict(proof=proof, faithful=True, retained=True))
        requests.append(deepcopy(data))
        assert set(data) == {"form", "claim", "passages"}
        assert "PRIVATE" not in json.dumps(data) + task
        ids = ["E2" if data["claim"] == candidate["body_md"] else "E1"]
        return json.dumps(dict(relation="supported", evidence=ids))

    good = assess_note(original, candidate, spans, judge)
    assert good["passed"] and good["pages"] == [2]
    assert good["checks"]["body.1"]["evidence"] == ["E2"]
    proof["body.1"] = ["S6"]
    other = assess_note(dict(original, title="Modified"), candidate, spans, judge)
    assert requests[:3] == requests[3:]
    assert other["blocked"] == ["body.1"] and not other["passed"]


@pytest.mark.parametrize("negative", ["contradicted", "insufficient", "malformed"])
def test_a_global_yes_cannot_clear_a_local_problem(negative):
    note = dict(title="Clouds", body_md="It will rain.", thesis=["There are clouds."])
    source = {"S1": dict(page=1, quote="There are clouds.")}
    def judge(task, data):
        if "candidate" in data:
            return json.dumps(dict(proof={k: ["S1"] for k in data["candidate"]}, faithful=True, retained=True))
        relation = negative if data["claim"] == note["body_md"] else "supported"
        return json.dumps(dict(relation=relation, evidence=["E1"]))
    result = assess_note(note, note, source, judge)
    assert result["blocked"] == ["body.1"] and not result["passed"]
    assert result["checks"]["body.1"]["relation"] == ("unverified" if negative == "malformed" else negative)


@pytest.mark.parametrize("answer", ["yes", "no", "foreign", "bad"])
def test_common_proof_must_stand_on_its_own(answer):
    note = dict(title="Fruit", body_md="The fruit is ripe.", thesis=["Fruit is available."])
    source = {"S1": dict(page=1, quote="Fruit is available."),
              "S2": dict(page=2, quote="The fruit is ripe. The label is green.")}
    calls = []

    def judge(task, data):
        if "candidate" in data:
            return json.dumps(dict(proof={"title.1": ["S1"], "body.1": ["S2"], "thesis1.1": ["S1"]},
                                   faithful=True, retained=True))
        if data["claim"] != note["body_md"]:
            return json.dumps(dict(relation="supported", evidence=["E1"]))
        calls.append(data)
        if len(calls) == 1:
            return json.dumps(dict(relation="supported", evidence=["E1", "E2"]))
        if answer == "bad":
            return "no result"
        return json.dumps(dict(relation="insufficient" if answer == "no" else "supported",
                               evidence=["E1" if answer == "foreign" else "E2"]))

    result = assess_note(note, note, source, judge)
    assert len(calls) == 2 and calls[1] == dict(claim=note["body_md"], form="statement",
                                               passages={"E2": "The fruit is ripe."})
    assert result["passed"] is (answer == "yes")
    check = result["checks"]["body.1"]
    assert check["initial"]["refs"] == ["S1", "S2"]
    if answer == "yes":
        assert check["refs"] == ["S2"]
    else:
        assert result["blocked"] == ["body.1"]


@pytest.mark.parametrize(("status", "veto", "global_refs"), [
    ("contradicted", False, ["S1"]), ("insufficient", False, ["S1"]),
    ("supported", True, ["S1"]), ("supported", False, ["S3"]),
])
def test_a_recheck_cannot_override_a_conflict(status, veto, global_refs):
    from backend.services.reading_claim_evidence import confirm_overlap
    c = dict(relation=status, veto=veto, refs=["S1", "S2"], evidence=["E1", "E2"])
    units = {"E1": dict(source="S1"), "E2": dict(source="S2")}
    assert confirm_overlap("body.1", "Claim", c, units, global_refs, lambda *_: pytest.fail()) == c
