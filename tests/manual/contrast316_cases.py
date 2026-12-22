import pytest

from contrast316 import contrast


def test_repeated_source_and_moved_evidence():
    text = "La flor és blava."
    result = contrast(text, text, [text + text, "X " + text], ["La flor.", text])
    assert [(h["segment"], h["start"]) for h in result["hits"]] == [(1, 0), (1, len(text)), (2, 2)]
    assert result["literal"] == result["quote_notes"] == [2]
    assert result["closest"] == (2, text)


def test_quote_presence_does_not_imply_target_coverage():
    quote = "El parc obre."
    result = contrast("El parc obre el diumenge.", quote, [quote], [quote])
    assert result["quote_notes"] == [1] and not result["literal"]


@pytest.mark.parametrize("quote", ["", " ", "El riu passa."])
def test_original_required(quote):
    with pytest.raises(ValueError):
        contrast("El riu passa.", quote, ["El riu no passa."], ["El riu passa."])


def test_pdf_normalization_preserves_negations_and_digits():
    from contrast316 import normalized
    assert normalized("ﬁns al 19\n74") == normalized("Fins al 1974")
    assert normalized("No el 1974") != normalized("El 1974")
    assert normalized("1974") != normalized("1975")


def test_unlisted_edition_cannot_shadow_manifest(tmp_path, monkeypatch):
    import json
    from contrast316 import editions, fingerprint

    freezes = {}
    for folder, value in [("early", "foreign"), ("late", "original")]:
        base = tmp_path / folder
        base.mkdir()
        (base / "book.json").write_text(json.dumps(value))
        manifest = {} if folder == "early" else {"results": {"book": fingerprint(value)}}
        (base / "freeze.json").write_text(json.dumps(manifest))
        freezes[folder] = fingerprint(manifest)
    monkeypatch.setattr("contrast316.FREEZES", freezes)
    assert editions(tmp_path) == {"book": "original"}
