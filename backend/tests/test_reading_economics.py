"""Offline forecast, optional-work and trace reconciliation regressions."""
from copy import deepcopy
import json
import sqlite3
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import pre_review_consolidation as stage
from backend.services import consolidation_cost, reading_book_metrics, reading_calibration
from backend.services.reading_progress import coverage, forecast
from backend.services.reading_review_forecast import allocate
from backend.tests.test_consolidation_sources import _fake_engine, _worker
from backend.tests.test_resource_reading_improvements import SemanticReader, _audit, attach_reviewer, setup


@pytest.mark.parametrize("price,expected", [(None, 5), (0., 5), (-.03, 5), (.03, 12)])
def test_stop_optional_calls_without_positive_return(monkeypatch, price, expected):
    engine = _fake_engine(chunks_count=12, notes_per_chunk=3)
    calls = _worker(monkeypatch, True)
    monkeypatch.setattr(consolidation_cost, "_forecast", lambda *_: price)
    stage.consolidate_overdense_plans(engine, "")
    assert len(calls) == expected
    assert sum(len(plan["notes"]) for plan in engine.state["plans"].values()) == 36 - expected
    assert all(len(item["original"]["notes"]) == 3 for item in engine.state["consolidation_history"].values())


def test_complete_text_plans_use_actual_review_windows_and_respect_resume():
    reader, calls, _ = setup(count=24)
    attach_reviewer(reader, _audit)
    engine = SemanticReader(reader)
    overview = engine.overview()
    engine.extract(overview)
    notes = engine.note_map()
    original = deepcopy(engine.state)
    for width in (1, 2, 4):
        engine.state = deepcopy(original)
        for plan in engine.state["plans"].values():
            plan["notes"] = [dict(n, title=n["title"] + f" Part {i}") for n in plan["notes"] for i in range(width)]
        def estimate():
            return allocate(reader, reader.dependencies.reviewer, engine.state, 99, "", .28, [])[0]
        planned = estimate()
        offset = len(calls)
        engine.review(overview, notes)
        assert planned == sum(c["phase"] == "verify" for c in calls[offset:]) > 0
        assert estimate() == 0


@pytest.mark.parametrize("audits", [0, 1, 2, 100])
def test_first_audit_does_not_consume_outstanding_reserve(audits):
    plan = dict(quoted_usd=10., calls=100, phases=dict(overview=1, interpretation=9, review=10, independent_review=80),
                audit_usd=8., audit_passages=100, joint_usd=1., joint_calls=10, before_usd=0.,
                chunks=0, reviewed=0, audits=0, synthesis=1)
    job = dict(chunks_total=10, chunks_done=10, review_total=20, review_done=20, reading_audits=audits)
    result = forecast(job, dict(spent_usd=.6 + audits * .08, reserved_usd=0, remaining_usd=6), plan)
    assert result["forecast_warning"] == (audits != 100)
    assert result["forecast_remaining_usd"] == pytest.approx((100 - audits) * .079 + .1)


def test_trace_must_resolve_once_before_calibration(tmp_path):
    path = tmp_path / "jobs" / "j.json"
    path.parent.mkdir()
    path.write_text(json.dumps(dict(job_id="j", budget_id="b")))
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db:
        db.execute("CREATE TABLE usage_calls(id,run_id,provider,model_id,user_id,workspace_id,input_tokens,cached_tokens,status)")
        db.execute("CREATE TABLE reading_reservations(call_id,budget_id,reported_usd)")
        for i in (1, 2):
            db.execute("INSERT INTO usage_calls VALUES (?,?,'f','m','me','w',100,0,'completed')", (i, i))
            db.execute("INSERT INTO reading_reservations VALUES (?,'b',?)", (i, .3))

    def cost():
        stats = reading_book_metrics.report(path, tmp_path, scope=("me", "w", "v"))
        return reading_calibration.finalized(dict(risk=False, checked=1, attempts=1, merged=0), stats, 2)

    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("CREATE TABLE agent_runs(run_id,user_id,workspace_id,vault_path,payload,request)")
        db.execute("INSERT INTO agent_runs VALUES ('j','me','w','v','{}','{}')")
        for i, phase in [(1, "consolidate"), (2, "source-synthesis"), (2, "source-synthesis")]:
            request = json.dumps(dict(input=json.dumps(dict(phase=phase))))
            db.execute("INSERT INTO agent_runs VALUES (?,'me','w','v',?,?)", (i, json.dumps(dict(parent_run_id="j")), request))
            db.commit()
            if db.execute("SELECT COUNT(*) FROM agent_runs WHERE run_id=2").fetchone()[0] == 1:
                assert cost()["usd_per_published"] == pytest.approx(.3)
            else:
                assert cost()["settled_usd"] is None and cost()["loss"] is None
        db.execute("DELETE FROM agent_runs WHERE rowid=(SELECT MAX(rowid) FROM agent_runs)")
        db.execute("UPDATE agent_runs SET vault_path='other' WHERE run_id=2")
        db.commit()
        assert cost()["settled_usd"] is None
        db.execute("UPDATE agent_runs SET vault_path='v' WHERE run_id=2")
        db.execute("UPDATE agent_runs SET user_id='other' WHERE run_id=2")
        db.commit()
        assert cost()["settled_usd"] is None
        db.execute("UPDATE agent_runs SET user_id='me' WHERE run_id=2")
        db.commit()
        assert cost()["settled_usd"] == pytest.approx(.6)


def test_one_unavoidable_reader_window_needs_no_pilot(monkeypatch):
    engine = _fake_engine(chunks_count=4, notes_per_chunk=3)
    engine.reader.job_id = "book"
    engine.deps.reviewer = SimpleNamespace(identity="revision")
    monkeypatch.setattr(consolidation_cost, "_windows", lambda *_: {"reader": 1, "specialist": 0})
    calls = _worker(monkeypatch, True)
    originals = deepcopy(engine.state["plans"])
    stage.consolidate_overdense_plans(engine, "")
    assert not calls and engine.state["plans"] == originals


def test_consolidated_reader_frames_remain_in_live_forecast():
    state = dict(plans={"s": {"notes": [{}, {}, {}]}}, pre_review_consolidated=True,
                 consolidation_economics={"after": {"reader": 2, "specialist": 1}})
    job = dict(chunks_done=1, chunks_total=1, **coverage(state))
    plan = dict(quoted_usd=1., before_usd=0., reader_frame_usd=.6, joint_usd=.5)
    result = forecast(job, dict(spent_usd=.2, remaining_usd=1.5), plan)
    assert result["forecast_warning"] and result["forecast_remaining_usd"] == pytest.approx(1.7)
