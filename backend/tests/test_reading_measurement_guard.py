"""Preserve mathematical assertions across notes, saved summaries and corrective review."""
import json

import pytest

from backend.domains.llm_wiki.quantity_checks import discrepancies
from backend.domains.llm_wiki.synthesis_grounding import supported_saved
from backend.tests.test_resource_reading_improvements import setup, attach_reviewer, _audit


@pytest.mark.parametrize("original,changed", [
    ("The maximum is 5 mg.", "The minimum is 5 mg."),
    ("Calen com a màxim 5 mg.", "Calen com a mínim 5 mg."),
    ("La temperatura ha de ser < 5 °C.", "La temperatura ha de ser > 5 °C."),
    ("La température est ≤ 5 °C.", "La température est < 5 °C."),
    ("The dose must be below 10 mg.", "The dose must be above 10 mg."),
    ("El límit és 1/2 mg.", "El límit és 2 mg."),
    ("El límit és 1/2 mg.", "El límit és 1 mg."),
    ("El límit és −5 mg.", "El límit és 5 mg."),
    ("La distància és 2² metres.", "La distància és 2 metres."),
    ("El límit és 5 mg.", "El límit és 0,005 kg."),
    ("The sample weighs 5 mg.", "A different sample weighs 0.005 g."),
])
def test_numeric_statement_preserves_bound_and_scale(original, changed):
    note = {"body_md": changed, "citations": [{"quote": original}]}
    assert supported_saved(original, [note])
    assert not supported_saved(changed, [note])
    assert discrepancies(note)


@pytest.mark.parametrize("original,restated", [
    ("La mostra pesa 5 mg.", "La mostra pesa 0,005 g."),
    ("Distance is 2 km.", "Distance is 2000 m."),
    ("La mostra pesa 0,005 g.", "La mostra pesa 5 mg."),
])
def test_single_local_conversion_keeps_the_entire_statement(original, restated):
    note = {"body_md": restated, "citations": [{"quote": original}]}
    assert supported_saved(restated, [note])
    assert not discrepancies(note)


def test_comparator_inversion_triggers_only_a_sentence_repair():
    reader, _, _ = setup(count=1)
    original, changed = "The maximum is 5 mg.", "The minimum is 5 mg."
    reader.chunks[0]["segments"][0]["text"] = original
    reader.origins[0]["segments"][0]["text"] = original
    repaired = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        if "disputed_sentence" in request:
            repaired.append(request["disputed_sentence"])
            answer = {"summary": original}
        elif request["phase"] == "source-synthesis":
            answer = {"summary": changed, "support": [{"sentence": 1, "finding": 1}]}
        else:
            return _audit(prompt, validate, timeout)
        validate(answer)
        return json.dumps(answer), "mock"

    attach_reviewer(reader, review)
    plan, _ = reader.run()
    assert repaired == [changed] and plan["summary"] == original


@pytest.mark.parametrize("op,wrong", [("≪","≫"),("≦","≧"),("＜","＞"),("<",">")])
def test_relation_is_bound_to_the_operands(op,wrong):
    from backend.domains.llm_wiki.claim_final import check_final_notes

    source=f"El resultat satisfà la condició 2 {op} x."
    for body, blocked in [(source,False),(source.replace(op,wrong),True),
                          (source.replace(f"2 {op} x",f"x {op} 2"),True)]:
        note=dict(title="Resultat",body_md=body,citations=[dict(quote=source)])
        assert bool(discrepancies(note)) == blocked
        check_final_notes([note],[],"ca")
        assert (note.get("review_status")=="pending")==blocked


def test_percentages_cannot_move_between_groups():
    from backend.domains.llm_wiki.reading_evidence import evidence_conflict
    source="El 12 % de los comprendidos entre 20 y 30 años y el 1 % de los que tienen más de 65 años."
    claim="El 12 % de les persones de 20 a 30 anys i el 1 % dels majors de 65 anys."
    assert not evidence_conflict(claim,[source])
    assert evidence_conflict(claim.replace("12 %","1 %"),[source])
