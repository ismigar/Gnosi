"""Offline recovery, usage accounting and opt-out with disposable ledgers."""
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from backend.services import reading_book_metrics as metrics


def test_book_metrics_scoped_costs_recovery_and_policy(tmp_path, monkeypatch, capsys):
    from backend.services import agent_execution_scope, llm_wiki_storage

    folder = tmp_path / "jobs"
    folder.mkdir()
    plan = dict(provider="p", model="reader", reviewer=dict(provider="p", model="specialist"))
    job = dict(job_id="first", resource_id="r", source_table_id="t", started_at=1, budget_id="b", granularity="balanced",
               phase="partial", resume_lineage="first", execution=plan)
    (folder / "first.json").write_text(json.dumps(job))
    resumed = folder / "second.json"
    resumed.write_text(json.dumps(dict(job, job_id="second", started_at=2, phase="done", reviewed=True, quality_status="validated", pages_touched=7)))
    (folder / "current.json").write_text(json.dumps(dict(job, job_id="current", resume_lineage="current", started_at=3)))
    checkpoint = tmp_path / "checkpoints" / "first"
    checkpoint.mkdir(parents=True)
    original = {"notes": ["PRIVATE", "B", "C"]}
    history = {str(i): dict(original=original, decision={"merge": [{"absorb": [1]}], "drop": []},
                            proposal={"drop": [{"note": 2}]}) for i in range(5)}
    state = {"plans": {k: {"notes": ["B", "C"]} for k in history}, "consolidation_history": history}
    (checkpoint / "semantic-state.json").write_text(json.dumps(state))
    missing = metrics.report(resumed, tmp_path)
    assert missing["usd_per_validated_note"] is None
    assert missing["settled_usd"] is None and missing["notes"]["published"] == 7
    assert not (tmp_path / "llm_usage.sqlite").exists()
    assert metrics.report(folder / "first.json", tmp_path)["notes"]["published"] is None
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("CREATE TABLE agent_runs (run_id,user_id,workspace_id,vault_path,payload,request)")
        db.execute("INSERT INTO agent_runs VALUES ('second','me','w','v','{}','{}')")
        for phase, parent, vault in [("verify", "second", "v"), ("consolidate", "first", "v"),
                                     ("outside", "second", "other"), ("different", "current", "v")]:
            request = json.dumps({"input": json.dumps({"phase": phase, "notes": [1, 2]})})
            db.execute("INSERT INTO agent_runs VALUES (?,'me','w',?,?,?)",
                       (phase, vault, json.dumps({"parent_run_id": parent}), request))
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db:
        db.execute("CREATE TABLE reading_reservations (call_id,budget_id,reported_usd)")
        db.execute("CREATE TABLE usage_calls (id,run_id,provider,model_id,user_id,workspace_id,input_tokens,cached_tokens,status)")
        for phase, model, amount, cached in [("verify", "specialist", .04, 25), ("consolidate", "reader", .03, None),
                                             ("outside", "reader", 99, 99), ("different", "reader", 99, 99)]:
            for i in range(5):
                db.execute("INSERT INTO usage_calls VALUES (?,?,'p',?,'me','w',100,?,'completed')",
                           (phase + str(i), phase, model, cached))
                db.execute("INSERT INTO reading_reservations VALUES (?,'b',?)", (phase + str(i), amount))
    # A foreign trace claiming this job makes the total unknowable. Once its
    # actual parent is restored the shared budget must still exclude its cost.
    assert metrics.report(resumed, tmp_path)["settled_usd"] is None
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("""UPDATE agent_runs SET payload=json_set(payload,'$.parent_run_id','other-job')
                      WHERE vault_path='other'""")
    result = metrics.report(resumed, tmp_path)
    assert result["settled_usd"] == pytest.approx(.35)
    assert result["usd_per_validated_note"] == pytest.approx(.05)
    assert result["cache_read_ratio"] == .25
    assert sum(g["repeated_calls"] for g in result["usage"]) == 8
    assert sum(g["repeated_usd"] for g in result["usage"]) == pytest.approx(.28)
    assert result["outcomes"]["audit_usd_per_addition"] is None
    assert result["estimated_net_savings_usd"] == pytest.approx(-.05)
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("""UPDATE agent_runs SET request=json_set(request, '$.reading_result_cache_key','same',
                    '$._worker_pid',1) WHERE run_id='verify'""")
        db.execute("""INSERT INTO agent_runs SELECT 'retry',user_id,workspace_id,vault_path,
                    json_set(payload,'$.parent_run_id','first'),json_set(request,'$._worker_pid',2)
                    FROM agent_runs WHERE run_id='verify'""")
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db:
        db.execute("UPDATE usage_calls SET run_id='retry' WHERE id='verify4'")
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("UPDATE agent_runs SET payload=json_set(payload,'$.result',?) WHERE run_id='verify'",
                   (json.dumps({"changes": [], "warnings": []}),))
    resumed_report = metrics.report(resumed, tmp_path)
    verified = next(g for g in resumed_report["usage"] if g["phase"] == "verify")
    assert verified["classified_calls"] == verified["unchanged_calls"] == 1
    assert verified["unchanged_usd"] == pytest.approx(.04)
    assert sum(g["repeated_calls"] for g in resumed_report["usage"]) == 8
    assert sum(g["repeated_usd"] for g in resumed_report["usage"]) == pytest.approx(.28)
    assert result["notes"] == dict(extracted=15, merged_away=5, proposed_drops=5, dropped=0, published=7,
                                    recoverable_chunks=list(history))
    assert "PRIVATE" not in json.dumps(result)
    monkeypatch.setattr(sys, "argv", ["report", str(resumed), "--original", "0"])
    metrics.main()
    assert json.loads(capsys.readouterr().out) == original
    monkeypatch.setattr(metrics, "resolve_data_dir", lambda **kw: tmp_path)
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: tmp_path)
    scope = SimpleNamespace(user_id="me", workspace_id="w", vault_path="v")
    monkeypatch.setattr(agent_execution_scope, "current_scope", lambda: scope)
    engine = SimpleNamespace(reader=SimpleNamespace(job_id="current", granularity="balanced"), state={})
    assert not metrics.consolidation_worthwhile(engine)
    engine.reader.granularity = "essential"
    assert metrics.consolidation_worthwhile(engine)
    engine.reader.granularity = "balanced"
    scope.user_id = "other"
    assert metrics.consolidation_worthwhile(engine)
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db:
        db.execute("UPDATE reading_reservations SET reported_usd=NULL WHERE call_id='verify1'")
    assert metrics.report(resumed, tmp_path)["estimated_net_savings_usd"] is None
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db:
        db.execute("UPDATE reading_reservations SET reported_usd=.04 WHERE call_id='verify1'")
    from backend.services.agent_execution_trace import _discard_finished_input
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("ALTER TABLE agent_runs ADD COLUMN snapshot")
        _discard_finished_input(db, "retry", {"status": "completed"})
    retained = metrics.report(resumed, tmp_path)
    assert sum(g["repeated_calls"] for g in retained["usage"]) == 8
    assert sum(g["repeated_usd"] for g in retained["usage"]) == pytest.approx(.28)
    assert retained["estimated_net_savings_usd"] is None
