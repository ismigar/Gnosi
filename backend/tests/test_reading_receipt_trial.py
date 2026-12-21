"""Synthetic regressions for offline sentence selection."""
import pytest

from backend.services.reading_receipt_trial import _aligned, _match, _pick, _pool


@pytest.mark.parametrize("source,paraphrase", [
    ("El curs inclou no només lectura sinó també debat.", "El curs inclou lectura i debat."),
    ("El curso ofrece no solo música sino también teatro.", "El curso ofrece música y teatro."),
    ("We offer not only tea but also coffee.", "We offer tea and coffee."),
    ("L’oficina obre cada dia.", "L'oficina obre cada dia."),
])
def test_restore_only_complete_equivalent_source(source, paraphrase):
    pool = [dict(page=3, quote=source)]
    assert _aligned(paraphrase, pool) == source
    assert _aligned(paraphrase, pool * 2) == paraphrase
    partial = paraphrase.rsplit(" ", 1)[0] + "."
    assert _aligned(partial, pool) == partial


def test_restriction_and_changed_values_remain_blocked():
    pool = [dict(page=3, quote="The museum opens only on Friday at 16 hours.")]
    assert not _match("The museum opens on Friday at 16 hours.", pool)
    assert not _match("The museum opens only on Friday at 19 hours.", pool)
    for ids in ([], [0], [True], [-1], [2]):
        with pytest.raises(ValueError):
            _pool(ids, pool)


def test_select_intact_evidence_over_an_unsupported_alternative():
    line = "El museu podria obrir les portes durant la tardor."
    pool = [dict(page=1, quote=line)]
    options = [dict(title="El museu", pool=pool, source=i, body=body)
               for i, body in enumerate([line.replace("podria obrir", "obrirà"), line, line])]
    result = _pick(options, pool, {1})
    assert [r["text"] for r in result] == [line]
    assert result[0]["citations"] == pool
    assert not _pick(options, pool, {2})


def test_dependent_sentence_keeps_its_antecedent():
    from backend.services.reading_receipt_trial import _options
    first = "La directora saluda els alumnes de música."
    second = "Alhora, els presenta el nou professor."
    pool = [dict(page=1, quote=x) for x in (first, second)]
    candidate = dict(body=first + " " + second, source="original", pool=pool, title="")
    options = _options(candidate, {1})
    assert [o["text"] for o in options] == [candidate["body"]]
    assert not _options(dict(candidate, body=second), {1})
    assert not _options(dict(candidate, body=first + " Arriba en Joan. " + second), {1})


def test_unrelated_aside_and_repeated_sentences_are_not_selected():
    first = "El museu conserva instruments de corda del segle passat."
    second = "Els instruments de vent provenen del conservatori municipal."
    aside = "Els jardiners han plantat arbres al carrer principal."
    pool = [dict(page=1, quote=x) for x in (first, second, aside)]
    candidates = [dict(body=x, title="", source="draft", pool=pool) for x in (first, first, second, aside)]
    assert {x["text"] for x in _pick(candidates, pool, {1})} == {first, second}


def test_missing_speaker_needs_a_primary_source():
    from backend.services.reading_receipt_sources import _attributions
    line = 'Marta Serra diu «cal esperar».'
    pool = [dict(page=4, quote=line)]
    candidates = [dict(body=line, pool=pool)]
    assert _attributions(candidates, [], {4}) == pool
    assert not _attributions(candidates, [], {7})
    assert not _attributions(candidates, [dict(text=line)], {4})
    assert not _attributions([dict(body=line, pool=[])], [], {4})


def test_original_uses_exact_span_even_when_earlier_clause_reverses_roles():
    from backend.services.reading_local_trial import _spans
    inverse = "Els alumnes de música saluden la directora."
    first = "La directora saluda els alumnes de música."
    second = "Alhora, els presenta el nou professor."
    text = " ".join((inverse, first, second))
    pool = _spans(dict(text=text, locator=dict(page=1)))
    item = dict(body=text, source="original", pool=pool, title="")
    picks = _pick([item], pool, {1})
    assert [c["quote"] for c in picks[0]["citations"]] == [first, second]
    assert not _pick([dict(item, pool=[pool[0], pool[2]])], pool, {1})
