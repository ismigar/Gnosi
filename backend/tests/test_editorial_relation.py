import pytest

from backend.domains.llm_wiki.editorial_agent import review
from backend.domains.llm_wiki.editorial_relation import adjudicate, relation
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.tests.test_editorial_agent import sample


@pytest.mark.parametrize(("draft", "note", "kind"), [
    ("La planta creix.", "La planta no creix.", "contradiction"),
    ("Marta helped Joan.", "Joan helped Marta.", "contradiction"),
    ("El nombre és 12.", "El nombre és 21.", "contradiction"),
    ("El nombre supera més de 12.", "El nombre supera més de 10.", "ambiguous"),
    ("El total és 12,5%.", "El total és 12.50%.", "ambiguous"),
    ("La taxa és baixa per raó de la sequera.", "La taxa és baixa a causa de la sequera.", "reformulation"),
    ("El riu creix al maig.", "El riu creix.", "possible_omission"),
    ("La pluja podria augmentar.", "La pluja augmenta.", "ambiguous"),
])
def test_local_relations(draft, note, kind):
    assert relation(draft, note, [draft])["kind"] == kind


def test_source_decides_which_side_changed():
    a, b = "La forma pública i privada actual.", "La forma pública i no privada actual."
    quote = "Rechaza la actual forma pública y no privada del sistema."
    assert relation(a, b, [quote])["kind"] == "draft_error"
    assert relation(b, a, [quote])["kind"] == "contradiction"
    assert relation(a, b, [a, b])["kind"] == "ambiguous"
    assert relation(a, b, [quote], support="uncertain")["kind"] == "unverified"


def test_reviewer_does_not_convert_absence_to_opposition():
    t = "La formació determina les oportunitats professionals."
    args = (t, "Les famílies estalvien energia.", [t])
    assert relation(*args, coverage="contradiction")["kind"] == "possible_omission"
    assert relation(t, "", [t], coverage="missing")["kind"] == "omission"


def test_review_reuse_is_bound_to_both_texts_and_context():
    args = ("Marta helped Joan.", "La Marta ajudà en Joan.", "La Marta ajudà en Joan.",
            "Marta helped Joan.", "Marta helped Joan. It worked.", "contradiction", "supported")
    decisions = {canonical_hash(list(args)): dict(kind="reformulation", reason="Equivalent translation")}
    assert adjudicate(*args, decisions)["origin"] == "reviewed"
    for i in [0, 1, 4, 5, 6]:
        changed = list(args)
        changed[i] += " changed"
        assert adjudicate(*changed, decisions)["origin"] == "local"
    with pytest.raises(ValueError):
        adjudicate(*args[:2], "invented", *args[3:], decisions)


def test_diagnostics_never_approve_or_reuse_old_report():
    origins, drafts, notes = sample()
    result = review(origins, drafts, notes, "en")
    assert result["inventory"][0]["trace"]["relation"]["kind"] == "literal"
    assert not result["automatic_approval"]
    assert result["cases"]


@pytest.mark.parametrize(("draft", "note"), [
    ("El total és ≤ 10.", "El total és ≥ 10."),
    ("El total és ≤ 10.", "El total és ≤ 15."),
    ("La planta creix.", "La planta no creix?"),
    ("La planta creix?", "La planta no creix."),
])
def test_questions_and_bounds_are_not_opposing_assertions(draft, note):
    assert relation(draft, note, [draft], coverage="contradiction", support="supported")["kind"] == "ambiguous"


def test_translated_opposition_needs_independent_source_check():
    args = ("En Pau va ajudar la Maria.", "La Maria va ajudar en Pau.", ["Pau helped Maria."])
    assert relation(*args, coverage="contradiction")["kind"] == "ambiguous"
    assert relation(*args, coverage="contradiction", support="supported")["kind"] == "contradiction"


def test_fraction_does_not_hide_loss_of_attribution():
    result = relation("La Marta va trobar el factor 3/2.", "El factor és 3/2.",
                      ["Marta found the 3/2 factor."], coverage="partial", support="supported")
    assert result["kind"] == "omission"
