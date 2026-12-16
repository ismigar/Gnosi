"""Pricing never supplies proof of review or authorizes another call."""
from collections import Counter
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.services import reading_forecast_cache as cache
from backend.services import reading_cost_observations as usage
from backend.services import reading_progress
from backend.services.reading_estimate import _breakdown, _joint_quote
from backend.services.reading_review_forecast import Group, price_work
from backend.services.reading_semantic_estimate import independent_estimate


def test_counts_cache_is_scoped_content_bound_and_expires(tmp_path, monkeypatch):
    pdf = tmp_path / "source.pdf"
    pdf.write_bytes(b"first")
    origin = {"kind": "pdf", "_annotation_pdf_path": str(pdf), "_annotation_pdf_sha256": hashlib.sha256(b"first").hexdigest()}
    scope = SimpleNamespace(user_id="me", workspace_id="one", vault_path="/one")
    reviewer = SimpleNamespace(identity="r", snapshot=SimpleNamespace(scope=scope))
    reader = SimpleNamespace(origins=[origin], dependencies=SimpleNamespace(identity="model"), language="ca", budget=10, chunks=[])
    compute = Mock(return_value=(2, Counter({Group(True, False): 1})))
    now = [1]
    monkeypatch.setattr(cache, "monotonic", lambda: now[0])

    def quote(saved):
        return cache.forecast_groups(reader, reviewer, saved, 2, compute)

    quote({})
    quote({})[1].clear()
    assert quote({})[1].total() == 1 and compute.call_count == 1
    now[0] += 301
    quote({})
    scope.user_id = "another"
    quote({})
    quote({"reviewed_groups": {"x": {}}})
    reviewer.identity = "r2"
    quote({})
    assert compute.call_count == 5
    pdf.write_bytes(b"other")
    quote({})
    quote({})
    assert compute.call_count == 7


def test_audit_history_shrinks_only_comparable_full_groups_and_preserves_corrections():
    reviewer = SimpleNamespace(instructions="verify", input_budget=64000, audit_batch_size=8)
    sample = usage.Observation("audit", 8, 2000, 100, .03)
    other = (usage.Observation("audit", 3, 10, 10, .1), usage.Observation("correction", 8, 10, 10, .1))

    def plan(rows, size=19):
        return independent_estimate(reviewer, len, size, 1, 1, 1, 100, history=rows)

    base = plan(())
    assert plan(other * 10 + (sample,) * 4) == base
    assert plan((sample,) * 5, 6) == plan((), 6)
    calibrated = plan((sample,) * 5 + other * 3)
    assert calibrated.samples == 5 and calibrated.calls == base.calls
    assert calibrated.inputs < base.inputs and calibrated.outputs < base.outputs
    assert calibrated.observed_usd == pytest.approx(.03)
    assert calibrated.correction_inputs == base.correction_inputs
    assert calibrated.correction_outputs == base.correction_outputs


def test_audit_requests_distinguish_corrections_and_images():
    def parse(**payload):
        request = {"operation": "knowledge.process-source.phase", "input": json.dumps({"phase": "source-audit-batch", **payload})}
        return usage._parse(json.dumps(request), 90, 8, ".12")

    assert parse(passages={"one": {}}, originals={"source": {}}).phase == "audit"
    assert parse(passages={"one": {}}).phase == "correction"
    assert parse(passages={"one": {}}, facsimile=True) is None
    assert usage._parse("invalid", 1, 1, "1") is None


def test_phase_shares_reconcile_without_double_counting():
    reviewer = SimpleNamespace(model="review", provider="test", input_budget=64000, instructions="verify", audit_batch_size=8)
    rates = {"cost_in": 2, "cost_out": 10}
    audit = independent_estimate(reviewer, len, 16, 1, 0, 1, 100)
    joint = price_work(Counter({Group(True, True): 10, Group(False, True): 2}), {}, 8000, .2)
    amount, _ = _joint_quote(reviewer, rates, joint)
    phases = _breakdown(reviewer, rates, 1, joint, amount, audit, 2)
    assert 0 < phases["visual_usd"] < amount and phases["corrections_usd"] > 0
    assert sum(v for k, v in phases.items() if k.endswith("_usd")) == pytest.approx(3 + amount)


def test_anomaly_requires_recent_comparable_spending_or_repeated_evidence():
    base = usage.Observation("verify", 1, 30, 2, .02)
    spike = usage.Observation("verify", 1, 30, 2, .05)
    evidence = usage.Observation("verify", 1, 30, 2, .03, followup=True)
    assert usage.anomaly([spike] * 5 + [base] * 10) == "cost"
    assert usage.anomaly([spike] * 5 + [base] * 9) is None
    assert usage.anomaly([spike] * 5 + [usage.Observation("verify", 1, 30, 2, .01, visual=True)] * 10) is None
    assert usage.anomaly([evidence] * 3 + [base] * 2) == "evidence"
    assert usage.anomaly([base] * 5 + [evidence] * 3) is None


def test_live_alert_uses_book_and_reviewer_without_mutating_limit(monkeypatch):
    plan = reading_progress.baseline({"review_provider": "p", "review_model": "r", "cost_usd": 3})
    budget = {"id": "book", "spent_usd": 1, "limit_usd": 4, "remaining_usd": 3}
    mock = Mock(return_value=[usage.Observation("verify", 1, 30, 2, .03, followup=True)] * 5)
    monkeypatch.setattr(usage, "observations", mock)
    monkeypatch.setattr("backend.services.agent_execution_scope.current_scope", lambda: "scope")
    monkeypatch.setattr(reading_progress, "model_usage", lambda _: [])
    monkeypatch.setattr("backend.services.ai_usage_dashboard.currency_context", lambda: {})
    job = reading_progress.enrich({"running": True, "budget": budget, "reading_plan": plan})
    mock.assert_called_once_with("scope", "book", "p", "r", limit=48)
    assert job["reading_cost"]["review_alert"] == "evidence" and budget["limit_usd"] == 4
    stopped = reading_progress.enrich({"running": False, "budget": budget, "reading_plan": plan})
    assert stopped["reading_cost"]["review_alert"] is None and mock.call_count == 1
