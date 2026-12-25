"""Focused offline tests, run alongside recovery36 and its receipt dependencies."""

import pytest
from draft_recovery import link_titles, prose, table_row
from coverage_review import controls, review


def test_only_bound_citation_markers():
    assert prose("Una frase. [ids: 2, 4]", [2, 4]) == "Una frase."
    assert prose("Una frase. [ids: 2, 3]", [2, 4]).endswith("[ids: 2, 3]")
    assert prose("Va néixer (1985).", [1985]) == "Va néixer (1985)."


def test_title_link_preserves_text_and_is_idempotent():
    a = dict(title="L’ús del terme", body_md="La llibertat personal té límits.")
    b = dict(title="La llibertat personal", body_md="La llibertat personal.")
    for _ in range(2):
        link_titles([a, b])
        assert a["body_md"] == "[[La llibertat personal]] té límits."
        assert b["body_md"] == "La llibertat personal."


def test_table_without_second_row_is_not_inferred():
    assert (
        table_row(
            [
                dict(
                    quote="Está bien notar Es positivo hacer Un gran estímulo y un ejemplo con palabras • a • b • c"
                )
            ]
        )
        is None
    )


def test_unconditional_review_is_not_trusted():
    with pytest.raises(ValueError):
        controls(lambda _: "YES")


@pytest.mark.parametrize("reply", ["NO", "Yes", "YES except for the example"])
def test_failed_retention_remains_pending(reply):
    edition = dict(edits=[dict(pages=[1], body_md="La pluja arriba a la ciutat cada mes.")])
    result = review(edition, [dict(page=1, claim="Només a la primavera.")], lambda _: reply)
    assert result[0]["pending"] and result[0]["missing"]


def test_quote_alone_does_not_close_review():
    edition = dict(
        edits=[dict(pages=[1], body_md="“Aquest passatge és una cita sense explicació”.")]
    )
    result = review(edition, [dict(page=1, claim="La font estableix la regla.")], lambda _: "YES")
    assert result[0]["pending"] and result[0]["extractive"]


@pytest.mark.parametrize("same", [True, False])
def test_unmarked_source_only_numeric_body_never_clears_review(same):
    quote = "El 25% de les llars tenia una bicicleta durant el període estudiat."
    edition = dict(edits=[dict(pages=[1], body_md=quote, citations=[dict(page=1, quote=quote)])])
    claim = quote if same else "Una quarta part de les llars tenia bicicleta."
    (result,) = review(edition, [dict(page=1, claim=claim)], lambda _: "YES")
    assert result["source_only"] and result["extractive"] and result["pending"]
