"""Partial review uses validated positions and keeps operator publication explicit."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.services.llm_wiki_publish_saved import _saved_summary
from backend.tests.test_semantic_reading import setup, response


def test_manual_joint_review_synthesizes_only_verified_work_and_reuses_it():
    def reader_answer(request):
        result = response(request)
        if request["phase"] == "verify" and request["notes"][0]["primary"]["text"].startswith("Argument 0:"):
            result.update(changes=[], unresolved_issues=["note_1: Missing attribution."])
        return result

    requests = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        requests.append(request)
        if request["phase"] == "source-synthesis":
            answer = {"summary": "The reviewed subset."}
        else:
            answer = {"assessment": "Checked against the original.", "evidence_quote": request["original"]["text"],
                      "unresolved_issues": [], "changes": []}
        validate(answer)
        return json.dumps(answer), "audit-model"

    reader, calls, checkpoints = setup(count=3, generate=reader_answer)
    reader.dependencies.reviewer = SimpleNamespace(identity="reviewer", input_budget=48000, count_tokens=len,
                                                   generate_structured=review)
    reader.dependencies.citation_issues = None
    engine = SemanticReader(reader)
    engine.state["review_size_limit"] = 1
    for attempt in range(1, 4):
        reader.job_id = f"job-{attempt}"
        with pytest.raises(PendingPassagesRemaining) as exc:
            engine.run()
        assert exc.value.manual == (attempt == 3)
        if attempt < 3:
            assert not requests
    saved = checkpoints[reader.job_id, "semantic-state"]
    assert not saved.get("completed")
    assert len(saved["pending_review_groups"]) == 1
    assert len(saved["independent_reviews"]) == 2
    assert sum(len(plan["notes"]) for plan in saved["plans"].values()) == 3
    assert _saved_summary(saved["independent_synthesis"], "full") == "The reviewed subset."
    synthesis, = [r for r in requests if "verified_notes" in r]
    assert len(synthesis["verified_notes"]) == 2
    assert synthesis["pending_passages"] == 1 and "Argument 0:" not in json.dumps(synthesis)
    assert "unit_joins" in saved
    previous = len(requests), len(calls)
    resumed, retry_calls, _ = setup(count=3, generate=reader_answer, checkpoints=checkpoints, resume="job-3")
    resumed.job_id = "job-4"
    resumed.dependencies.reviewer = reader.dependencies.reviewer
    resumed.dependencies.citation_issues = None
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_need_manual_review"):
        resumed.run()
    assert previous == (len(requests), len(calls)) and not retry_calls


def test_offline_summary_does_not_render_checkpoint_metadata():
    assert _saved_summary({"key": "opaque", "answer": {"summary": "Checked."}}, "Draft.") == "Checked."
    assert _saved_summary("Legacy.", "Draft.") == "Legacy."
    assert _saved_summary({}, "Draft.") == "Draft."
    with pytest.raises(ValueError):
        _saved_summary({"answer": {"summary": "Tampered."}, "binding": "bad"}, "Draft.")


@pytest.mark.parametrize("manual", [True, False])
def test_unresolved_audit_blocks_full_publication_and_only_manual_allows_partial_synthesis(monkeypatch, manual):
    from backend.domains.llm_wiki import independent_review

    requests = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        requests.append(request)
        assert request["phase"] == "source-synthesis"
        answer = {"summary": "Reviewed subset."}
        validate(answer)
        return json.dumps(answer), "audit-model"

    def audits(engine, reviewer, cases, blocked):
        engine.state["pending_audits"][cases[0].occurrence] = {"manual_review_key": "held"} if manual else {}
        return {i: ({"assessment": "Checked.", "evidence_quote": case.primary["text"], "changes": []}, [])
                for i, case in enumerate(cases) if i}

    monkeypatch.setattr(independent_review, "run_individual_audits", audits)
    reader, _, _ = setup(count=2)
    reader.dependencies.reviewer = SimpleNamespace(identity="reviewer", input_budget=48000, count_tokens=len,
                                                   generate_structured=review)
    reader.dependencies.citation_issues = None
    engine = SemanticReader(reader)
    with pytest.raises(PendingPassagesRemaining) as exc:
        engine.run()
    assert exc.value.manual == manual and not engine.state.get("completed")
    assert len(engine.state["pending_audits"]) == 1
    if manual:
        assert len(requests[0]["verified_notes"]) == 1
        assert "Argument 0:" not in json.dumps(requests)
    else:
        assert not requests


def test_manual_audit_published_offline_remains_pending_even_if_a_stale_receipt_exists(monkeypatch):
    from backend.services import llm_wiki_publish_saved as offline

    note = {"source_segment_id": "p"}
    case = SimpleNamespace(occurrence="point", receipt="p", primary={"id": "p"}, plan={"notes": [note]})
    monkeypatch.setattr(offline, "review_passages", lambda *_: [case])
    offline._replay_saved_audits(SimpleNamespace(reader=None), [], [], {"p": {"answer": {}}},
                                 {"point": {"manual_review_key": "held"}}, with_warnings=False)
    published = case.plan["notes"][0]
    assert published["review_status"] == "pending" and published["review_stage"] == "independent"
