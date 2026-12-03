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
            assert all(finding in {FINDING, SOURCE_LIMIT} for finding in request["findings"]) or defect == "unresolved"
            note, = request["proposed_notes"]
            decision = {"findings": list(range(1, len(request["findings"]) + 1)), "note": 1,
                        "citation": 1, "reading_excerpt": note["body"], "reason": SOURCE_LIMIT,
                        "status": "source_limitation"}
            answer = {"decisions": [decision], "unresolved_issues": []}
            if defect == "missing":
                decision["findings"] = [1]
                if len(request["findings"]) == 1:
                    answer["decisions"] = []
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


def test_repeated_objection_requests_a_new_proposal_and_keeps_interrupted_work():
    checkpoints, previous, phases = None, "", []
    for job in ("one", "two", "three", "four"):
        reader, _, checkpoints = book("text", job, checkpoints, previous)
        phases.clear()
        attach_reviewer(reader, reviewer(phases, defect="unresolved"))
        with pytest.raises(PendingPassagesRemaining):
            reader.run()
        assert "source-repair" in phases
        if job in {"three", "four"}:
            assert "source-assessment" not in phases  # unchanged rejected wording
            draft, = checkpoints[job, "semantic-state"]["review_drafts"].values()
            issue, = draft["issues"].values()
            assert issue["rejected_proposal"]["attempt"] == {"three": 2, "four": 3}[job]
            assert any("drops the source's condition" in finding for finding in issue["prior_findings"])
        previous = job


def test_dispositions_identify_the_affected_note_coverage_omission_and_classification():
    from backend.domains.llm_wiki.passage_assessment import check_decisions
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue

    first = {"title": "Attribution", "body": "The author reports A.", "citations": ["A"]}
    second = {"title": "Finding", "body": "The author questions B.", "dimensions": {"kind": "hypothesis"},
              "classification_reason": "B is a hypothesis.", "citations": ["B"]}
    coverage = {"body": "The text asks about B.", "citations": ["B"]}
    decision = {"findings": [1], "note": 1, "citation": 1, "reading_excerpt": first["body"],
                "reason": "The attribution follows the passage.", "status": "addressed"}
    def check(finding, row, notes, positions, unsupported, drafts=None):
        check_decisions({"decisions": [row], "unresolved_issues": []}, {}, notes, coverage,
                        [finding], positions, unsupported, drafts or [])
    with pytest.raises(PassageReviewIssue, match="affected note"):
        check("Resolve the error in note_2.", decision, [first, second], [1, 2], set())
    check("Resolve the error in note_2.", {**decision, "note": 2, "reading_excerpt": "hypothesis"},
          [first, second], [1, 2], set())
    check("The coverage misses B.", {**decision, "note": 0, "reading_excerpt": coverage["body"]},
          [first, second], [1, 2], set())
    check("note_1: the source only poses a question.", {**decision, "note": 0, "reading_excerpt": coverage["body"]},
          [], [], {1})
    link = {**decision, "original_note": 1, "original_excerpt": first["title"]}
    with pytest.raises(PassageReviewIssue, match="affected note"):
        check("Resolve the error in note_2.", link, [first, second], [None, None], {1, 2}, [first, second])
    with pytest.raises(PassageReviewIssue, match="affected wording"):
        check("Resolve the error in note_2.", {**link, "original_note": 2}, [first, second], [None, None],
              {1, 2}, [first, second])
    check("Resolve the error in note_2.", {**link, "note": 2, "reading_excerpt": second["body"],
                                         "original_note": 2, "original_excerpt": second["title"]},
          [first, second], [None, None], {1, 2}, [first, second])


def test_truncated_assessment_splits_and_resumes_only_the_unpaid_decision():
    from backend.domains.llm_wiki.passage_assessment import assess_proposal
    from backend.domains.llm_wiki.pdf_page_context import PageContext
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
    findings = ["Who reports A?", "Is B qualified?"]
    checkpoints = None
    for job, previous in [("one", ""), ("two", "one")]:
        reader, _, checkpoints = book("text", job, checkpoints, previous)
        sources = reader.origins[0]["segments"]
        source = sources[0]
        note = {"title": "Observation", "body_md": "The author reports an observation.",
                "citations": [{"segment_id": source["id"], "quote": source["text"]}]}
        calls = []
        def review(prompt, validate, timeout):
            request = json.loads(prompt)
            group = request["findings"]
            calls.append(group)
            if len(group) > 1:
                raise IncompleteReadingBatch()
            if job == "one" and group == findings[1:]:
                raise ReadingBudgetError("reading_budget_exhausted")
            answer = {"decisions": [{"findings": [1], "note": 1, "citation": 1, "reading_excerpt": note["body_md"],
                                     "reason": "The note attributes the text.", "status": "addressed"}],
                      "unresolved_issues": []}
            validate(answer)
            return encoded(answer), "reviewer"
        attach_reviewer(reader, review)
        def assess():
            return assess_proposal(reader, reader.dependencies.reviewer, {"reason": "An observation."}, [note],
                                   source, [source], source["text"], findings, [1], set(), PageContext([], []), ())
        if job == "one":
            with pytest.raises(ReadingBudgetError):
                assess()
            assert calls == [findings, findings[:1], findings[1:]]
        else:
            assert assess() == []
            assert calls == [findings[1:]]


def test_scoped_objection_survives_bad_or_incomplete_transport_and_cannot_move_to_another_note():
    from backend.domains.llm_wiki.assessment_evidence import AssessmentObjections, observe_assessment
    from backend.domains.llm_wiki.passage_assessment import check_decisions
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue

    first = {"title": "A", "body": "The author reports A.", "citations": [{"segment_id": "p", "quote": "A."}]}
    second = {"title": "B", "body": "The author establishes B.", "citations": [{"segment_id": "p", "quote": "B."}]}
    coverage = {"body": "A and B are reported.", "citations": first["citations"]}
    request = {"proposed_notes": [first, second], "original_note_positions": [1, 2],
               "coverage": coverage["body"], "coverage_citations": coverage["citations"]}
    problem = {"findings": [1], "note": 2, "citation": 1, "status": "unresolved", "reason": "B was a conjecture.",
               "reading_excerpt": second["body"]}
    for raw in (encoded({"decisions": [{**problem, "citation": 0}]}),
                '{"decisions":[' + encoded(problem) + ',{"findings":'):
        with pytest.raises(AssessmentObjections) as rejected_assessment:
            observe_assessment(raw, request)
        error = rejected_assessment.value
        finding, = error.issues
        assert finding.startswith("note_2:") and error.anchors[finding]["target"] == second
        accepted = {**problem, "note": 1, "status": "addressed", "reading_excerpt": first["body"]}
        with pytest.raises(PassageReviewIssue):
            check_decisions({"decisions": [accepted], "unresolved_issues": []}, {}, [first, second], coverage,
                            [finding], [1, 2], set(), [], error.anchors)

    coverage_objection = "The coverage reason turns the conjecture into a fact."
    accepted = {**problem, "note": 1, "status": "addressed", "reading_excerpt": first["body"]}
    with pytest.raises(PassageReviewIssue):
        check_decisions({"decisions": [accepted], "unresolved_issues": []}, {}, [first, second], coverage,
                        [coverage_objection], [1, 2], set(), [])
    omission = {**accepted, "note": 0, "reading_excerpt": coverage["body"]}
    check_decisions({"decisions": [omission], "unresolved_issues": []}, {}, [first], coverage,
                    ["note_2: B has no support."], [1], {2}, [])


def test_cutoff_keeps_only_a_complete_decision_after_global_issues_are_closed():
    from backend.domains.llm_wiki.assessment_evidence import partial_assessment

    decision = {"findings": [1], "note": 1, "citation": 1, "status": "addressed",
                "reason": "The original attributes it.", "reading_excerpt": "The author"}
    tail = ',{"findings":[2],"note":2,"reading_excerpt":"The'
    _, complete = partial_assessment('{"unresolved_issues":[],"decisions":[' + encoded(decision) + tail)
    assert complete == [decision]
    _, incomplete = partial_assessment('{"decisions":[' + encoded(decision) + tail)
    assert incomplete == []


def test_complete_invalid_sibling_and_cutoff_preserve_the_other_paid_finding():
    from backend.domains.llm_wiki.passage_assessment import assess_proposal
    from backend.domains.llm_wiki.pdf_page_context import PageContext
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
    findings = ["note_1: Attribute A.", "note_2: Qualify B.", "note_3: Attribute C."]
    def decision(n, citation=1, finding=None):
        return {"findings": [finding or n], "note": n, "citation": citation, "status": "addressed",
                "reason": "The original attributes this.", "reading_excerpt": "The author"}
    for truncated in (True, False):
        reader, _, _ = book("text", "partial")
        source = reader.origins[0]["segments"][0]
        notes = [{"title": v, "body_md": "The author reports " + v, "citations": [{"segment_id": source["id"], "quote": source["text"]}]} for v in "ABC"]
        calls = []
        def review(prompt, validate, timeout):
            request = json.loads(prompt)
            assert list(request["output_schema"]["properties"]) == ["unresolved_issues", "decisions"]
            group = request["findings"]
            calls.append(group)
            if group == findings:
                rows = [decision(1), decision(2, 0)]
                if truncated:
                    raise IncompleteReadingBatch('{"unresolved_issues":[],"decisions":[' + ",".join(map(encoded, rows)) + ',{"note":3')
            else:
                rows = [decision(findings.index(f) + 1, finding=i) for i, f in enumerate(group, 1)]
            answer = {"unresolved_issues": [], "decisions": rows}
            validate(answer)
            return encoded(answer), "reviewer"
        attach_reviewer(reader, review)
        assert assess_proposal(reader, reader.dependencies.reviewer, {"reason": "The author reports three findings."},
                               notes, source, [source], source["text"], findings, [1, 2, 3], set(), PageContext([], []), ()) == []
        assert calls == [findings, findings[1:2], findings[2:]]


def test_assessor_can_bind_two_named_originals_to_a_reconstruction_and_a_grounded_omission():
    from backend.domains.llm_wiki.audit_findings import covers_draft_finding
    from backend.domains.llm_wiki.assessment_evidence import AssessmentObjections, require_corrections
    coverage = {"body": "The measurement establishes B.", "citations": ["B"]}
    assert covers_draft_finding("Revise note_2 and note_3.", {0, 2}, [1, None], {2, 3}, {0: {3}, 2: {2}})
    assert not covers_draft_finding("Revise note_2 and note_3.", {0, 2}, [1, None], {2, 3}, {0: {2}, 2: {2}})
    with pytest.raises(AssessmentObjections) as rejected_assessment:
        require_corrections({"unresolved_issues": ["coverage: B is only a hypothesis."]}, [], [], coverage)
    anchor, = rejected_assessment.value.anchors.values()
    assert anchor["target"] == coverage and anchor["coverage"]


@pytest.mark.parametrize("language_finding", [
    "The coverage claims that B is established.", "La cobertura presenta B com un fet.",
    "La couverture présente B comme un fait.", "La cobertura presenta B como un hecho.",
])
def test_unstructured_coverage_keeps_its_original_scope_on_resume(language_finding):
    from backend.domains.llm_wiki.assessment_evidence import AssessmentObjections, check_anchor, require_corrections
    from backend.domains.llm_wiki.audit_findings import covers_draft_finding
    from backend.domains.llm_wiki.passage_assessment import unchanged_target
    coverage = {"body": "B was established.", "citations": ["B"]}
    corrected = {"body": "B was proposed as a hypothesis.", "citations": ["B"]}
    targets = [{"title": "A", "body": "A was observed.", "citations": ["A"]}]
    with pytest.raises(AssessmentObjections) as rejected_assessment:
        require_corrections({"unresolved_issues": [language_finding]}, targets, [1], coverage)
    finding, anchor = next(iter(rejected_assessment.value.anchors.items()))
    assert unchanged_target(anchor, targets, coverage["body"])
    assert not check_anchor(finding, {1}, targets, corrected, anchor, [1])
    assert check_anchor(finding, {0, 1}, targets, corrected, anchor, [1])
    assert covers_draft_finding("Correct the coverage and note_1.", {0, 1}, [1], set(), {1: {1}})


def test_cutoff_after_the_last_closed_array_can_resume_the_exact_receipt_without_billing():
    from backend.domains.llm_wiki.passage_assessment import assess_proposal
    from backend.domains.llm_wiki.pdf_page_context import PageContext
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
    reader, _, _ = book("text", "split")
    source = reader.origins[0]["segments"][0]
    note = {"title": "A", "body_md": "A was observed.", "citations": [{"segment_id": source["id"], "quote": source["text"]}]}
    calls = []
    limit = "The original attributes this observation."
    def review(prompt, validate, timeout):
        calls.append(json.loads(prompt)["findings"])
        row = {"findings": [1], "note": 1, "citation": 1, "status": "source_limitation", "reason": limit,
               "reading_excerpt": "A was observed."}
        raise IncompleteReadingBatch(encoded({"unresolved_issues": [], "decisions": [row]})[:-1])
    attach_reviewer(reader, review)
    for _ in range(2):
        result = assess_proposal(reader, reader.dependencies.reviewer, {"reason": "A was observed."}, [note],
                                 source, [source], source["text"], ["note_1: Check attribution."], [1], set(), PageContext([], []), ())
        assert result == [limit]
    assert len(calls) == 1


def test_explicit_decision_targets_override_subject_vocabulary_and_compound_objections_keep_both_targets():
    from backend.domains.llm_wiki.assessment_evidence import AssessmentObjections, check_anchor, original_targets, require_corrections
    from backend.domains.llm_wiki.passage_assessment import unchanged_target
    coverage = {"body": "The study reports participation.", "citations": ["participation"]}
    first = {"title": "Enrollment", "body": "100 enrolled.", "citations": ["100"]}
    incorrect = {"title": "Insurance", "body": "All were insured.", "citations": ["employees"]}
    corrected = {**incorrect, "body": "Only employees were insured."}
    targets = [first, incorrect]
    issue = "note_2 misstates insurance coverage as universal."
    for answer in ({"unresolved_issues": [issue]}, {"decisions": [{"status": "unresolved", "note": 2,
                    "citation": 1, "findings": [], "reason": issue, "reading_excerpt": "All were insured."}]}):
        with pytest.raises(AssessmentObjections) as rejected_assessment:
            require_corrections(answer, targets, [1, 2], coverage)
        finding, anchor = next(iter(rejected_assessment.value.anchors.items()))
        assert original_targets(anchor) == {2}
        assert not unchanged_target(anchor, [first, corrected], coverage["body"])
        assert check_anchor(finding, {2}, [first, corrected], coverage, anchor, [1, 2])
    with pytest.raises(AssessmentObjections) as compound:
        require_corrections({"unresolved_issues": ["The coverage reason and note_2 both say all were insured."]},
                            targets, [1, 2], coverage)
    finding, anchor = next(iter(compound.value.anchors.items()))
    changed_coverage = {**coverage, "body": "The study reports insurance for employees only."}
    assert unchanged_target(anchor, targets, changed_coverage["body"])
    assert unchanged_target(anchor, [first, corrected], coverage["body"])
    assert not unchanged_target(anchor, [first, corrected], changed_coverage["body"])
    assert check_anchor(finding, {0, 2}, [first, corrected], changed_coverage, anchor, [1, 2])


@pytest.mark.parametrize("replacements,required", [([], {0}), ([1], {2}), ([1, 2], {2, 3})])
def test_omissions_replacements_and_splits_follow_the_declared_claim(replacements, required):
    from backend.domains.llm_wiki.assessment_evidence import AssessmentObjections, check_anchor, require_corrections
    from backend.domains.llm_wiki.passage_assessment import check_decisions
    from backend.domains.llm_wiki.proposal_dispositions import bind_reconstructions, prior_reconstructions
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue

    coverage = {"body": "The survey gives no completion count.", "citations": ["survey and policy"]}
    first = {"title": "Enrollment", "body": "100 enrolled.", "citations": ["survey and policy"]}
    incorrect = {"title": "Outcome", "body": "Everyone completed.", "citations": first["citations"]}
    with pytest.raises(AssessmentObjections) as objection:
        require_corrections({"decisions": [{"note": 2, "citation": 1, "status": "unresolved", "reason": "Check completion."}]},
                            [first, incorrect], [1, None], coverage)
    previous = {"anchors": objection.value.anchors}
    finding, = previous["anchors"]
    identifier, = prior_reconstructions(previous)
    amended = {**first, "body": "100 adults enrolled."}
    corrected = {"title": "Study results", "body": "No completion figures were reported.", "citations": ["results"]}
    extra = {"title": "Schedule", "body": "The study took place on Tuesdays.", "citations": first["citations"]}
    notes = [amended, corrected, extra] if replacements else [amended, extra]
    positions = [1] + [None] * (len(notes) - 1)
    proposal = {"proposal_dispositions": {identifier: {"replacements": replacements, "reason": "The source gives no count."}}}
    anchors = bind_reconstructions(None, None, previous, proposal, notes, positions, coverage["body"], ())
    anchor = anchors[finding]
    assert check_anchor(finding, required, notes, coverage, anchor, positions)
    assert not check_anchor(finding, {1}, notes, coverage, anchor, positions)
    def row(n):
        return {"note": n, "findings": [1], "citation": 1, "reading_excerpt": (notes[n-1] if n else coverage)["body"],
                "status": "addressed", "reason": "The source reports no completion count.", "prior_checks": [{"prior": identifier,
                    "previous_excerpt": incorrect["body"], "disposition": "replacement" if n else "omission"}]}
    rows = [row(n) for n in required]
    check_decisions({"unresolved_issues": [], "decisions": rows}, {}, notes, coverage, [finding], positions, {2}, [], anchors)
    for wrong in ([row(1)], [{**rows[0], "prior_checks": []}]):
        with pytest.raises(PassageReviewIssue):
            check_decisions({"unresolved_issues": [], "decisions": wrong}, {}, notes, coverage, [finding], positions, {2}, [], anchors)
    contradictory = {**rows[0]["prior_checks"][0], "disposition": "omission" if replacements else "replacement"}
    for wrong in ([{**rows[0], "prior_checks": [contradictory, *rows[0]["prior_checks"]]}, *rows[1:]],
                  [*rows, row(1)], [*rows, {**row(1), "prior_checks": []}]):
        with pytest.raises(PassageReviewIssue):
            check_decisions({"unresolved_issues": [], "decisions": wrong}, {}, notes, coverage, [finding], positions, {2}, [], anchors)
    from backend.domains.llm_wiki.assessment_evidence import observe_assessment
    envelope = {"proposed_notes": notes, "original_note_positions": positions, "coverage": coverage["body"],
                "coverage_citations": coverage["citations"], "prior_assessment_targets": anchors}
    cutoff = '{"decisions":[{"note":' + str(rows[0]["note"]) + ',"prior_checks":[' + encoded(contradictory) + '],"reason":"'
    with pytest.raises(AssessmentObjections) as dispute:
        observe_assessment(cutoff, envelope)
    assert all(anchor["judgment_only"] for anchor in dispute.value.anchors.values())


def test_missing_legacy_declaration_requests_only_the_relationship_and_preserves_its_saved_proposal():
    from types import SimpleNamespace
    from backend.domains.llm_wiki.proposal_dispositions import bind_reconstructions, prior_reconstructions
    previous_note = {"title": "Outcome", "body": "Everyone completed.", "citations": ["survey"]}
    previous = {"anchors": {"Check completion.": {"coverage": False, "original_note": None, "target": previous_note}}}
    identifier, = prior_reconstructions(previous)
    new_note = {"title": "Schedule", "body": "Sessions were weekly.", "citations": ["survey"]}
    calls = []
    def ask(key, phase, payload, validate, schema, **options):
        calls.append((phase, tuple(payload["output_schema"]["properties"])))
        assert payload["new_notes"] == [new_note]
        answer = {"proposal_dispositions": {identifier: {"replacements": [], "reason": "The original omits the outcome."}}}
        validate(answer)
        return answer
    anchors = bind_reconstructions(SimpleNamespace(ask=ask), SimpleNamespace(identity="reviewer"), previous, {},
                                   [new_note], [None], "No results are given.", ("old-job",))
    assert anchors["Check completion."]["disposition"]["targets"] == [0]
    assert calls == [("source-disposition", ("proposal_dispositions",))]
