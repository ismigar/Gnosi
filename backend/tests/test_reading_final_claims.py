"""Regression corpus for final wording and evidence checks."""
import pytest

from backend.domains.llm_wiki.claim_final import check_final_notes
from backend.domains.llm_wiki.claim_predicates import translation_changed
from backend.domains.llm_wiki.synthesis_grounding import supported_saved


@pytest.mark.parametrize("quote,claim,valid", [
    ('The maximum is 5 mg.', 'The maximum is 5 mg.', True),
    ('The maximum is 5 mg.', 'The minimum is 5 mg.', False),
    ('The intervention reduces the risk of relapse.', 'The intervention increases the risk of relapse.', False),
    ('La intervenció redueix el risc de recaiguda.', 'La intervenció augmenta el risc de recaiguda.', False),
    ('Le risque diminue de 15 %.', 'Le risque augmente de 15 %.', False),
    ('El valor baja un 10 %.', 'El valor sube un 10 %.', False),
    ('Symptoms appeared before treatment.', 'Symptoms appeared after treatment.', False),
    ('Some patients benefit from therapy.', 'All patients benefit from therapy.', False),
    ('The rule applies except in winter.', 'The rule applies in winter.', False),
    ('Noise causes stress.', 'Stress causes noise.', False),
    ('Treatment A is more effective than treatment B.', 'Treatment B is more effective than treatment A.', False),
    ('In mice, the drug reduces pain.', 'In humans, the drug reduces pain.', False),
    ("L'aigua bull a 100 graus i es congela a 0 graus.", "L'aigua es congela a 100 graus.", False),
    ('There were 5 million residents.', 'There were 5 billion residents.', False),
    ('The yield was ½ mg.', 'The yield was ¼ mg.', False),
    ('The interval is 3 to 8 hours.', 'The interval is 8 to 3 hours.', False),
    ('The reading is 10 ± 2 mg.', 'The reading is 10 mg.', False),
    ('The area was 10 m².', 'The area was 10 m.', False),
    ('Risk is 5 per 1000 users.', 'Risk is 5 per 100 users.', False),
    ('The dose is 5 mg.', 'The dose is 0.005 g.', True),
    ('Maria states that prices increased.', 'Joan states that prices increased.', False),
    ('The intervention did not lower pain.', 'The intervention lowered pain.', False),
    ('No benefit was observed in the study of women.', 'A clear benefit was observed in the study of women.', False),
    ('The author discusses the history of the city.', 'The city was destroyed by a volcanic eruption.', False),
    ('The sample weighs 5 mg.', 'La mostra pesa 5 mg.', True),
    ('The maximum dose is 5 mg.', 'La dosi màxima és de 5 mg.', True),
    ('The red sample weighs 5 mg.', 'La mostra vermella pesa 5 mg.', True),
    ('Only children benefit from therapy.', 'Només els infants es beneficien de la teràpia.', True),
    ('The treatment might help.', 'The treatment will help.', False),
    ('The population declined by 5 million people.', 'The population declined by 5 people.', False),
    ("George praises Jane.", "Jane is praised by George.", True),
    ("The price fell by 3 %.", "The price decreased by 3 %.", True),
    ("The minimum dose is 3 mg.", "La dosis mínima es de 3 mg.", True),
    ("Two patients recovered before midnight.", "Two patients recovered after midnight.", False),
])
def test_final_claims(quote: str, claim: str, valid: bool) -> None:
    assert supported_saved(claim, [{"citations": [{"quote": quote}]}]) is valid


@pytest.mark.parametrize("field,claim", [
    ("title", "Risk increased by 20 %"),
    ("body_md", "Risk decreased by 50 %."),
])
def test_reviewer_approval_cannot_close_conflict(field: str, claim: str) -> None:
    quote = "Risk decreased by 20 %."
    note = {"title": "Risk", "body_md": quote, "citations": [{"quote": quote}], "review_status": "approved"}
    note[field] = claim
    warnings = []
    check_final_notes([note], warnings)
    check_final_notes([note], warnings)
    assert note["review_status"] == "pending" and field in note["claim_findings"]
    assert len(warnings) == 1


def test_exact_conversion_after_reduction() -> None:
    note = {"title": "Dose", "body_md": "Dose is 0,005 g.", "citations": [{"quote": "Dose is 5 mg."}]}
    check_final_notes([note], [])
    assert "review_status" not in note


def test_translation_retains_negation() -> None:
    assert translation_changed("No redueix el risc.", "Reduce el riesgo.")
    assert not translation_changed("No redueix el risc.", "No reduce el riesgo.")
    assert translation_changed("It does not increase.", "Il augmente.")
    assert translation_changed("The dose is 5 mg.", "La dose est de 5 g.")
    assert translation_changed("Only children.", "Les enfants.")
    assert translation_changed("Only children.", "Només adults.")


@pytest.mark.parametrize("language,target", [
    ("Catalan", "el títol i el text de la nota"),
    ("ca-ES", "el títol i el text de la nota"),
    ("Español", "el título y el texto de la nota"),
    ("French", "le titre et le texte de la note"),
    ("English", "the title and note body"),
])
def test_final_warning_identifies_both_disputed_fields_in_reader_language(language, target):
    note = dict(title="Risk increased by 20 %", body_md="Risk decreased by 50 %.",
                citations=[dict(quote="Risk decreased by 20 %.")])
    warnings = []
    check_final_notes([note], warnings, language)
    assert note["review_status"] == "pending" and set(note["claim_findings"]) == {"title", "body_md"}
    assert len(warnings) == 1 and target in warnings[0]
    if language != "English":
        assert "Check the meaning" not in warnings[0]
