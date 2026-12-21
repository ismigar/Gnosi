"""Consolidation regressions with no network calls."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import pre_review_consolidation as stage
from backend.domains.llm_wiki.audit_groups import review_passages
from backend.domains.llm_wiki.consolidation_sources import unique_drafts
from backend.services import consolidation_cost, reading_book_metrics
from backend.tests.test_pre_review_consolidation import _fake_engine, _make_note


def test_exact_duplicates_do_not_trigger_calls(monkeypatch):
    engine = _fake_engine(notes_per_chunk=2)
    for plan in engine.state["plans"].values():
        plan["notes"].append(dict(reversed(list(plan["notes"][0].items()))))
    monkeypatch.setattr(stage, "reading_worker", lambda _: pytest.fail("unnecessary call"))
    assert not stage.should_consolidate(engine)
    stage.consolidate_overdense_plans(engine, "")
    assert all(len(p["notes"]) == 2 for p in engine.state["plans"].values())
    counts = reading_book_metrics._counts(engine.state, {})
    assert counts["exact_duplicates"] == 4 and counts["extracted"] == 12
    a = _make_note(1, "s")
    b = deepcopy(a)
    b["citations"][0]["source_locator"] = {"char_start": 42}
    assert len(unique_drafts({"notes": [a, b, dict(a, dimensions={})]})) == 3


def _worker(monkeypatch, merge):
    calls = []

    def ask(key, phase, payload, validate, schema):
        calls.append(key)
        answer = dict(keep=[3] if merge else [1, 2, 3], drop=[],
                      merge=[dict(into=1, absorb=[2], title="Merged", body_md="Both ideas.")] if merge else [])
        validate(answer)
        return answer

    monkeypatch.setattr(stage, "reading_worker", lambda _: SimpleNamespace(ask=ask, models=[]))
    return calls


@pytest.mark.parametrize("ambiguous", [False, True])
def test_cross_segment_audit_sees_merged_note_only_with_unique_binding(monkeypatch, ambiguous):
    engine = _fake_engine(notes_per_chunk=3)
    engine.state["claim_memory"] = 3
    chunk = engine.reader.chunks[0]
    chunk.update(origin_id="book", segments=[dict(id="s-0", text="Exact quote 1 Exact quote 3", locator={"page": 1}),
                                             dict(id="second", text="Exact quote 2", locator={"page": 2})])
    plan = engine.state["plans"]["chunk-0"]
    plan["notes"][1] = _make_note(2, "second")
    plan["coverage"].append(dict(segment_id="second", reason="interpreted"))
    if ambiguous:
        plan["notes"][2]["citations"].extend(plan["notes"][1]["citations"])
    _worker(monkeypatch, True)
    stage.consolidate_overdense_plans(engine, "")
    saved = engine.state["plans"]["chunk-0"]
    if ambiguous:
        assert saved == plan
        return
    assert saved["coverage"][1]["unit_anchor"] == ["chunk-0", "s-0", {"page": 1}]
    case = next(c for c in review_passages(engine, [(chunk, saved)]) if c.primary["id"] == "second")
    assert "Both ideas." in case.retained_context and not case.drafts


def test_unproductive_pilot_keeps_all_drafts(monkeypatch):
    engine = _fake_engine(chunks_count=12, notes_per_chunk=3)
    calls = _worker(monkeypatch, False)
    stage.consolidate_overdense_plans(engine, "")
    assert len(calls) == 5
    assert all(len(p["notes"]) == 3 for p in engine.state["plans"].values())


def test_induced_checks_can_reverse_the_saving(monkeypatch, tmp_path):
    from backend.services import agent_execution_scope, llm_wiki_storage
    engine = _fake_engine(chunks_count=12, notes_per_chunk=3)
    engine.reader.job_id = "pilot"
    calls = _worker(monkeypatch, True)
    scope = SimpleNamespace(user_id="me", workspace_id="w", vault_path="v")
    monkeypatch.setattr(agent_execution_scope, "current_scope", lambda: scope)
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: tmp_path)
    monkeypatch.setattr(reading_book_metrics, "resolve_data_dir", lambda **kw: tmp_path)
    plan = dict(joint_usd=.36, audit_usd=.20, audit_passages=10)
    monkeypatch.setattr(reading_book_metrics, "_lineage", lambda _: ([dict(reading_plan=plan)], {}))
    paid = [dict(phase="consolidate", calls=5, unsettled=0, settled_usd=.02)]
    monkeypatch.setattr(reading_book_metrics, "_usage", lambda *args: paid)
    stage.consolidate_overdense_plans(engine, "")
    sample = engine.state["consolidation_economics"]
    assert sample["pilot_net_usd"] < 0 and len(calls) == 5
    assert len(engine.state["plans"]["chunk-5"]["notes"]) == 3
    usage = paid + [dict(phase="source-audit-batch", settled_usd=.06), dict(phase="source-repair", settled_usd=.03)]
    assert consolidation_cost.downstream_cost(usage, sample) == pytest.approx(.09 * 5 / 6)
