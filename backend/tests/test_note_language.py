from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.domains.llm_wiki.note_language import enforce_note_language, mismatched_fields


CAT_TITLE = "Els índexs orienten la navegació i ofereixen una visió conceptual de la caixa de notes"
CAT_BODY = "Aquesta és una porta d’entrada a l’organització conceptual: també ajuda a trobar fitxes. «El índice conserva lo esencial»."
ES_TITLE = "Los índices permiten ver cómo se organiza una caja de notas"
ES_BODY = "El índice también ayuda a localizar fichas y ofrece una vista de la estructura conceptual. «El índice conserva lo esencial»."


def _reader(language, ask, chunks=None):
    return SimpleNamespace(language=language, chunks=chunks or [], ask=ask)


def _translation(_key, phase, payload, validate, _schema):
    assert phase == "source-language"
    assert "Spanish (es)" in payload["instruction"]
    assert set(payload["prose"]) == {"title", "body_md"}
    answer = {"title": ES_TITLE, "body_md": ES_BODY}
    validate(answer)
    return answer


def test_repairs_the_two_prose_fields_without_resending_or_touching_citations():
    note = {"title": CAT_TITLE, "body_md": CAT_BODY, "source_segment_id": "p13",
            "citations": [{"locator": {"page": 13}, "quote": "A literal not present in the note"}],
            "dimensions": {"topic": ["Methods"]}, "position": 43}
    independent = {"title": ES_TITLE, "body_md": ES_BODY, "source_segment_id": "p29"}
    notes = [note, independent]
    before = deepcopy(notes)
    ask = Mock(side_effect=_translation)

    result = enforce_note_language(notes, _reader("ES", ask))

    assert notes == before
    assert result == [{**note, "title": ES_TITLE, "body_md": ES_BODY}, independent]
    assert result[0]["citations"] is note["citations"]
    assert "A literal not present in the note" not in repr(ask.call_args[0][2])
    ask.assert_called_once()


def test_preserves_good_title_when_only_body_is_foreign_and_short_title_follows_foreign_body():
    assert mismatched_fields({"title": ES_TITLE, "body_md": CAT_BODY}, "es-ES") == ("body_md",)
    assert mismatched_fields({"title": "Una nota", "body_md": CAT_BODY}, "es") == ("title", "body_md")


def test_ignores_literals_and_does_not_spend_on_notes_already_in_the_resource_language():
    note = {"title": ES_TITLE, "body_md": ES_BODY + ' «' + CAT_TITLE + '». [[Aquesta és també la seva fitxa]]'}
    ask = Mock()
    assert enforce_note_language([note], _reader("Castellà", ask)) == [note]
    ask.assert_not_called()


def test_rejects_rewrites_that_change_verbatim_evidence_or_still_have_the_wrong_language():
    note = {"title": CAT_TITLE, "body_md": CAT_BODY}

    def invalid(_key, _phase, _payload, validate, _schema):
        with pytest.raises(ValueError, match="verbatim"):
            validate({"title": ES_TITLE, "body_md": ES_BODY.replace("El índice conserva lo esencial", "El índice conserva todo")})
        with pytest.raises(ValueError, match="written in Spanish"):
            validate(note)
        return _translation(_key, _phase, _payload, validate, _schema)

    assert enforce_note_language([note], _reader("Español", invalid))[0]["title"] == ES_TITLE


def test_offline_never_calls_ai_even_for_a_mismatched_checkpoint():
    ask = Mock()
    with pytest.raises(RuntimeError, match="Resume processing"):
        enforce_note_language([{"title": CAT_TITLE, "body_md": CAT_BODY}], _reader("spa", ask), offline=True)
    ask.assert_not_called()


def test_auto_uses_the_resource_as_a_whole_not_each_note():
    from backend.domains.llm_wiki.reading_language import AUTO

    chunks = [{"segments": [{"text": (
        "Los índices muestran los temas que sus fichas pueden tratar. Cuando hay muchas fichas, estos mapas "
        "permiten hacer búsquedas sin tener que examinar todo. También ayudan porque desde ahí se puede "
        "elegir un tema, y así es posible llegar hasta otros temas que tienen algo en común. "
    ) * 5}]}]
    ask = Mock(side_effect=_translation)
    result = enforce_note_language([{"title": CAT_TITLE, "body_md": CAT_BODY}], _reader(AUTO, ask, chunks))
    assert result[0]["title"] == ES_TITLE
    ask.assert_called_once()


def test_wrong_language_body_keeps_only_compatible_bound_prior_as_pending():
    from backend.domains.llm_wiki.note_language import reviewed_note_language

    prior = {"title": ES_TITLE, "body_md": ES_BODY, "source_segment_id": "p13",
             "citations": [{"segment_id": "p13", "quote": "El índice conserva lo esencial", "locator": {"page": 13}}]}
    proposal = {**prior, "body_md": CAT_BODY}
    accepted = reviewed_note_language(proposal, prior, "ES")
    assert accepted["body_md"] == ES_BODY and accepted["review_status"] == "pending"
    assert accepted["citations"] == prior["citations"] and proposal["body_md"] == CAT_BODY
    assert not accepted.get("review_placeholder")


@pytest.mark.parametrize("required", [False, True])
def test_mixed_language_substantive_rewrite_keeps_only_the_span_offline(required):
    from backend.domains.llm_wiki.note_language import reviewed_note_language

    citation = {"segment_id": "p3", "locator": {"page": 3},
                "quote": "Si has llegado hasta este libro, probablemente tienes una necesidad de mejorar tu productividad."}
    draft = {"title": "El método transforma muchas ideas dispersas en producción intelectual",
             "body_md": "La autora presenta el método para organizar el trabajo.", "source_segment_id": "p3",
             "citations": [citation], "dimensions": {"topic": ["Methods"]}}
    saved = {**draft, "title": draft["title"] if required else "El método ayuda a organizar ideas",
             "body_md": "La introducción presenta el Zettelkasten como una resposta a diverses necessitats: millorar la "
                        "productivitat, fer més eficient la feina i organitzar les idees."}
    saved_before = deepcopy(saved)
    checked = reviewed_note_language(saved, draft, "ES", required_correction=required)
    assert checked["review_placeholder"] and checked["review_status"] == "pending"
    assert checked["citations"] is saved["citations"] and checked["dimensions"] == draft["dimensions"]
    assert checked["title"] == "Fragmento de la fuente"
    ask = Mock()
    assert enforce_note_language([checked], _reader("ES", ask), offline=True) == [checked]
    ask.assert_not_called()
    assert saved == saved_before
