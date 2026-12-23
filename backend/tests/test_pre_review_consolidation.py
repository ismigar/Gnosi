"""Regression tests for cheap pre-review consolidation and disputed omission."""
from __future__ import annotations

from types import SimpleNamespace
import pytest

from backend.domains.llm_wiki.pre_review_consolidation import (
    _apply_consolidation,
    _consolidate_schema,
    _validate_consolidation,
    consolidate_overdense_plans,
    should_consolidate,
)


def _make_note(idx: int, seg: str) -> dict[str, object]:
    return {
        "title": f"Idea {idx}",
        "body_md": f"Explanation of idea {idx}.",
        "source_segment_id": seg,
        "citations": [{"segment_id": seg, "quote": f"Exact quote {idx}"}],
        "dimensions": {"idea_type": ["Concept"]},
    }


def _fake_engine(granularity: str = "balanced", *, chunks_count: int = 4, notes_per_chunk: int = 4,
                 reviewer: object = object(), reviewed: bool = False, consolidated: bool = False):
    chunks = [{"id": f"chunk-{i}", "segments": [{"id": f"s-{i}", "text": f"Text {i}"}]} for i in range(chunks_count)]
    plans = {
        f"chunk-{i}": {
            "notes": [_make_note(j, f"s-{i}") for j in range(1, notes_per_chunk + 1)],
            "coverage": [{"segment_id": f"s-{i}", "reason": "interpreted"}],
        }
        for i in range(chunks_count)
    }
    state: dict[str, object] = {
        "plans": plans,
        "reviewed_groups": {"g1": {}} if reviewed else {},
        "pre_review_consolidated": consolidated,
    }
    reader = SimpleNamespace(
        granularity=granularity,
        chunks=chunks,
        models=[],
        title="Book",
        language="es",
    )
    saved = {"count": 0}
    return SimpleNamespace(
        reader=reader,
        deps=SimpleNamespace(reviewer=reviewer),
        state=state,
        save=lambda: saved.__setitem__("count", saved["count"] + 1),
    )


def test_should_consolidate_respects_granularity_density_and_guards():
    assert should_consolidate(_fake_engine("balanced", chunks_count=4, notes_per_chunk=3)) is True
    assert should_consolidate(_fake_engine("balanced", chunks_count=4, notes_per_chunk=2)) is False
    assert should_consolidate(_fake_engine("essential", chunks_count=4, notes_per_chunk=2)) is True
    assert should_consolidate(_fake_engine("exhaustive", chunks_count=4, notes_per_chunk=5)) is False
    assert should_consolidate(_fake_engine("balanced", chunks_count=4, notes_per_chunk=4, reviewer=None)) is False
    assert should_consolidate(_fake_engine("balanced", chunks_count=4, notes_per_chunk=4, reviewed=True)) is False
    assert should_consolidate(_fake_engine("balanced", chunks_count=4, notes_per_chunk=4, consolidated=True)) is False
    assert should_consolidate(_fake_engine("balanced", chunks_count=3, notes_per_chunk=5)) is False


def test_apply_consolidation_merges_unions_citations_and_records_drops():
    notes = [_make_note(1, "s-1"), _make_note(2, "s-1"), _make_note(3, "s-2"), _make_note(4, "s-3"), _make_note(5, "s-2")]
    plan = {
        "notes": notes,
        "coverage": [
            {"segment_id": "s-2", "reason": "interpreted"},
            {"segment_id": "s-3", "reason": "interpreted"},
        ],
    }
    decision = {
        "keep": [3],
        "merge": [{"into": 1, "absorb": [2], "title": "Combined 1+2", "body_md": "Cohesive synthesis."}],
        "drop": [
            {"note": 4, "reason": "Pure bibliographic entry"},
            {"note": 5, "reason": "Redundant metadata"},
        ],
    }
    schema = _consolidate_schema(5)
    _validate_consolidation(decision, schema, 5)
    _apply_consolidation(plan, notes, decision)
    assert len(plan["notes"]) == 2
    assert plan["notes"][0]["title"] == "Combined 1+2"
    assert plan["notes"][0]["source_segment_id"] == "s-1"
    assert [c["quote"] for c in plan["notes"][0]["citations"]] == ["Exact quote 1", "Exact quote 2"]
    assert plan["notes"][1]["title"] == "Idea 3"
    # s-2 still has retained note 3, so its coverage is preserved; s-3 is omitted without "Consolidated" prefix.
    assert plan["coverage"][0]["reason"] == "interpreted"
    assert plan["coverage"][1]["reason"] == "Omitted before review: Pure bibliographic entry"
    assert not plan["coverage"][1]["reason"].casefold().startswith("consolidated")


def test_validate_consolidation_rejects_boundary_excuse_in_drop_reason():
    schema = _consolidate_schema(2)
    decision = {"keep": [1], "merge": [], "drop": [{"note": 2, "reason": "Passage is truncated at the page break"}]}
    with pytest.raises(ValueError):
        _validate_consolidation(decision, schema, 2)


def test_consolidate_overdense_plans_checkpoints_and_is_fail_safe(monkeypatch):
    engine = _fake_engine("balanced", chunks_count=4, notes_per_chunk=3)
    calls = []

    class FakeWorker:
        models = ["gpt-5.6-luna"]

        def ask(self, key, phase, payload, validate, schema):
            calls.append((key, phase))
            if key.endswith("chunk-1"):
                raise ValueError("Transient invalid JSON")
            decision = {
                "keep": [3],
                "merge": [{"into": 1, "absorb": [2], "title": "Merged", "body_md": "Merged body."}],
                "drop": [],
            }
            validate(decision)
            return decision

    monkeypatch.setattr("backend.domains.llm_wiki.pre_review_consolidation.reading_worker", lambda _r: FakeWorker())
    consolidate_overdense_plans(engine, "Book overview")
    assert len(calls) == 4
    assert all(phase == "consolidate" for _, phase in calls)
    assert engine.state["pre_review_consolidated"] is True
    assert len(engine.state["plans"]["chunk-0"]["notes"]) == 2
    # Failed chunk retains all original notes untouched.
    assert len(engine.state["plans"]["chunk-1"]["notes"]) == 3


def test_intensified_merge_preserves_drafts_and_citations(monkeypatch):
    from copy import deepcopy

    engine = _fake_engine("balanced", chunks_count=4, notes_per_chunk=3)
    plans = engine.state["plans"]
    original = deepcopy(plans["chunk-0"]["notes"])

    class Worker:
        models = ["fake"]

        def ask(self, key, phase, payload, validate, schema):
            merge = dict(into=1, absorb=[2], title="Idea 1",
                         body_md="Only explanation of idea 1. Explanation of idea 2.")
            decision = dict(merge=[merge], keep=[3], drop=[])
            validate(decision)
            return decision

    monkeypatch.setattr("backend.domains.llm_wiki.pre_review_consolidation.reading_worker", lambda _r: Worker())
    consolidate_overdense_plans(engine, "Book overview")
    assert engine.state["plans"]["chunk-0"]["notes"] == original
    assert not engine.state.get("invalid_consolidations")
