"""Cross-stage checks for relations that token counting alone cannot preserve."""
import json

import pytest

from backend.domains.llm_wiki.synthesis_grounding import supported_saved
from backend.domains.llm_wiki.review_risk import missing_limits
from backend.tests.test_resource_reading_improvements import setup, attach_reviewer, _audit


@pytest.mark.parametrize("quotes,claim", [
    (["The red sample weighs 5 mg, the blue sample weighs 15 mg."], "The red sample weighs 15 mg."),
    (["The red sample rose from 5 mg to 15 mg."], "The red sample rose from 15 mg to 5 mg."),
    (["The red sample weighs 5 mg and the blue sample weighs 15 mg."],
     "The red sample weighs 15 mg and the blue sample weighs 5 mg."),
    (["The red sample weighs 5 mg.", "The blue sample weighs 15 mg."], "The red sample weighs 15 mg."),
    (["La mostra vermella pesa 5 mg.", "La mostra blava pesa 15 mg."], "La mostra vermella pesa 15 mg."),
    (["El preu creix un 15 %."], "El preu baixa un 15 %."),
    (["La garantia dura 30 dies si es conserva el rebut."], "La garantia dura 30 dies."),
    (["La crisi es va acabar el 1992."], "Les balenes viuen a Mart."),
    (["La masse augmente de 12 %."], "La masse diminue de 12 %."),
    (["La muestra A pesa 7 mg.", "La muestra B pesa 8 mg."], "La muestra A pesa 8 mg."),
])
def test_local_conflicts_refuse_offline_publication(quotes, claim):
    notes = [{"citations": [{"quote": q} for q in quotes]}]
    assert supported_saved(quotes[0], notes)
    assert not supported_saved(claim, notes)


def test_reviewed_translation_can_bridge_source_language():
    notes = [{"body_md": "El cel és blau quan fa sol.", "citations": [{"quote": "The sky is blue in sunlight."}]}]
    assert supported_saved("El cel és blau quan fa sol.", notes)


def test_unsupported_claim_with_no_link_is_repaired_before_completion():
    reader, _, _ = setup(count=2)
    repairs = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        if "disputed_sentence" in request:
            repairs.append(request["disputed_sentence"])
        elif request["phase"] == "source-synthesis" and "reviewed_passages" in request:
            answer = {"summary": "The study focuses on Martian agriculture.", "support": []}
            validate(answer)
            return json.dumps(answer), "mock"
        return _audit(prompt, validate, timeout)

    attach_reviewer(reader, review)
    result, _ = reader.run()
    assert repairs == ["The study focuses on Martian agriculture."]
    assert result["summary"] == "The author rejects the opponent's claim."


def test_sibling_conditions_cannot_be_exchanged():
    a = "El reactiu A funciona només durant la tardor."
    b = "El reactiu B funciona només durant la primavera."
    assert not missing_limits(a + " " + b, [{"body_md": b}, {"body_md": a}])
    assert missing_limits(a + " " + b, [{"body_md": b.replace(" B ", " A ")}, {"body_md": a.replace(" A ", " B ")}])
    assert missing_limits("La ciutat tenia 1642 habitants.", [{"body_md": "La ciutat tenia habitants."}])
    assert missing_limits("La garantia dura 30 dies si es conserva el rebut.",
                          [{"body_md": "La garantia dura 30 dies si arriba el paquet."}])


def test_repeated_numeric_conditions_need_the_right_owner():
    source = "A funciona només a 20 graus. B funciona només a 50 graus."
    assert missing_limits(source, [{"body_md": "A funciona només a 50 graus. B funciona només a 20 graus."}])
    assert not missing_limits(source, [{"body_md": "B funciona només a 50 graus. A funciona només a 20 graus."}])


def test_lead_in_does_not_hide_subject_or_reordered_limits():
    quote = "In this study, the red sample weighs 5 mg, the blue sample weighs 15 mg."
    notes = [{"citations": [{"quote": quote}]}]
    assert not supported_saved("The red sample weighs 15 mg.", notes)
    assert supported_saved("The red sample weighs 5 mg.", notes)
    a, b = "A funciona només a 20 graus", "B funciona només a 50 graus"
    for join in (", ", " i "):
        assert not missing_limits(a + join + b, [{"body_md": b + join + a}])
        assert missing_limits(a + join + b, [{"body_md": a.replace("20", "50") + join + b.replace("50", "20")}])
