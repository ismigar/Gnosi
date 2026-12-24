"""Offline recovery regressions, with no private samples or model downloads."""

import pytest
import editorial_recovery
from replay_editor37 import improves


@pytest.mark.parametrize(
    "changes",
    [
        dict(losses=["Different"]),
        dict(support="NO"),
        dict(extractive=True),
        dict(page=2),
        dict(response="NO"),
        dict(losses=["Missing"], pending=True),
    ],
)
def test_do_not_trade_one_loss_for_another(changes):
    original = dict(page=1, losses=["Missing"], pending=True)
    fixed = dict(page=1, support="YES", response="YES", extractive=False, losses=[], pending=False)
    assert improves(original, fixed)
    assert not improves(original, dict(fixed, **changes))


def test_recover_complete_paid_sentences_without_discarding_notes():
    a = "El fred transforma en gel l’aigua de la font."
    b = "La font es troba al costat del camí."
    edit = dict(
        title="La font",
        body_md=b,
        citations=[
            dict(page=1, quote="El fred glaça l’aigua que surt de la font i la transforma en gel."),
            dict(page=1, quote=b),
        ],
    )
    claim = a + " (1, 2) " + b
    review = dict(losses=[claim], extractive=False)
    options = list(editorial_recovery.variants(edit, review, "", [claim], []))
    assert any(n["body_md"] == b + " " + a for n in options)
    assert all(n["citations"] == edit["citations"] and n["body_md"].startswith(b) for n in options)
    assert edit["body_md"] == b


def test_concatenated_excerpts_do_not_resolve_an_extractive_page():
    a = "El fred transforma en gel l’aigua de la font."
    b = "La font es troba al costat del camí."
    edit = dict(
        title="La font", body_md=b, citations=[dict(page=1, quote=a), dict(page=1, quote=b)]
    )
    review = dict(losses=[a], extractive=True)
    for text in [b + " " + a, b + " “" + a + "”", b + " «" + a + "»"]:
        assert not editorial_recovery.has_explanation(text, edit["citations"])
    assert not list(editorial_recovery.variants(edit, review, a, [a], []))


def test_unrecognized_generated_words_are_not_source_terms(monkeypatch):
    monkeypatch.setattr(
        editorial_recovery, "unknown_words", lambda words: set(words) & {"procesament", "callback"}
    )
    lines = ["El callback registra la petició.", "El procesament falla."]
    assert editorial_recovery.clean_prose(lines, ["A callback records the request."]) == lines[:1]


def test_missing_local_dictionary_fails_closed(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(editorial_recovery.subprocess, "run", missing)
    assert not editorial_recovery.clean_prose(["Proposta amb neologismes."], [])
