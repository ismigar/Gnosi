"""Offline regression for verified locators and multilingual qualifiers."""
from unittest.mock import patch

from backend.domains.llm_wiki import synthesis_grounding as sg
from backend.domains.llm_wiki.claim_alignment import _same_question, incompatible
from backend.domains.llm_wiki.parallel_contrast import bilingual_trial
from backend.domains.llm_wiki.synthesis_locators import compact

TEXT = "A les pp. 14–15, Marta descriu el bosc. El peu de la figura 2-1 (p. 15) descriu el riu."
PAGES = [{"locator": {"page": 14}, "text": "El bosc."},
         {"locator": {"page": 15}, "text": "Figura 2-1. El riu."}]
PLAN = {"notes": [{"citations": [{"quote": "Marta descriu el bosc."}, {"quote": "El riu."}]}]}
SAMPLE = [({"segments": PAGES}, PLAN)]


def test_recheck_without_removing_measurements():
    answer = {"summary": TEXT}
    with patch.object(sg, "_repair", side_effect=AssertionError):
        assert sg.grounded(answer, [], SAMPLE, None, None)["summary"] == (
            "Marta descriu el bosc. El peu de la figura descriu el riu.")
    assert answer["summary"] == TEXT
    with patch.object(sg, "_repair", return_value="pendent") as repair:
        sg.grounded({"summary": TEXT + " Hi viuen 731 persones."}, [], SAMPLE, None, None)
        assert any("731" in call.args[2] for call in repair.call_args_list)


def test_wrong_or_ambiguous_locators():
    assert compact(TEXT, SAMPLE * 2) == TEXT
    assert compact(TEXT, [({"segments": PAGES[:1]}, PLAN)]) == TEXT
    wrong = TEXT.replace("14–15", "14–16").replace("2-1", "2-2")
    assert compact(wrong, SAMPLE) == wrong
    assert compact("Text remès al capítol 9,", SAMPLE) == "Text remès al capítol 9,"
    assert compact("Hi ha 15 arbres.", SAMPLE) == "Hi ha 15 arbres."


def test_alternatives_stay_ordered_and_separate_from_real_conditions():
    source = "Determinar si el material es natural o producto de la industria."
    target = "Investigar si el material és natural o producte de la indústria."
    assert not _same_question(source, target)
    with bilingual_trial():
        assert _same_question(source, target)
        assert not _same_question(source, "Investigar si és producte de la indústria o material natural.")
        assert not _same_question(source, target.replace("material", "metall"))
        assert not _same_question(source, target + " Només si plou.")
        assert not _same_question(source, target.replace("és", "no és"))
        assert incompatible("El motor funciona.", ["El motor funciona si té energia."])
        assert incompatible("La mostra inclou adults.", ["La mostra inclou dones adultes."])


def test_cross_reference_and_subdivision_are_not_exact_locators():
    chunk = {"segments": [{"locator": {"page": 15}, "text": "Consulte la figura 2-1. El riu."}]}
    plan = {"notes": [{"citations": [{"quote": "Consulte el capítulo 9.1."}]}]}
    sentence = "El peu de la figura 2-1 (p. 15) descriu el riu remès al capítol 9,"
    assert compact(sentence, [(chunk, plan)]) == sentence
    plan["notes"][0]["citations"][0]["quote"] = "Consulte el capítulo 9."
    assert compact(sentence, [(chunk, plan)]) == sentence.replace("capítol 9,", "capítol indicat,")
