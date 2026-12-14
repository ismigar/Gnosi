"""Joint review preflight uses the runtime route without generating content."""
from collections import Counter
from copy import deepcopy
import json
import sqlite3
from types import SimpleNamespace

import pytest

from backend.services import reading_review_forecast as pricing
from backend.services.reading_estimate import _joint_quote
from backend.tests.test_semantic_review_parallel import prepared


def test_preflight_routes_pending_notes_without_mutating_the_book(monkeypatch):
    engine, gm, nm, calls, _ = prepared(count=6, size=2)
    engine.review(gm, nm)
    saved = deepcopy(engine.state)
    saved["reviewed_ranges"] = {"0": 2}
    # Retain exactly one group, choosing its true key from source order.
    from backend.domains.llm_wiki.semantic_review import review_material
    _, entries, targets = review_material(engine.reader, saved["plans"])
    keys = pricing.ReviewCheckpointKeys(entries, [t[4] for t in targets])
    first = keys.key(0, 2)
    saved["reviewed_groups"] = {first: saved["reviewed_groups"][first]}
    before = deepcopy(saved)
    monkeypatch.setattr(pricing, "review_layout_locations", lambda *_: {i: ("pdf", i) for i in range(4)})
    monkeypatch.setattr("backend.services.llm_wiki_pdf_annotations.reading_citation_issues",
                        lambda *_: [[], [], [], [], ["ambiguous"], []])
    start = len(calls)
    total, groups = pricing._known(engine.reader, saved, "reviewer")
    assert total == 3
    assert groups == {pricing.Group(True, False): 1, pricing.Group(False, True): 1}
    assert saved == before and len(calls) == start


def test_new_visual_pages_split_across_document_and_non_visual_boundaries(monkeypatch):
    reader = SimpleNamespace(chunks=[{"segments": [{"id": str(i)} for i in range(7)]}])
    layout = {i: ("one", i + 1) for i in range(5)}
    layout[6] = ("two", 1)
    monkeypatch.setattr(pricing, "review_layout_locations", lambda *_: layout)
    total, groups = pricing._projected(reader, 1)
    assert total == 4 and groups == {pricing.Group(True, False): 1, pricing.Group(True, True): 2}


def test_only_matching_settled_reviews_contribute_to_history(tmp_path, monkeypatch):
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    scope = SimpleNamespace(user_id="me", workspace_id="workspace", vault_path="/one")
    reviewer = SimpleNamespace(provider="openai", model="reviewer", snapshot=SimpleNamespace(scope=scope))
    assert not pricing.history(reviewer, "book")
    with sqlite3.connect(tmp_path / "llm_usage.sqlite") as db, sqlite3.connect(tmp_path / "agent_runs.sqlite") as runs:
        db.execute("CREATE TABLE usage_calls(id,run_id,input_tokens,output_tokens,user_id,workspace_id,provider,model_id,status,created)")
        db.execute("CREATE TABLE reading_reservations(call_id,budget_id,reported_usd)")
        runs.execute("CREATE TABLE agent_runs(run_id,user_id,workspace_id,vault_path,request)")
        for n, case in enumerate(("first", "extra", "other", "held", "reader", "audit", "vault", "user", "workspace")):
            db.execute("INSERT INTO usage_calls VALUES (?,?,1000,100,'me','workspace','openai',?,'completed',1)",
                       (n, n, "other" if case == "reader" else "reviewer"))
            db.execute("INSERT INTO reading_reservations VALUES (?,?,?)",
                       (n, "other" if case == "other" else "book", None if case == "held" else "0.01"))
            payload = {"phase": "audit" if case == "audit" else "verify", "visual_pages": {"page": 1},
                       "notes": [{}], "provisional_review": case == "extra"}
            request = json.dumps({"operation": "knowledge.process-source.phase", "input": json.dumps(payload)})
            runs.execute("INSERT INTO agent_runs VALUES (?,?,?,?,?)",
                         (n, "someone" if case == "user" else "me", "two" if case == "workspace" else "workspace",
                          "/other" if case == "vault" else "/one", request))
    assert pricing.history(reviewer, "book") == {pricing.Group(True, True): pricing.Sample(1, 1, 2000, 200, .02)}


def test_followup_rate_and_actual_cost_apply_only_to_comparable_groups():
    visual = pricing.Group(True, True)
    work = pricing.price_work(Counter({visual: 10}), {visual: pricing.Sample(20, 6, 26000, 2600, 1.2)}, 500, .1)
    assert (work.calls, work.followups, work.inputs, work.outputs) == (13, 3, 13000, 1300)
    reviewer = SimpleNamespace(input_budget=64000, provider="test", model="reviewer")
    cost, upper = _joint_quote(reviewer, {"cost_in": 1, "cost_out": 1}, work)
    assert cost == pytest.approx(.6) and upper > cost
    assert _joint_quote(reviewer, {"cost_in": 100, "cost_out": 50}, work)[0] == pytest.approx(1.365)
    assert _joint_quote(reviewer, None, work) == (None, None)
    other = pricing.price_work(Counter({pricing.Group(False, True): 10}), {visual: pricing.Sample(30)}, 500, .1)
    assert other.calls == 11 and other.inputs == 5500 and not other.observed_usd


def test_cheap_interpretation_cannot_hide_untouched_review_costs():
    from backend.services.reading_progress import baseline, forecast
    plan = baseline({"planned_calls": 12, "cost_usd": 11, "_joint_calls": 1, "_joint_cost": 7, "_audit_cost": 3,
                     "phase_calls": {"interpretation": 10, "review": 1, "independent_review": 1}})
    job = {"chunks_done": 10, "chunks_total": 10, "review_done": 0, "review_total": 50}
    budget = {"spent_usd": .5, "remaining_usd": 5}
    result = forecast(job, budget, plan)
    assert result["forecast_remaining_usd"] >= 10 and result["forecast_warning"]
    job["review_done"] = 50
    assert forecast(job, budget, plan)["forecast_remaining_usd"] >= 3


@pytest.mark.parametrize("legacy,explicit,pending", [
    (None, None, 1), ("old", None, 1), ("new", None, 0), ("old", "new", 0), ("new", "old", 1),
])
def test_citation_repair_checks_the_actual_reviewer_revision(monkeypatch, legacy, explicit, pending):
    engine, gm, nm, _, _ = prepared(count=1, size=1)
    engine.review(gm, nm)
    saved = deepcopy(engine.state)
    from backend.domains.llm_wiki.semantic_review import apply_citation_findings, review_material
    _, entries, targets = review_material(engine.reader, saved["plans"])
    apply_citation_findings(entries, [["ambiguous"]])
    key = pricing.ReviewCheckpointKeys(entries, [t[4] for t in targets]).key(0, 1)
    saved["reviewed_groups"] = {key: next(iter(saved["reviewed_groups"].values()))}
    saved["independent_revision"] = legacy
    saved["pdf_review_revisions"] = {key: explicit} if explicit else {}
    monkeypatch.setattr("backend.services.llm_wiki_pdf_annotations.reading_citation_issues", lambda *_: [["ambiguous"]])
    total, groups = pricing._known(engine.reader, saved, "new")
    assert total == groups[pricing.Group(False, True)] == pending
