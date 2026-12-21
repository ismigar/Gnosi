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
