"""One source and scripted local workers exercising the offline command."""
from contextlib import contextmanager
import json
import sys

import pytest

from backend.tests.test_reading_shadow import inputs, proposal, vote
import reading_shadow_run as runner


def sample(tmp_path):
    pdf, receipt, raw, checks = inputs(tmp_path)
    records, events = [], []
    for i, (role, text) in enumerate([("read", raw), ("review", json.dumps(checks))]):
        events.append(dict(role=role))
        records.append(dict(role=role, response=runner.fingerprint(text)))
        runner.save(tmp_path / f"{i:02}.json", dict(records[i], text=text))
    receipt["trace"] = events
    seal = runner.fingerprint(receipt)
    runner.save(tmp_path / "result.json", dict(receipt, seal=seal))
    runner.save(tmp_path / "trace.json", records)
    return dict(pdf=str(pdf), run=str(tmp_path), binding=runner.fingerprint([seal, records, False]), legacy=False)


def test_locked_source_and_response(tmp_path):
    spec = sample(tmp_path)
    assert len(runner.restore(spec).flags) == 1
    for extra in [dict(legacy=True), dict(assessment={}), dict(binding="stale")]:
        with pytest.raises(ValueError):
            runner.restore(spec | extra)
    path = tmp_path / "01.json"
    path.write_text(json.dumps(runner.read(path) | {"text": "replacement"}))
    with pytest.raises(ValueError, match="Changed recorded"):
        runner.restore(spec)


def test_cli_serializes_workers_and_seals_no_publication(tmp_path, monkeypatch):
    cohort = [sample(tmp_path)]
    manifest = tmp_path / "run.json"
    runner.save(manifest, cohort)
    for name in ("editor", "verifier"):
        model = tmp_path / name
        model.mkdir()
        (model / "config.json").write_text("{}")
        (model / "model.safetensors").write_text(name)
    out = tmp_path / "out"
    events = []

    @contextmanager
    def local(python, model):
        events.append("start " + model.name)
        yield vote if model.name == "verifier" else lambda *_: proposal()
        events.append("stop " + model.name)

    monkeypatch.setattr(runner, "local_model", local)
    monkeypatch.setattr(sys, "addaudithook", lambda _: None)
    monkeypatch.setattr(runner.os, "umask", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["replay", sys.executable, str(tmp_path / "editor"), str(tmp_path / "verifier"),
                                     str(manifest), str(out), "--binding", runner.fingerprint(cohort)])
    runner.main()
    assert events == ["start editor", "stop editor", "start verifier", "stop verifier"]
    report = runner.read(out / "shadow.json")
    seal = report.pop("seal")
    assert seal == runner.fingerprint(report)
    assert report["results"][0]["issues"] == [] and report["results"][0]["automatic_approval"] is False
    assert "SECRET" not in json.dumps(report)
    with pytest.raises(FileExistsError):
        runner.main()
    (tmp_path / "verifier" / "model.safetensors").write_text("editor")
    with pytest.raises(ValueError, match="independent"):
        runner.main()
    assert runner.replay(cohort, out, seal) == report["results"]
    with pytest.raises(ValueError, match="Different shadow report"):
        runner.replay(cohort, out, "unrelated")
    with pytest.raises(ValueError, match="duplicate cohort"):
        runner.replay(cohort * 2, out, seal)
    monkeypatch.setattr("backend.services.reading_shadow_plan.PLAN", "different instructions")
    with pytest.raises(ValueError, match="changed replay"):
        runner.replay(cohort, out, seal)
    (out / "editor" / "0000.json").unlink()
    with pytest.raises(ValueError, match="inventory"):
        runner.replay(cohort, out, seal)
    assert len(events) == 4


def test_replay_does_not_convert_a_changed_response_to_abstention(tmp_path):
    row = dict(request=runner.fingerprint(["task", {}]), response=runner.fingerprint("original"))
    runner.save(tmp_path / "0000.json", dict(row, text="changed"))
    with pytest.raises(ValueError, match="changed replay"):
        with runner.playback(tmp_path, [row]) as ask:
            with pytest.raises(ValueError, match="Different response"):
                ask("task", {})
