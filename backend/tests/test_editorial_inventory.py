from hashlib import sha256
import pytest

from backend.domains.llm_wiki.editorial_inventory import (
    corroborated_terms, missing_sentences, page_context, ranked_spans, scan_evidence, structural_match,
)
from backend.domains.llm_wiki.parallel_contrast import bilingual_trial, preserved_compound


def test_context_requires_contiguous_unambiguous_pages():
    rows = [dict(locator=dict(page=p), text=t) for p, t in
            [(2, "Un text. Les dades"), (3, "mostren una diferència"), (4, "important. Més text.")]]
    assert page_context(3, rows) == [[2, "Les dades"], [4, "important."]]
    assert not page_context(3, rows[1:2])
    with pytest.raises(ValueError):
        page_context(3, rows+rows)


def test_ocr_is_only_a_hint_for_the_original_pdf(tmp_path):
    path = tmp_path / "source.pdf"
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed PDF"):
        scan_evidence(path, sha256(b"old").hexdigest(), {1})
    assert corroborated_terms("A/b.sc/c.sc/d.sc text", ["A/b.sc/c.sc/d.sc"], "ABCD text") == ["abcd"]
    assert not corroborated_terms("ABCD", ["ABCD"], "ABCE")


def test_ordered_structures_are_not_bags_of_numbers():
    a = "El 12 % dels majors de 65 anys."
    assert structural_match(a, "Entre els grups, el 12 % dels majors de 65 anys.")
    assert not structural_match(a, "El 12 % dels menors de 65 anys.")
    assert not structural_match("El 2020 i el 2021.", "El 2021 i el 2020.")
    assert not structural_match("El cost és n².", "El cost és n³.")
    assert not structural_match("La relació és 3/2.", "La relació és 2/3.")


def test_rank_translations_and_preserve_missing_qualifications():
    assert ranked_spans("Desigualtat entre classes", ["Population", "Desigualdad entre clases"])[0] == 1
    assert missing_sentences("Prova. Només al març. Mai al juny.", "Prova.") == ["Només al març.", "Mai al juny."]
    assert not missing_sentences("Prova. Text tallat", "Prova.")


def test_technical_borrowing_cannot_erase_an_independent_condition():
    source = "We define a read-only storage system."
    target = "Definim els read-only storage systems."
    assert not preserved_compound(source, target)
    with bilingual_trial():
        assert preserved_compound(source, target)
        for text in [source+" Only in April.", "We do not define a read-only storage system.",
                     "We define a write-only storage system.", "We define a read-only storage protocol."]:
            assert not preserved_compound(text, target)


def test_rates_cannot_match_inside_decimals_or_lose_their_sign():
    for altered in ("0.12 %.", "-12 %.", "− 12 %.", "+12 %."):
        assert not structural_match("12 %.", altered)
    for sign in ("−", "-", "+", "- "):
        assert not structural_match("El 12 % dels majors de 65 anys.",
                                    f"El {sign}12 % dels majors de 65 anys.")


def test_saved_technical_phrase_uses_only_the_requested_language():
    from backend.domains.llm_wiki.synthesis_grounding import supported_note
    from backend.domains.llm_wiki.parallel_contrast import trial_active

    claim = "Definim els read-only storage systems."
    note = dict(body_md=claim, citations=[dict(quote="We define a read-only storage system.")])
    assert supported_note(claim, [note], "ca")
    assert not trial_active()
    assert not supported_note(claim, [note], "en")
    assert not supported_note(claim.replace("read-only", "write-only"), [note], "ca")
