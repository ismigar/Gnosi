"""Semantic changes require independent review, even with correct digits."""
import pytest

from backend.domains.llm_wiki.review_risk import missing_limits
from backend.domains.llm_wiki.synthesis_grounding import supported_saved


@pytest.mark.parametrize("source,changed", [
    ("Laia critica Biel.", "Laia elogia Biel."),
    ("Risk decreased 10 % in adults.", "Risk decreased 10 % in children."),
    ("El risc baixa en infants.", "El risc baixa."),
    ("The dose is 5 mg.", "The dose is - 5 mg."),
    ("The dose is − 5 mg.", "The dose is 5 mg."),
    ("The red sample weighs 5 mg.", "The blue sample weighs 5 mg."),
    ("La mostra A pesa 5 mg.", "La mostra B pesa 5 mg."),
    ("La mostra vermella pesa 5 mg.", "La mostra blava pesa 5 mg."),
    ("Laia critica Biel.", "Biel critica Laia."),
    ("A influences B.", "B influences A."),
    ("El soroll té una associació amb l'estrès sense demostrar causalitat.", "El soroll causa estrès."),
    ("Laia criticizes Biel.", "Biel criticizes Laia."),
    ("Laia critica a Biel.", "Laia critica a Joan."),
    ("Laia critique Biel.", "Biel critique Laia."),
    ("The risk may decrease.", "The risk will decrease."),
    ("El tractament podria reduir el dolor.", "El tractament redueix el dolor."),
    ("Le risque pourrait diminuer.", "Le risque diminue."),
    ("El riesgo podría disminuir.", "El riesgo bajará."),
    ("El risc relatiu baixa un 10 %.", "El risc absolut baixa un 10 %."),
    ("Risk fell 10 percentage points.", "Risk fell 10 %."),
    ("El risc baixa un 10 %.", "El risc baixa 10 punts percentuals."),
    ("Noise is associated with stress.", "Noise causes stress."),
    ("Hi ha aproximadament 15 individus.", "Hi ha 15 individus."),
])
def test_changed_roles_modality_and_basis(source, changed):
    notes = [{"citations": [{"quote": source}]}]
    assert supported_saved(source, notes)
    assert not supported_saved(changed, notes)
    assert missing_limits(source, [{"body_md": changed}])
    assert not missing_limits(source, [{"body_md": source}])


@pytest.mark.parametrize("active,passive", [
    ("Laia criticizes Biel.", "Biel is criticized by Laia."),
    ("Laia critica Biel.", "Biel és criticat per Laia."),
    ("Diabetes in older adults.", "Diabetes en personas mayores."),
    ("Diabetes en personas mayores.", "Diabetes in older adults."),
    ("Risk decreased in older adults.", "Risk decreased in the elderly."),
    ("Risk decreased in the elderly.", "Risk decreased in older adults."),
    ("The risk might decrease.", "The risk may decrease."),
])
def test_same_roles_and_modality(active, passive):
    assert supported_saved(passive, [{"citations": [{"quote": active}]}])
    assert not missing_limits(active, [{"body_md": passive}])
