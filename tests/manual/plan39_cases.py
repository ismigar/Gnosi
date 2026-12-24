"""Contract checks for the frozen decision inventory, without private books."""

import json
from hashlib import sha256

import pytest

import plan39


def test_frozen_plan_rejects_an_edited_copy(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"dispatch": False}))
    monkeypatch.setitem(plan39.FROZEN, path.name, sha256(path.read_bytes()).hexdigest())
    assert not plan39.read(path.name)["dispatch"]
    path.write_text(json.dumps({"dispatch": True}))
    with pytest.raises(ValueError):
        plan39.read(path.name)


def test_pdf_selection_cannot_split_arms():
    for source in plan39.PDF:
        decisions = [
            plan39.decision(dict(run=arm + "-" + source, source=source, parent=None))
            for arm in "AB"
        ]
        assert decisions[0] == decisions[1]


def test_simulated_parent_does_not_replace_pilot_control():
    def group(run, parent=None):
        return plan39.decision(dict(run=run, source=run.split("-")[1], parent=parent))[0]

    assert group("B-pilot") == group("B-short") == "optional"
    assert group("B-first", "B-short") == group("A-last", "A-short") == "simulation"
    with pytest.raises(KeyError):
        group("A-unknown")
