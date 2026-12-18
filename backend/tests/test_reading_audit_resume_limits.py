"""Regression checks for growing retry histories and bounded source checks."""
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_groups import _retained_context
from backend.domains.llm_wiki.audit_resume_findings import recover_failed_observation_history
from backend.domains.llm_wiki.audit_resume_merge import merge_audit_answers
from backend.domains.llm_wiki.independent_review import audit_passage
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.tests.test_semantic_reading import setup


def test_recover_large_failed_history_keeps_original_objections_and_archives_every_report():
    initial = ["No note was supplied for passage_12.", "The heading is uncertain."]
    findings = initial + [f"Failed attempt observation {index}" for index in range(499)]
    prior = {"audit_findings": findings, "grouped_correction": {
        "findings": initial, "key": "receipt", "reason": "Incomplete response", "unassigned": []},
        "review_jobs": ["past"], "review_references": {"binding": "keep"}}
    accepted = {"existing": {"answer": "untouched"}}
    plans = {"chunk": {"notes": []}}
    state = {"pending_audits": {"p": prior}, "independent_reviews": accepted, "plans": plans}
    assert recover_failed_observation_history(state)
    assert prior["audit_findings"] == initial
    assert prior["review_jobs"] == ["past"]
    assert state["audit_observation_history"]["p"]["findings"] == findings
    assert state["independent_reviews"] is accepted and state["plans"] is plans
    assert not recover_failed_observation_history(state)


@pytest.mark.parametrize("reason", [None, "Failure"])
def test_large_independent_findings_are_not_collapsed_as_a_failed_correction_without_provenance(reason):
    observations = [f"Distinct observation {i}" for i in range(200)]
    prior = {"audit_findings": observations, "grouped_correction": {
        "findings": ["Different request"], "reason": reason, "key": "not-bound"}}
    assert not recover_failed_observation_history({"pending_audits": {"p": prior}})
    assert prior["audit_findings"] == observations


def test_bounded_passage_audits_keep_all_dispositions_and_source_context():
    source = {"id": "p", "text": "Observations depend on the protocol.", "locator": {"page": 2}}
    findings = [f"Previously reported defect {i}" for i in range(19)]
    calls = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        named = [item["independent_finding"] for item in request["coverage"] if isinstance(item, dict)]
        calls.append(named)
        assert "An actual candidate note" in request["coverage"]
        answer = {"assessment": "The protocol qualifies the result.", "evidence_quote": source["text"],
                  "unresolved_issues": [], "changes": [], "finding_resolutions": {
                      f"issue_{i}": {"status": "addressed", "reason": issue}
                      for i, issue in enumerate(named, 1)}}
        validate(answer)
        return json.dumps(answer), "reviewer"

    runtime = SimpleNamespace(identity="reviewer", input_budget=25000, count_tokens=len, generate_structured=review)
    worker, _, _ = setup(count=1)
    _, answer = audit_passage(worker, runtime, source, [], [source], {"coverage": []}, {}, None,
                              findings=findings, retained_context="An actual candidate note")
    assert [len(batch) for batch in calls] == [8, 8, 3]
    assert [value["reason"] for value in answer["finding_resolutions"].values()] == findings
    assert answer["evidence_quote"] == source["text"]


def test_bounded_passage_audits_do_not_apply_conflicting_replacements():
    def reply(body):
        return {"assessment": "Supported.", "changes": [{"position": 1, "replacement": body}],
                "unresolved_issues": [],
                "finding_resolutions": {"issue_1": {"status": "addressed", "reason": "Source"}}}
    with pytest.raises(PassageReviewIssue, match="incompatible"):
        merge_audit_answers([reply("A"), reply("B")], [["A"], ["B"]])


def test_candidate_context_binds_original_but_does_not_certify_coverage():
    previous = {"id": "a", "text": "First half.", "locator": {"page": 1}}
    current = {"id": "b", "text": "Another example.", "locator": {"page": 2}}
    plan = {"coverage": [{"segment_id": "b", "unit_anchor": ["1", "a", previous["locator"]]}]}
    anchor = {"origin_id": "book", "segments": [previous]}
    note = {"title": "The first half", "body_md": "A note tied to the first half.", "source_segment_id": "a",
            "citations": [{"segment_id": "a", "quote": "First half."}]}
    reviewed = {"1": (anchor, {"notes": [note]})}
    assert _retained_context(current, "book", plan, reviewed) == ("", [])
    text, evidence = _retained_context(current, "book", plan, reviewed, candidate_only=True)
    assert "does not establish coverage" in text
    assert evidence == [previous]
    assert _retained_context(current, "other", plan, reviewed, candidate_only=True) == ("", [])


def test_bounded_audit_resumes_after_partial_paid_work_without_repeating_a_success():
    from backend.services.reading_budget import ReadingBudgetError

    source = {"id": "p", "text": "Observations depend on the protocol.", "locator": {"page": 2}}
    findings = [f"Review point {i}" for i in range(10)]
    calls = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        named = [item["independent_finding"] for item in request["coverage"] if isinstance(item, dict)]
        calls.append(named[0])
        if calls == [findings[0], findings[8]]:
            raise ReadingBudgetError("reading_budget_pending_cost")
        answer = {"assessment": "The protocol qualifies the result.", "evidence_quote": source["text"],
                  "unresolved_issues": [], "changes": [], "finding_resolutions": {
                      f"issue_{i}": {"status": "addressed", "reason": issue}
                      for i, issue in enumerate(named, 1)}}
        validate(answer)
        return json.dumps(answer), "reviewer"

    runtime = SimpleNamespace(identity="reviewer", input_budget=25000, count_tokens=len, generate_structured=review)
    worker, _, checkpoints = setup(count=1)
    with pytest.raises(ReadingBudgetError):
        audit_passage(worker, runtime, source, [], [source], {"coverage": []}, {}, None, findings=findings)
    resumed, _, _ = setup(count=1, checkpoints=checkpoints, resume="new")
    _, answer = audit_passage(resumed, runtime, source, [], [source], {"coverage": []}, {}, None, findings=findings)
    assert len(answer["finding_resolutions"]) == 10
    assert calls == [findings[0], findings[8], findings[8]]
