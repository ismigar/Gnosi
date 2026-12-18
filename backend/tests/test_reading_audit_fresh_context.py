"""Resuming a stale coverage decision must not keep paying for slot archaeology."""
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_fresh_context import candidate_context, recheck_required
from backend.domains.llm_wiki.audit_groups import ReviewPassage
from backend.domains.llm_wiki.independent_review import run_individual_audits
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.services.llm_wiki import _process_resource_with_pending_retries
from backend.tests.test_semantic_reading import setup


def source(id_, text_, page):
    return {"id": id_, "text": text_, "locator": {"page": page}}


def test_missing_target_never_becomes_a_candidate_and_other_documents_are_excluded():
    p = source("p", "Connect new records to existing records with directional links.", 44)
    a = source("a", "Directional links connect new records to existing records.", 43)
    wrong = {"id": "other", "origin_id": "foreign", "segments": [a]}
    owner = {"id": "chunk", "origin_id": "book", "segments": [a, p]}
    note = {"source_segment_id": "a", "title": "Connect new and existing records", "body_md": a["text"],
            "citations": [{"segment_id": "a", "quote": a["text"], "source_locator": a["locator"]}]}
    row = {"reason": "Covered by passage_18", "unit_anchor": ["chunk", "a", a["locator"]]}
    context, evidence = candidate_context(p, owner, row, [(owner, {"notes": []}), (wrong, {"notes": [note]})])
    assert "no surviving, source-bound note" in context and "passage_18" not in context
    assert evidence == []
    context, evidence = candidate_context(p, owner, row, [(owner, {"notes": [note]})])
    assert "Recorded target: Connect new and existing records" in context and evidence == [a]
    assert recheck_required({"review_jobs": ["a", "b"]}, row, [])
    assert not recheck_required({"review_jobs": ["a", "a"]}, row, [])
    assert not recheck_required({"review_jobs": ["a", "b"]}, row, [note])


def test_fresh_recheck_can_save_a_source_bound_missing_note():
    worker, _, _ = setup()
    calls = []
    p = source("p", "Review the register weekly to catch any missed safety checks.", 5)
    plan = {"notes": [], "coverage": [{"segment_id": "p", "reason": "Covered by passage_27"}]}
    case = ReviewPassage({"id": "chunk"}, plan, p, [], [], [p], "p", "p",
                         "Compare against the actual originals.", True, True)
    def generate(prompt, validator, timeout):
        request = json.loads(prompt)
        calls.append(request)
        assert request["drafts"] == [] and "passage_27" not in prompt
        assert "finding_resolutions" not in request["output_schema"]["properties"]
        answer = {"assessment": "The original recommends reviewing the register weekly.",
                  "evidence_quote": p["text"], "unresolved_issues": [],
                  "changes": [{"position": 0, "reason": "This independent recommendation is missing.",
                               "replacement": {"title": "Review the register weekly",
                                               "body_md": p["text"], "quotes": [p["text"]], "properties": {}}}]}
        validator(answer)
        return json.dumps(answer), "test"
    reviewer = SimpleNamespace(identity="mock", input_budget=25000, count_tokens=len, generate_structured=generate)
    prior = {"audit_findings": ["Is passage_27 missing?"], "review_jobs": ["job-one", "job-two"]}
    state = {"pending_audits": {"p": prior}, "independent_reviews": {}, "step": 0}
    engine = SimpleNamespace(reader=worker, state=state, deps=SimpleNamespace(citation_issues=None), save=lambda: None)
    accepted = run_individual_audits(engine, reviewer, [case], set())
    assert len(calls) == 1 and not state["pending_audits"]
    assert accepted[0][0]["changes"][0]["replacement"]["quote_segment_ids"] == ["p"]
    assert state["source_rechecks"]["p"]["initial"]["audit_findings"] == ["Is passage_27 missing?"]


def test_unresolved_recheck_is_retained_and_same_request_does_not_run_again(monkeypatch):
    from backend.domains.llm_wiki import independent_review as ir
    from backend.domains.llm_wiki.audit_findings import ReportedAuditIssues

    worker, _, _ = setup()
    p = source("p", "The primary exists but the related claim cannot be verified.", 5)
    case = ReviewPassage({"id": "chunk"}, {"coverage": []}, p, [], [], [p], "p", "p", "Fresh comparison.", True, True)
    prior = {"audit_findings": ["Locate passage_18."], "review_jobs": ["job-one", "job-two"]}
    state = {"pending_audits": {"p": prior}, "independent_reviews": {}, "step": 0}
    engine = SimpleNamespace(reader=worker, state=state, deps=SimpleNamespace(citation_issues=None), save=lambda: None)
    reviewer = SimpleNamespace(identity="mock")
    calls = []
    def fail(*args, **kwargs):
        calls.append(1)
        raise ReportedAuditIssues(["The statement remains unsupported by the original."])
    monkeypatch.setattr(ir, "audit_passage", fail)
    assert not run_individual_audits(engine, reviewer, [case], set())
    assert state["pending_audits"]["p"]["audit_findings"] == ["The statement remains unsupported by the original."]
    assert state["pending_audits"]["p"]["manual_review_key"]
    assert not run_individual_audits(engine, reviewer, [case], set())
    assert len(calls) == 1 and state["independent_reviews"] == {}
    assert state["source_rechecks"]["p"]["initial"]["audit_findings"] == ["Locate passage_18."]
    reviewer.identity = "changed"
    assert not run_individual_audits(engine, reviewer, [case], set())
    assert len(calls) == 2


def test_manual_stop_does_not_auto_retry_even_on_first_pass():
    calls = []
    def unavailable(*_):
        calls.append(1)
        raise PendingPassagesRemaining(5, manual=True)
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_need_manual_review: 5"):
        _process_resource_with_pending_retries(unavailable, job_id="job", source_page_id="book",
                                               resume_checkpoint=None, resume_job_id="prior")
    assert len(calls) == 1
