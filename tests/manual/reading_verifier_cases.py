"""Synthetic controls for the same verifier used by the shadow comparison."""
from contextlib import contextmanager
from copy import deepcopy
import json
import sys

import pytest

from backend.services.reading_shadow_context import statements
from reading_shadow_run import fingerprint as digest, read, save
import reading_verifier_run as run
from reading_verifier_score import diagnostic, score, validate_pairs


def sample(bad="The flag does not move."):
    items = []
    for text in ("The flag moves.", bad):
        note = dict(title="The flag", body_md=text, thesis=["The flag moves."])
        items.append(dict(original=note, candidate=note, source="The flag moves."))
    pair = dict(scenario="blind", mechanism="contrast", language="en", history="unchanged", field="body_md",
                faithful=digest(items[0]), unsupported=digest(items[1]))
    return items, [pair]


def vote(task, data):
    if "claim" in data:
        assert set(data) == {"claim", "passages", "form"}
        assert "blind" not in task + json.dumps(data)
        return json.dumps(dict(relation="supported", evidence=["E1"]))
    assert set(data) == {"original", "candidate", "source"}
    assert "blind" not in task + json.dumps(data)
    return json.dumps(dict(retained=True, faithful=True, proof={k: ["S1"] for k in data["candidate"]}))


def test_rule_rescues_a_false_vote_and_labels_cannot_steer_it():
    items, key = sample()
    calls = []

    def spy(task, data):
        calls.append((task, data))
        return vote(task, data)

    run.validate(items, digest(items))
    answers = run.evaluate(items, spy)
    report = score(items, answers, key, digest(key))["metrics"]["all"]
    assert report["model"]["false_pass"] == 1
    assert report["note"]["distinguished"] == 1
    assert report["note"]["false_pass"] == 0
    key[0]["faithful"], key[0]["unsupported"] = key[0]["unsupported"], key[0]["faithful"]
    first = calls.copy()
    assert len(first) == 5
    assert run.evaluate(items, spy) == answers and calls == first + first
    assert score(items, answers, key, digest(key))["metrics"]["all"]["note"]["false_pass"] == 1


@pytest.mark.parametrize("bad", ["missing", "extra", "reference", "boolean", "malformed"])
def test_abstention_never_counts_as_detection(bad):
    items, key = sample()

    def corrupt(task, data):
        if "claim" in data:
            return vote(task, data)
        row = json.loads(vote(task, data))
        if bad == "missing":
            row["proof"].pop("title.1")
        if bad == "extra":
            row["proof"]["new"] = ["S1"]
        if bad == "reference":
            row["proof"]["body.1"] = ["S2"]
        if bad == "boolean":
            row["faithful"] = "true"
        return "?" if bad == "malformed" else json.dumps(row)

    metrics = score(items, run.evaluate(items, corrupt), key, digest(key))["metrics"]["all"]
    assert metrics["pairs"] == 1 and metrics["note"]["distinguished"] == 0
    assert metrics["note"]["faithful_abstain"] == metrics["note"]["unsupported_abstain"] == 1


def test_rejection_elsewhere_does_not_hide_a_missed_claim():
    items, _ = sample("A visitor painted the flag.")

    def reject(task, data):
        if "claim" in data:
            return vote(task, data)
        row = json.loads(vote(task, data))
        row["proof"]["title.1"] = []
        return json.dumps(row)

    result = diagnostic(items[1], run.evaluate(items, reject)[1], "body_md")
    assert result["note"] is False and result["target"] is True


@pytest.mark.parametrize("fault", ["wrong_field", "mixed", "twice", "history", "absent", "key"])
def test_comparison_requires_exact_partitions(fault):
    items, key = sample()
    if fault == "wrong_field":
        key[0]["field"] = "title"
    if fault == "mixed":
        items[1]["source"] = "A different source."
        key[0]["unsupported"] = digest(items[1])
    if fault == "twice":
        key *= 2
    if fault == "history":
        key[0]["history"] = "revised"
    if fault == "absent":
        items.append(sample("Another note.")[0][1])
    with pytest.raises(ValueError):
        validate_pairs({digest(x): x for x in items}, key, "changed" if fault == "key" else digest(key))


def test_rejects_mixed_inference_and_scoring_inputs():
    items, key = sample()
    for data in ([dict(items[0], **key[0])], [items[0], items[0]], []):
        with pytest.raises(ValueError):
            run.validate(data, digest(data))
    contaminated = deepcopy(items)
    contaminated[0]["candidate"]["score"] = True
    with pytest.raises(ValueError):
        run.validate(contaminated, digest(contaminated))


def test_cli_seal_and_strict_offline_replay(tmp_path, monkeypatch):
    items, _ = sample()
    source = tmp_path / "input.json"
    save(source, items)
    out = tmp_path / "archive"
    calls = []

    @contextmanager
    def worker(python, model):
        calls.append(model)
        yield vote

    monkeypatch.setattr("reading_shadow_run.local_model", worker)
    monkeypatch.setattr(sys, "addaudithook", lambda _: None)
    monkeypatch.setattr(run.os, "umask", lambda _: None)
    monkeypatch.setattr(run, "identity", lambda _: {"model": "locked"})
    args = ["measure", sys.executable, "local", str(source), str(out), "--binding", digest(items),
            "--model-id", "other"]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(ValueError, match="weights"):
        run.main()
    args[-1] = "locked"
    run.main()
    report = read(out / "audit.json")
    assert run.replay(items, out, report["seal"]) == report["results"]
    assert len(calls) == 1
    with pytest.raises(ValueError, match="audit"):
        run.replay(items, out, "other")
    with pytest.raises(ValueError, match="inputs"):
        run.replay(items[::-1], out, report["seal"])
    with pytest.raises(FileExistsError):
        run.main()
    file = out / "responses" / "0001.json"
    record = read(file)
    record["text"] = json.dumps(dict(proof={k: [] for k in statements(items[1]["candidate"])}))
    file.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="replay"):
        run.replay(items, out, report["seal"])
    assert len(calls) == 1
