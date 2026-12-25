"""Run alongside replay_holdout36 with the offline trial dependencies."""
import pytest

import replay_holdout36 as trial


def test_preserve_failure_without_invoking_local_model(monkeypatch):
    initial = {"blocked": "Missing draft"}
    monkeypatch.setattr(trial.replay_holdout35, "reproduce", lambda *args: initial)

    def fail(*args):
        raise ValueError("Incomplete evidence")

    monkeypatch.setattr(trial.recover_holdout, "recover", fail)
    result = trial.replay("test", {}, {}, {}, None)
    assert result == {"initial": initial, "blocked": ["Incomplete evidence"]}


def test_changed_replay_is_not_frozen(tmp_path, monkeypatch):
    monkeypatch.setattr(trial.sys, "addaudithook", lambda hook: None)
    monkeypatch.setattr(trial, "sources", lambda: ({"test": {}}, {"test": {}}, {}))
    monkeypatch.setattr(trial, "reviewer", lambda m: trial.whole_page_trial())
    monkeypatch.setattr(trial, "replay", lambda *args: {"blocked": ["Changed"]})
    expected = {"inputs": trial.fingerprint([{"test": {}}, {}]), "results": {"test": "prior"}}
    monkeypatch.setattr(trial, "read", lambda _: expected)
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="Changed trial outcomes"):
        trial.main(out, freeze="manifest")
    assert not (out / "freeze.json").exists()
