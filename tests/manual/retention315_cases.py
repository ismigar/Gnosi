import pytest

import retention315


def test_replay_binds_answer_and_excludes_unrelated_archives(tmp_path, monkeypatch):
    known = tmp_path / "Etapa-3.7/local"
    known.mkdir(parents=True)
    (known / "claim.json").write_text('"NO"')
    monkeypatch.setattr(retention315, "ARCHIVE", retention315.fingerprint({"claim": ["NO"]}))
    unrelated = tmp_path / "Etapa-3.99/local"
    unrelated.mkdir(parents=True)
    (unrelated / "extra.json").write_text('"YES"')
    assert retention315.load_votes(tmp_path) == {"claim": {"NO"}}
    (known / "claim.json").write_text('"YES"')
    with pytest.raises(ValueError, match="archive"):
        retention315.load_votes(tmp_path)
