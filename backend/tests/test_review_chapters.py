"""Offline payment boundaries for independent chapter reductions."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.review_synthesis import synthesize


def book():
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(payload.get("chapter", {}).get("title", key))
        answer = {"summary": f"Verified {calls[-1]}"}
        validate(answer)
        return answer

    origin = {"origin_id": "book", "source_identity": "stable"}
    worker = SimpleNamespace(ask=ask, title="T", language="ca", origins=[origin], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=4000, count_tokens=len)
    engine = SimpleNamespace(state={"chapter_synthesis": 1}, reader=worker, save=lambda: None)
    reviewed, findings = [], []
    for i in ("A", "B"):
        locator = {"chapter": i}
        segment = {"id": i, "locator": locator, "text": "source"}
        chunk = {"origin_id": "book", "origin_label": "Book", "segments": [segment]}
        note = {"source_segment_id": i, "title": i, "body_md": "claim " * 110}
        reviewed.append((chunk, {"notes": [note]}))
        findings.append({"document": "Book", "location": locator, "assessment": "audit " * 330, "corrections": []})

    def run(pending=0):
        calls.clear()
        synthesize(engine, worker, reviewer, "", "", findings, reviewed=reviewed, pending_count=pending)
        return list(calls)

    return run, engine, reviewer, reviewed, findings


def test_partial_resume_and_manual_resolution_repay_only_changed_chapter_and_global():
    run, engine, _, reviewed, findings = book()
    assert run(1) == ["A", "B", "independent-synthesis"]
    assert run(1) == []
    engine.state.pop("independent_synthesis")
    assert run(1) == ["independent-synthesis"]
    reviewed[1][1]["notes"][0]["body_md"] += " resolved"
    assert run() == ["B", "independent-synthesis"]
    findings[0]["assessment"] += " exception"
    assert run() == ["A", "independent-synthesis"]


def test_changed_snapshot_imports_only_valid_matching_chapter_receipts():
    run, engine, _, reviewed, _ = book()
    run()
    prior = deepcopy(engine.state)
    prior["completed"] = True
    engine.deps = SimpleNamespace(draft_source={"job": "prior"}, load_checkpoint=lambda job, name: prior)
    engine.state = {"chapter_synthesis": 1}
    reviewed[1][0]["segments"][0]["text"] += " new"
    assert run() == ["B", "independent-synthesis"]
    engine.state = {"chapter_synthesis": 1}
    for receipt in prior["chapter_summaries"].values():
        receipt["answer"]["summary"] = "corrupted"
    assert run() == ["A", "B", "independent-synthesis"]


@pytest.mark.parametrize("change", ["language", "reviewer", "document"])
def test_chapter_identity_is_scoped(change):
    run, engine, reviewer, _, _ = book()
    run()
    if change == "language":
        engine.reader.language = "es"
    elif change == "reviewer":
        reviewer.identity = "r2"
    else:
        engine.reader.origins[0]["source_identity"] = "other"
    assert run() == ["A", "B", "independent-synthesis"]


def test_small_and_legacy_syntheses_do_not_pay_for_chapters():
    run, engine, reviewer, _, _ = book()
    reviewer.input_budget = 20000
    assert run() == ["independent-synthesis"]
    engine.state = {}
    reviewer.input_budget = 4000
    assert not set(run()).intersection({"A", "B"})


def test_unmatched_audit_preserves_original_evidence_path():
    run, _, _, _, findings = book()
    findings[1]["location"] = {"chapter": "unknown"}
    calls = run()
    assert not set(calls).intersection({"A", "B"})
    assert calls[-1] == "independent-synthesis"


def test_rebound_citation_is_reusable_until_quoted_evidence_changes():
    run, _, _, reviewed, _ = book()
    chunk, plan = reviewed[0]
    note = plan["notes"][0]
    note["citations"] = [{"quote": "source", "segment_id": "A"}]
    run()
    chunk["segments"][0]["id"] = note["source_segment_id"] = note["citations"][0]["segment_id"] = "new-id"
    assert run() == []
    note["citations"][0]["quote"] = "our"
    assert run() == ["A", "independent-synthesis"]


def test_oversized_atomic_citation_falls_back_before_any_chapter_is_paid():
    run, engine, _, reviewed, _ = book()
    quote = "long quote " * 330
    reviewed[1][0]["segments"][0]["text"] = quote
    reviewed[1][1]["notes"][0]["citations"] = [{"segment_id": "B", "quote": quote}]
    calls = run()
    assert "A" not in calls and "B" not in calls and calls[-1] == "independent-synthesis"
    assert "chapter_summaries" not in engine.state
    assert run() == []
