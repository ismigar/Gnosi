"""No real vault or provider required."""
from decimal import Decimal
import json
import sqlite3

import pytest

from backend.services.reading_reference_score import score
from backend.services.reading_retrospective import audit, _book_key


def test_resume_shared_budget_unknown_attempt_and_scope(tmp_path):
    folder = tmp_path / "jobs"
    folder.mkdir()
    for jid in ("a", "b"):
        (folder / f"{jid}.json").write_text(json.dumps(dict(job_id=jid, source_table_id="t", resource_id="r",
            budget_id="p" if jid == "a" else "legacy", phase="done", reading_plan=dict(quoted_usd=1))))
    key = _book_key(tmp_path, "t", "r")
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db:
        db.executescript("""
        CREATE TABLE reading_budget_books(book_key,budget_id);
        CREATE TABLE reading_reservations(call_id,budget_id,reported_usd,reserved_usd);
        CREATE TABLE usage_calls(id,run_id,user_id,workspace_id,created,provider,model_id,cost_source,status);
        INSERT INTO reading_reservations VALUES (1,'p','0.30',2),(2,'p',NULL,4),(3,'q',17,17),(4,'p',0.1,1);
        INSERT INTO usage_calls VALUES (1,'x','u','w',1,'p','m','estimated','completed'),
                                        (2,'x','u','w',2,'p','m','unknown','failed');
        """)
        db.execute("INSERT INTO reading_budget_books VALUES (?,'p'),('foreign','q')", (key,))
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("CREATE TABLE agent_runs(run_id,user_id,workspace_id,vault_path,request,payload)")
        db.execute("INSERT INTO agent_runs VALUES ('x','u','w',?,?,?)",
                   (str(tmp_path.resolve()),json.dumps(dict(input=json.dumps(dict(phase="verify",text="PRIVATE")))),
                    json.dumps(dict(parent_run_id="a"))))
    result = audit(tmp_path, tmp_path, folder)[key]
    assert result["unlinked_jobs"] == 1 and result["incomplete"] is True
    assert result["linked_budgets"] == 1
    assert result["total"]["posted"] == Decimal("0.4")
    assert result["total"]["reserved"] == 4 and result["total"]["repeat_calls"] == 1
    assert result["phases"]["verify"]["estimated"] == Decimal("0.30")
    assert result["unmatched"]["calls"] == 1 and "PRIVATE" not in repr(result)
    with sqlite3.connect(tmp_path / "agent_runs.sqlite") as db:
        db.execute("UPDATE agent_runs SET vault_path='other'")
    with pytest.raises(ValueError):
        audit(tmp_path, tmp_path, folder)


def test_one_complete_note_can_cover_two_ideas_without_rewarding_duplicates():
    sample = dict(approved={"a","b"}, recovered={"a":{"n"},"b":{"n"}}, published={"n"}, redundant=set(),
                  citations=2, verified=2, serious=0, annotations=0, preserved=0, complete_usd=1.)
    before = score(**sample)
    assert before["coverage"] == 1 and before["retention"] is None
    sample.update(recovered={"a":{"n","copy"},"b":{"n"}}, published={"n","copy"}, redundant={"copy"})
    after = score(**sample)
    assert before["usd_per_idea"] == after["usd_per_idea"] == .5
    assert before["notes_per_idea"] < after["notes_per_idea"]
    sample.update(complete_usd=None)
    assert score(**sample)["usd_per_idea"] is None
    sample.update(recovered={"b":{"missing"}})
    with pytest.raises(ValueError):
        score(**sample)
