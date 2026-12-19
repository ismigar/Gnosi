"""Regression cases for filtering, review obligations and remaining cost."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.domains.llm_wiki import pre_review_consolidation as pre
from backend.domains.llm_wiki import semantic_review_findings as findings
from backend.domains.llm_wiki.review_selection import selected_passages
from backend.domains.llm_wiki.semantic_review import review_material
from backend.services import reading_review_forecast as forecast
from backend.services.agent_cancellation import AgentTurnCancelled
from backend.services.reading_budget import ReadingBudgetError
from backend.tests.test_pre_review_consolidation import _fake_engine
from backend.tests.test_semantic_review_parallel import prepared


def test_seven_distinct_findings_keep_their_own_passages():
    engine, *_ = prepared(count=7)
    _, entries, targets = review_material(engine.reader, engine.state["plans"])
    batch = SimpleNamespace(key="group", checkpoint_owners=(), offset=0, targets=targets, payload={})
    issues = [f"note_{n}: different issue {n}" for n in range(1, 8)]
    findings.defer_review(engine, batch, findings.ReportedJointIssues(issues, "Check sources"), set(), None)
    pending = engine.state["pending_review_groups"]
    assert findings.scoped_offsets(pending["group"]) == set(range(7))
    assert all(findings.disputed_pdf("pdf", i, pending) for i in range(len(entries)))


def test_manual_only_pdf_forecast_excludes_twenty_calls(monkeypatch):
    engine, *_ = prepared(count=10, size=1)
    for chunk in engine.reader.chunks:
        chunk["kind"] = "pdf"
    state = engine.state
    state["autonomous_units"] = True
    _, entries, targets = review_material(engine.reader, state["plans"])
    keys = forecast.ReviewCheckpointKeys(entries, [t[4] for t in targets])
    pending = state["pending_review_groups"] = {}
    for i in range(10):
        key = keys.key(i, 1)
        pending[key] = dict(offset=i, size=1, prior_findings=["note_1: Check claim."], manual_review_key=key)
    monkeypatch.setattr(forecast, "review_layout_locations", lambda *_: {})
    monkeypatch.setattr("backend.services.llm_wiki_pdf_annotations.reading_citation_issues", lambda *_: [[] for _ in entries])
    assert forecast._known(engine.reader, state, "reviewer") == (0, {})
    for row in pending.values():
        del row["manual_review_key"]
    assert forecast._known(engine.reader, state, "reviewer")[0] == 20


@pytest.mark.parametrize("error", [AgentTurnCancelled(), ReadingBudgetError(), RuntimeError("reading_estimate_changed")])
def test_interrupt_stops_filter_immediately(monkeypatch, error):
    engine = _fake_engine()
    worker = SimpleNamespace(ask=Mock(side_effect=error), models=[])
    monkeypatch.setattr(pre, "reading_worker", lambda _: worker)
    with pytest.raises(type(error)):
        pre.consolidate_overdense_plans(engine, "Map")
    assert worker.ask.call_count == 1
    assert not engine.state.get("pre_review_consolidated")


def test_luna_cannot_delete_all_drafts(monkeypatch):
    engine = _fake_engine(notes_per_chunk=3)
    initial = deepcopy(engine.state["plans"])
    def propose(key, phase, payload, validate, schema):
        answer = {"keep": [], "merge": [], "drop": [
            {"note": i, "reason": "Too many notes in this section."} for i in (1, 2, 3)]}
        validate(answer)
        return answer
    monkeypatch.setattr(pre, "reading_worker", lambda _: SimpleNamespace(ask=propose, models=[]))
    pre.consolidate_overdense_plans(engine, "Map")
    assert engine.state["plans"] == initial
    assert selected_passages(engine.reader.chunks, engine.state, "balanced") == {f"s-{i}" for i in range(4)}
    assert len(engine.state["consolidation_history"]["chunk-0"]["proposal"]["drop"]) == 3


def test_duplicate_text_at_distinct_offsets_keeps_both_sources():
    notes = [{"citations": [{"segment_id": "s", "quote": "same text", "source_locator": {"char_start": i, "char_end": i+9}}]}
             for i in (1, 15)]
    assert len(pre._union_citations(notes, [1, 2])) == 2


def test_resuming_a_disputed_review_never_reshapes_its_draft_indices():
    engine = _fake_engine()
    engine.state["pending_review_groups"] = {"unresolved": {"offset": 1, "size": 1}}
    assert not pre.should_consolidate(engine)


def test_merge_checkpoint_recovers_exact_original_and_is_idempotent(monkeypatch):
    engine = _fake_engine(notes_per_chunk=3)
    initial = deepcopy(engine.state["plans"])
    def propose(key, phase, payload, validate, schema):
        answer = {"keep": [3], "merge": [{"into": 1, "absorb": [2], "title": "Merged", "body_md": "Body."}], "drop": []}
        validate(answer)
        return answer
    ask = Mock(side_effect=propose)
    monkeypatch.setattr(pre, "reading_worker", lambda _: SimpleNamespace(ask=ask, models=[]))
    pre.consolidate_overdense_plans(engine, "Map")
    engine.state = deepcopy(engine.state)
    pre.consolidate_overdense_plans(engine, "Map")
    assert ask.call_count == 4
    restored = {key: item["original"] for key, item in engine.state["consolidation_history"].items()}
    assert restored == initial
    assert all(len(plan["notes"]) == 2 for plan in engine.state["plans"].values())


def test_manual_joint_passage_is_not_priced_again_as_a_sample():
    from backend.domains.llm_wiki.review_selection import passage_occurrence
    from backend.services.reading_semantic_estimate import independent_work

    engine, *_ = prepared(count=1)
    chunk, = engine.reader.chunks
    occurrence = passage_occurrence(chunk, chunk["segments"][0])
    state = {"pending_review_groups": {"g": {"manual_review_key": "g", "passages": {occurrence: {}}}}}
    assert independent_work([chunk], state, "reviewer") == (set(), set(), 0)
    del state["pending_review_groups"]["g"]["manual_review_key"]
    assert independent_work([chunk], state, "reviewer")[1] == {occurrence}
