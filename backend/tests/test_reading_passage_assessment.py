"""A provisional interpretation requires evidence and a second reading of its exact wording."""
from __future__ import annotations

import json
from copy import deepcopy

import pytest

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.services.reading_budget import ReadingBudgetError
from backend.tests.test_reading_passage_repair import attach_reviewer, correction
from backend.tests.test_semantic_reading import response, setup


SOURCE_LIMIT = "The original attributes the observation to the author and gives no independent measurement."
FINDING = "The draft treated an attributed claim as independently established."


def rejected(request):
    answer = response(request)
    if request["phase"] == "interpret":
        for source, passage in zip(request["primary_passages"], answer["passages"], strict=True):
            if source["text"].startswith("Argument 0:"):
                passage["reason"] = "The passage is truncated."
    return answer


def reviewer(phases, *, budget_stop=False, defect=""):
    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        phase = request["phase"]
        phases.append(phase)
        if phase == "source-repair":
            answer = correction(request)
            if not request.get("prior_findings"):
                answer["unresolved_issues"] = [FINDING]
            else:
                assert "independent_assessment" in request["output_schema"]["properties"]
                note = answer["passages"][0]["notes"][0]
                note["body_md"] = "The author reports a qualified objection. " + note["body_md"]
                answer.update(independent_assessment=True, resolution_proofs=None, unresolved_issues=[SOURCE_LIMIT])
        elif phase == "source-assessment":
            if budget_stop:
                raise ReadingBudgetError("reading_budget_exhausted")
            assert FINDING in request["findings"] and SOURCE_LIMIT in request["findings"]
            note, = request["proposed_notes"]
            decision = {"findings": list(range(1, len(request["findings"]) + 1)), "note": 1,
                        "citation": 1, "reading_excerpt": note["body"], "reason": SOURCE_LIMIT,
                        "status": "source_limitation"}
            answer = {"decisions": [decision], "unresolved_issues": []}
            if defect == "missing":
                decision["findings"] = [1]
            if defect == "uncited":
                decision["citation"] = 100
            if defect == "invented":
                decision["reading_excerpt"] = "Words absent from the proposal."
            if defect == "unresolved":
                decision.update(status="unresolved", reason="The note still drops the source's condition.")
        elif phase == "source-audit":
            answer = {"assessment": "The original supports the note.", "evidence_quote": request["original"]["text"],
                      "changes": [], "unresolved_issues": []}
        else:
            assert phase == "source-synthesis"
            answer = {"summary": "Synthesis of the reviewed source."}
        validate(answer)
        return encoded(answer), "reviewer"
    return review


def book(kind, job, checkpoints=None, resume=""):
    reader, calls, checkpoints = setup(count=3, generate=rejected, checkpoints=checkpoints, resume=resume)
    reader.job_id = job
    reader.origins[0]["kind"] = kind
    for chunk in reader.chunks:
        chunk["kind"] = kind
    return reader, calls, checkpoints


@pytest.mark.parametrize("kind", ["pdf", "epub", "html", "docx", "text"])
def test_source_limitation_is_credited_only_after_a_separate_assessment_and_survives_resume(kind):
    reader, _, checkpoints = book(kind, "one")
    phases = []
    attach_reviewer(reader, reviewer(phases))
    with pytest.raises(PendingPassagesRemaining):
        reader.run()
    original_plans = deepcopy(checkpoints["one", "semantic-state"]["plans"])

    reader, calls, _ = book(kind, "two", checkpoints, "one")
    attach_reviewer(reader, reviewer(phases, budget_stop=True))
    with pytest.raises(ReadingBudgetError):
        reader.run()
    assert "interpret" not in [call["phase"] for call in calls]
    assert checkpoints["two", "semantic-state"]["plans"] == original_plans
    assert phases == ["source-repair", "source-repair", "source-assessment"]

    phases.clear()
    reader, calls, _ = book(kind, "three", checkpoints, "two")
    attach_reviewer(reader, reviewer(phases))
    output, _ = reader.run()
    assert "source-repair" not in phases and "interpret" not in [call["phase"] for call in calls]
    assert phases[0] == "source-assessment" and phases[-1] == "source-synthesis"
    assert output["reviewed"] and len(output["coverage"]) == 3
    assert output["coverage"][0]["source_limitations"] == [SOURCE_LIMIT]
    assert SOURCE_LIMIT in output["warnings"]
    assert all(checkpoints["three", "semantic-state"]["plans"][key] == plan for key, plan in original_plans.items())


@pytest.mark.parametrize("defect", ["missing", "uncited", "invented", "unresolved"])
def test_unconfirmed_proposal_cannot_reach_synthesis(defect):
    phases = []
    reader, _, checkpoints = book("text", "one")
    attach_reviewer(reader, reviewer(phases))
    with pytest.raises(PendingPassagesRemaining):
        reader.run()
    reader, _, _ = book("text", "two", checkpoints, "one")
    attach_reviewer(reader, reviewer(phases, defect=defect))
    with pytest.raises(PendingPassagesRemaining):
        reader.run()
    state = checkpoints["two", "semantic-state"]
    assert "source-synthesis" not in phases and not state["completed"]
    assert len(state["plans"]) == 2 and state["review_drafts"]


def test_paid_rejected_output_can_only_seed_an_assessment_with_matching_evidence_and_findings():
    from backend.domains.llm_wiki.passage_assessment import offer_assessment
    from backend.domains.llm_wiki.semantic_contracts import TEXT, TEXTS, interpretation_schema, obj
    from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
    from backend.services.agent_execution_models import AgentOperation
    from backend.services.llm_wiki_reading_runtime import compact_structured_input
    from backend.services.reading_repair_proposals import restore_proposal

    original = {"document": "Essay", "location": {"paragraph": 2}, "text": "The author reports a finding."}
    passages = interpretation_schema(1, [])["properties"]["passages"]
    old_schema = obj({"passages": passages, "evidence_quote": TEXT, "unresolved_issues": TEXTS,
                      "resolution_proofs": {"type": "null"}})
    first = {"phase": "source-repair", "reading_engine": "semantic", "primary_passages": [original],
             "neighbours": [], "output_schema": old_schema, "instruction": "Review the original.",
             "prior_findings": {"issue_1": {"finding": FINDING, "notes": []}}}
    sel = quote_selection(first)
    old = AgentOperation(skill_id="review", operation="knowledge.process-source.phase",
                         input=compact_structured_input(sel.input), output_schema=sel.schema)
    new = deepcopy(first)
    new["prior_findings"]["issue_2"] = {"finding": SOURCE_LIMIT, "notes": []}
    selection = quote_selection(offer_assessment(new, old_schema))
    wire = json.loads(compact_structured_input(selection.input))
    answer = {"passages": {"passage_1": {"reason": "The author reports this finding.", "notes": [{
        "title": "A reported finding", "body_md": original["text"], "primary_quote_ids": [1], "context_quote_ids": [],
        "properties": {}}]}}, "evidence_quote": original["text"], "resolution_proofs": None,
        "unresolved_issues": [SOURCE_LIMIT]}
    numbered = {**answer, "independent_assessment": True, "evidence_quote_id": 1}
    del numbered["evidence_quote"]
    assert json.loads(selection.restore(encoded(numbered)))["evidence_quote"] == original["text"]
    with pytest.raises(ValueError):
        selection.restore(encoded({**numbered, "evidence_quote_id": 2}))
    checked = []
    restored = json.loads(restore_proposal(old, wire, selection, answer, checked.append))
    assert checked == [restored] and restored["independent_assessment"] is True
    assert restored["passages"][0]["notes"][0]["quotes"] == [original["text"]]
    for altered in ({**wire, "resource": "Another resource"}, {**wire, "prior_findings": first["prior_findings"]},
                    {**wire, "source_quotes": []}):
        assert restore_proposal(old, altered, selection, answer, checked.append) is None
    def reject(_):
        raise ValueError("The cited location is no longer valid")
    assert restore_proposal(old, wire, selection, answer, reject) is None
