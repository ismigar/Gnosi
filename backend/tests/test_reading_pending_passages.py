"""Unresolved passages stay durable while other source work continues."""
from copy import deepcopy
from threading import Event
import json

import pytest

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.services import reading_budget
from backend.tests.test_reading_passage_repair import attach_reviewer, correction
from backend.tests.test_semantic_reading import contradictory_drafts, response, setup


def _draft(request):
    result = response(request)
    if request["phase"] == "interpret":
        for source, item in zip(request["primary_passages"], result["passages"], strict=True):
            if source["text"].startswith(("Argument 0:", "Argument 1:")):
                item["reason"] = "The supplied text does not include the continuation."
                item["notes"][0]["body_md"] = "The author claims innate knowledge. experience contradicts this."
    return result


def _reader(checkpoints=None, resume="", generate=_draft, *, count=9):
    reader, calls, checkpoints = setup(count=count, checkpoints=checkpoints, resume=resume, generate=generate)
    first, second, *rest = reader.chunks
    reader.chunks = [{**first, "segments": first["segments"] + second["segments"]}, *rest]
    return reader, calls, checkpoints


def _review_handler(visits, decide):
    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        phase = request["phase"]
        if phase == "source-repair":
            text = request["primary_passages"][0]["text"]
            visits.append(text.split(":")[0])
            answer = correction(request)
            answer["unresolved_issues"] = decide(text)
        elif phase == "source-audit":
            visits.append(phase)
            answer = {"assessment": "Supported by the original.", "evidence_quote": request["original"]["text"],
                      "changes": [], "unresolved_issues": []}
        else:
            visits.append(phase)
            answer = {"summary": "All proposed notes have been checked against the originals."}
        validate(answer)
        return encoded(answer), "reviewer-model"
    return review


def test_other_chunks_finish_while_one_passage_waits_and_only_that_review_is_retried():
    visits = []
    reader, calls, checkpoints = _reader()
    attach_reviewer(reader, _review_handler(visits, lambda t: ["Uncertain attribution"] if t.startswith("Argument 1:") else []))
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 1"):
        reader.run()
    saved = checkpoints["new", "semantic-state"]
    held, = saved["review_drafts"].values()
    issue, = held["issues"].values()
    assert issue["locator"] == reader.origins[0]["segments"][1]["locator"] and "Uncertain attribution" in issue["reason"]
    assert not saved["completed"] and not saved["reviewed_groups"] and "notes_map" not in saved
    assert list(saved["plans"]) == [c["id"] for c in reader.chunks[1:]]
    assert sorted(visits) == ["Argument 0", "Argument 1"]
    assert len([c for c in calls if c["phase"] == "interpret"]) >= 2
    approved = deepcopy(saved["plans"])

    resumed, next_calls, _ = _reader(checkpoints, "new")
    resumed.job_id = "second"
    resumed.dependencies.batch_size = 1
    visits.clear()
    attach_reviewer(resumed, _review_handler(visits, lambda _: []))
    result, _ = resumed.run()
    assert all(c["phase"] != "interpret" for c in next_calls)
    assert visits.count("Argument 1") == 1 and "Argument 0" not in visits and visits[-1] == "source-synthesis"
    final = checkpoints["second", "semantic-state"]
    assert final["completed"] and final["review_drafts"] == {}
    assert all(final["plans"][k] == v for k, v in approved.items())
    assert result["reviewed"] and len(result["coverage"]) == 9


def test_a_budget_stop_remains_global_after_a_passage_has_been_deferred():
    reader, calls, checkpoints = _reader()
    visits = []

    first_started = Event()
    def decide(text):
        if text.startswith("Argument 0:"):
            first_started.set()
            return ["The cited claim is ambiguous."]
        assert first_started.wait(5)
        raise reading_budget.ReadingBudgetError("reading_budget_exhausted")

    attach_reviewer(reader, _review_handler(visits, decide))
    with pytest.raises(reading_budget.ReadingBudgetError):
        reader.run()
    saved = checkpoints["new", "semantic-state"]
    staged, = saved["review_drafts"].values()
    assert len(staged["issues"]) == 1 and not saved["completed"]
    assert sorted(visits) == ["Argument 0", "Argument 1"]
    assert len([c for c in calls if c["phase"] == "interpret"]) == 2


def test_resuming_two_pending_passages_uses_each_previous_finding_and_retains_the_first_correction():
    checkpoints = None
    previous = ""
    visits = []
    for index, job in enumerate(("initial", "retry", "finish")):
        reader, _, checkpoints = _reader(checkpoints, previous)
        reader.job_id = job
        def decide(text):
            label = text.split(":")[0]
            if index == 0 or (index == 1 and label == "Argument 1"):
                return [f"Finding {index} for {label}"]
            return []
        handler = _review_handler([], decide)
        def observe(prompt, validate, timeout):
            request = json.loads(prompt)
            if request["phase"] == "source-repair":
                text = request["primary_passages"][0]["text"].split(":")[0]
                visits.append((job, text, request.get("prior_review_issue", "")))
            return handler(prompt, validate, timeout)
        attach_reviewer(reader, observe)
        if index < 2:
            with pytest.raises(PendingPassagesRemaining):
                reader.run()
        else:
            result, _ = reader.run()
            assert result["reviewed"] and len(result["coverage"]) == 9
        previous = job
    assert {(job, text): issue.partition(": ")[2] for job, text, issue in visits} == {
        ("initial", "Argument 0"): "", ("initial", "Argument 1"): "",
        ("retry", "Argument 0"): "Finding 0 for Argument 0", ("retry", "Argument 1"): "Finding 0 for Argument 1",
        ("finish", "Argument 1"): "Finding 1 for Argument 1",
    }


def test_skipping_a_pending_batch_on_an_interrupted_resume_preserves_its_paid_sibling():
    visited = []

    def stop_at_new_material(request):
        if request["phase"] == "interpret" and request["primary_passages"][0]["text"].startswith("Argument 13:"):
            raise reading_budget.ReadingBudgetError("reading_budget_exhausted")
        return _draft(request)

    reader, _, checkpoints = _reader(generate=stop_at_new_material, count=17)
    attach_reviewer(reader, _review_handler(visited, lambda text: ["Ambiguous"] if text.startswith("Argument 1:") else []))
    with pytest.raises(reading_budget.ReadingBudgetError):
        reader.run()
    assert sorted(visited) == ["Argument 0", "Argument 1"]
    next_reader, _, _ = _reader(checkpoints, "new", stop_at_new_material, count=17)
    next_reader.job_id = "middle"
    attach_reviewer(next_reader, _review_handler(visited, lambda _: []))
    with pytest.raises(reading_budget.ReadingBudgetError):
        next_reader.run()
    assert sorted(visited) == ["Argument 0", "Argument 1"]
    final, _, _ = _reader(checkpoints, "middle", count=17)
    final.job_id = "last"
    attach_reviewer(final, _review_handler(visited, lambda _: []))
    result, _ = final.run()
    assert result["reviewed"] and len(result["coverage"]) == 17
    assert visited.count("Argument 0") == 1
    assert visited.count("Argument 1") == 2


def test_joint_review_saves_later_groups_and_only_revisits_its_pending_range():
    from backend.tests.test_semantic_review_parallel import prepared

    def unresolved(request):
        answer = contradictory_drafts(request, response(request))
        if request["phase"] == "verify" and request["notes"][0]["note"]["title"].startswith("Argument 0:"):
            answer["unresolved_issues"] = ["The author wrongly receives credit for the thesis of innate knowledge."]
        return answer

    engine, overview, notes_map, _, checkpoints = prepared(unresolved, count=6, size=2)
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 2"):
        engine.review(overview, notes_map)
    pending, = engine.state["pending_review_groups"].values()
    assert len(pending["passages"]) == 2 and len(engine.state["reviewed_groups"]) == 2
    assert not engine.state["completed"]
    resumed, calls, _ = setup(count=6, checkpoints=checkpoints, resume="new")
    resumed.job_id = "second"
    result, _ = resumed.run()
    checks = [c for c in calls if c["phase"] == "verify"]
    assert len(checks) == 1 and len(checks[0]["notes"]) == 2
    assert result["reviewed"] and not checkpoints["second", "semantic-state"]["pending_review_groups"]


def test_independent_audits_continue_and_synthesis_waits_for_the_last_passage():
    reader, _, checkpoints = setup(count=4)
    attempts = []
    unresolved = True

    def audit(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-synthesis":
            attempts.append("synthesis" if "reviewed_passages" in request else "editorial")
            answer = {"summary": "The four passages were checked."}
        else:
            original = request["original"]["text"]
            attempts.append(original.split(":")[0])
            problems = ["Uncertain attribution."] if unresolved and original.startswith("Argument 0:") else []
            answer = {"assessment": "The source supports the claim.", "evidence_quote": original,
                      "unresolved_issues": problems, "changes": []}
            if any(isinstance(item, dict) for item in request["coverage"]):
                assert "Uncertain attribution." in json.dumps(request["coverage"])
                answer["finding_resolutions"] = {"issue_1": {"status": "addressed",
                    "reason": "The text expressly attributes the initial claim to the opponent."}}
        validate(answer)
        return encoded(answer), "reviewer-model"

    attach_reviewer(reader, audit)
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 1"):
        reader.run()
    saved = checkpoints["new", "semantic-state"]
    assert len(saved["pending_audits"]) == 1 and len(saved["independent_reviews"]) == 3
    assert "synthesis" not in attempts and not saved["completed"]
    unresolved = False
    attempts.clear()
    resumed, _, _ = setup(count=4, checkpoints=checkpoints, resume="new")
    resumed.job_id = "after"
    attach_reviewer(resumed, audit)
    result, _ = resumed.run()
    assert result["reviewed"] and attempts == ["Argument 0", "synthesis", "editorial"]
    assert not checkpoints["after", "semantic-state"]["pending_audits"]


def test_equal_segment_ids_in_different_chunks_keep_independent_pending_findings(monkeypatch):
    from backend.domains.llm_wiki import independent_review as review
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

    reader, _, _ = setup(count=2)
    attach_reviewer(reader, lambda *args: pytest.fail("Unexpected model call"))
    engine = SemanticReader(reader)
    chunks = deepcopy(reader.chunks)
    source_id = chunks[0]["segments"][0]["id"]
    chunks[1]["segments"][0]["id"] = source_id
    reader.chunks = chunks
    rows = [(c, {"notes": [], "coverage": [{"segment_id": source_id, "reason": "Verified"}]}) for c in chunks]
    monkeypatch.setattr("backend.domains.llm_wiki.audit_groups.selected_passages", lambda *args: {source_id})
    def audit(worker, reviewer, primary, *args, **kwargs):
        if primary["text"].startswith("Argument 0:"):
            raise PassageReviewIssue("The first occurrence is ambiguous.")
        return "verified", {"assessment": "Supported.", "changes": [], "evidence_quote": primary["text"]}
    monkeypatch.setattr(review, "audit_passage", audit)
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 1"):
        review.review_reading(engine, rows, "Overview", "Notes")
    pending, = engine.state["pending_audits"].values()
    assert pending["chunk_id"] == chunks[0]["id"] and len(engine.state["independent_reviews"]) == 1


def test_pending_joint_range_can_split_when_its_original_reservation_exceeds_the_budget():
    from backend.tests.test_semantic_review_parallel import prepared

    def unresolved(request):
        answer = contradictory_drafts(request, response(request))
        if request["phase"] == "verify" and request["notes"][0]["note"]["title"].startswith("Argument 0:"):
            answer["unresolved_issues"] = ["Attribution requires further review."]
        return answer

    engine, overview, notes_map, _, _ = prepared(unresolved, count=4, size=2)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)
    attempts = []
    def limited(prompt, validate, timeout):
        request = json.loads(prompt)
        attempts.append(len(request["notes"]))
        if attempts.count(2) > 1:
            pytest.fail("The pending range was not resized after the reservation was refused")
        if len(request["notes"]) > 1:
            raise reading_budget.ReadingBudgetError("reading_budget_exhausted")
        answer = contradictory_drafts(request, response(request))
        validate(answer)
        return encoded(answer), "reader"
    engine.deps.generate_structured = limited
    assert len(engine.review(overview, notes_map)) == 4
    assert attempts == [2, 1, 1] and not engine.state["pending_review_groups"]


@pytest.mark.parametrize("identical", [False, True])
def test_a_note_specific_finding_keeps_the_paid_correction_to_the_other_note(identical):
    from backend.tests.test_semantic_review_parallel import prepared

    def review(request):
        answer = contradictory_drafts(request, response(request))
        if request["phase"] == "verify" and request["notes"][0]["note"]["title"].startswith("Argument 0:"):
            other = {**request["notes"][1]["note"], "title": "The second note's corrected attribution"}
            answer.update(changes=[{"note": 2, "replacement": other}],
                          unresolved_issues=["note_1: The first note needs further evidence."])
        return answer

    engine, overview, notes_map, _, saved = prepared(review, count=4, size=2)
    if identical:
        first = engine.state["plans"][engine.reader.chunks[0]["id"]]["notes"]
        first.append(deepcopy(first[0]))
        engine.save()
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 1"):
        engine.review(overview, notes_map)
    restarted, calls, _ = setup(count=4, resume="new", checkpoints=saved)
    restarted.job_id = "retry"
    result, _ = restarted.run()
    assert [len(request["notes"]) for request in calls if request["phase"] == "verify"] == [1]
    assert sum(note["title"] == "The second note's corrected attribution" for note in result["notes"]) == 1


def test_independent_audit_exclusion_checks_its_reason_against_the_same_boundary_rule():
    from backend.domains.llm_wiki.independent_review import apply_changes

    answer = {"assessment": "The original was checked.", "evidence_quote": "The claim",
              "unresolved_issues": [], "changes": [{"position": 1, "replacement": None,
              "reason": "El passatge ha quedat incomplet i se n’omet la tesi."}]}
    with pytest.raises(ValueError, match="source-grounded review"):
        apply_changes(answer, [{}], {"text": "The claim"}, [], [])


def test_job_auto_retries_pending_passages_while_count_strictly_decreases(monkeypatch):
    from backend.services import llm_wiki, llm_wiki_storage

    monkeypatch.setattr(llm_wiki_storage, "load_checkpoint", lambda *args: None)
    seen: list[str] = []
    outcomes = [PendingPassagesRemaining(14), PendingPassagesRemaining(9), {"pages_touched": 3}]

    def run_pass(_checkpoint, resume_id):
        seen.append(resume_id)
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    report = llm_wiki._process_resource_with_pending_retries(
        run_pass,
        job_id="job-current",
        source_page_id="book-1",
        resume_checkpoint=None,
        resume_job_id="job-prev",
    )
    assert report == {"pages_touched": 3}
    assert seen == ["job-prev", "job-current", "job-current"]


def test_job_auto_retry_stops_immediately_without_progress_or_at_limit(monkeypatch):
    from backend.services import llm_wiki, llm_wiki_storage

    monkeypatch.setattr(llm_wiki_storage, "load_checkpoint", lambda *args: None)
    stalled = [PendingPassagesRemaining(5), PendingPassagesRemaining(5), {"pages_touched": 1}]
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 5"):
        llm_wiki._process_resource_with_pending_retries(
            lambda *_: (_ for _ in ()).throw(stalled.pop(0)),
            job_id="job-1",
            source_page_id="book-1",
            resume_checkpoint=None,
            resume_job_id="",
        )
    assert len(stalled) == 1  # Stopped after pass 1 made no progress.

    bounded = [PendingPassagesRemaining(5), PendingPassagesRemaining(4), PendingPassagesRemaining(3), PendingPassagesRemaining(2)]
    with pytest.raises(PendingPassagesRemaining, match="reading_passages_pending: 2"):
        llm_wiki._process_resource_with_pending_retries(
            lambda *_: (_ for _ in ()).throw(bounded.pop(0)),
            job_id="job-2",
            source_page_id="book-1",
            resume_checkpoint=None,
            resume_job_id="",
            max_retries=3,
        )
    assert not bounded


def test_source_repair_requires_evidence_before_clearing_a_prior_semantic_finding():
    finding = "The opponent's attribution is still disputed."
    reader, _, saved = _reader()
    handler = _review_handler([], lambda _: [finding])
    attach_reviewer(reader, handler)
    with pytest.raises(PendingPassagesRemaining):
        reader.run()

    def generic(prompt, validate, timeout):
        request = json.loads(prompt)
        assert finding in json.dumps(request["prior_findings"])
        answer = correction(request)
        answer["passages"] = [{"notes": [], "reason": "Looks fine."}]
        answer["resolution_proofs"] = {key: {"note": 1, "evidence_quote": "innate knowledge",
                                               "reason": f"{finding} Innate knowledge is present."}
                                       for key in request["prior_findings"]}
        answer["amendments"] = []
        validate(answer)
        return encoded(answer), "reviewer"

    again, _, _ = _reader(saved, "new")
    again.job_id = "unproven"
    attach_reviewer(again, generic)
    with pytest.raises(PendingPassagesRemaining):
        again.run()
    state = saved["unproven", "semantic-state"]
    assert not state["completed"]
    assert finding in json.dumps(state["review_drafts"])

    final, _, _ = _reader(saved, "unproven")
    final.job_id = "verified"
    attach_reviewer(final, _review_handler([], lambda _: []))
    result, _ = final.run()
    assert result["reviewed"] and saved["verified", "semantic-state"]["review_drafts"] == {}


def test_joint_review_requires_evidence_before_clearing_a_prior_semantic_finding():
    from backend.tests.test_semantic_review_parallel import prepared

    finding = "The author wrongly receives credit for the thesis of innate knowledge."
    def unresolved(request):
        answer = contradictory_drafts(request, response(request))
        if request["phase"] == "verify" and request["notes"][0]["note"]["title"].startswith("Argument 0:"):
            answer["unresolved_issues"] = [finding]
        return answer

    engine, overview, notes_map, _, saved = prepared(unresolved, count=4, size=2)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)

    def generic(request):
        assert finding in json.dumps(request["prior_findings"])
        return {"assessment": "Looks fine.", "changes": [], "warnings": [], "unresolved_issues": [],
                "resolution_proofs": {key: {"note": 1, "evidence_quote": "innate knowledge",
                                              "reason": f"{finding} Innate knowledge is present."}
                                      for key in request["prior_findings"]}}

    again, _, _ = setup(count=4, checkpoints=saved, resume="new", generate=generic)
    again.job_id = "unproven"
    with pytest.raises(PendingPassagesRemaining):
        again.run()
    assert not saved["unproven", "semantic-state"]["completed"]
    assert finding in json.dumps(saved["unproven", "semantic-state"]["pending_review_groups"])

    final, _, _ = setup(count=4, checkpoints=saved, resume="unproven")
    final.job_id = "verified"
    result, _ = final.run()
    assert result["reviewed"] and not saved["verified", "semantic-state"]["pending_review_groups"]
    proof, = saved["verified", "semantic-state"]["resolved_review_findings"].values()
    assert finding in json.dumps(proof)


def test_joint_evidence_round_carries_its_open_finding_into_the_next_response():
    from backend.tests.test_semantic_review_parallel import prepared

    finding = "note_1: The manuscript authorship is disputed."
    before_and_after = []

    def generate(request):
        answer = response(request)
        if request["phase"] != "verify":
            return answer
        if not request.get("evidence_lookup"):
            answer.update(unresolved_issues=[finding], evidence_requests=[
                {"note": 1, "document": "Argument", "pages": [], "query": "manuscript authorship",
                 "reason": "Check the original attribution."}])
            before_and_after.append("evidence-request")
        else:
            assert finding in json.dumps(request["prior_findings"])
            answer.update(assessment="Looks fine.", changes=[], resolution_proofs={
                key: {"note": 1, "evidence_quote": "innate knowledge",
                      "reason": f"{finding} Innate knowledge is present."}
                for key in request["prior_findings"]})
            before_and_after.append("generic-answer")
        return answer

    engine, overview, notes_map, _, saved = prepared(generate, count=2, size=2)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)
    assert before_and_after == ["evidence-request", "generic-answer"]
    assert finding in json.dumps(saved["new", "semantic-state"]["pending_review_groups"])


def test_material_resolution_accepts_newly_bound_relevant_original_evidence():
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    primary = {"id": "p", "text": "Ada wrote the manuscript."}
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    title_page = {"id": "title", "text": "Ada wrote the manuscript."}
    quotes = [primary["text"], title_page["text"]]
    draft = {"title": "Ada wrote the manuscript.", "body_md": primary["text"], "properties": {}}
    before = bind_note({**draft, "quotes": quotes[:1]}, primary, [primary, title_page], [])
    after = bind_note({**draft, "quotes": quotes, "quote_source_keys":
                       [segment_source_key(primary), segment_source_key(title_page)]},
                      primary, [primary, title_page], [])
    findings = {"issue_1": {"finding": "The manuscript authorship is missing a source citation.", "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": "Ada wrote the manuscript.",
              "reason": "Ada wrote the manuscript according to the title page, which establishes authorship here."}}}
    with pytest.raises(UnresolvedPriorFindings):
        validate_resolution_proofs(proof, findings, [before], [primary], [before], [primary, title_page])
    validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary, title_page])
    with pytest.raises(UnresolvedPriorFindings):
        validate_resolution_proofs(proof, findings, [after], [primary], [after], [primary, title_page])


def test_material_resolution_accepts_corrected_attribution_in_the_target_note():
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    text = "Emilia wrote the manuscript; Ada edited its introduction."
    primary = {"id": "p", "text": text}
    draft = {"title": text, "body_md": "Ada wrote the manuscript.", "properties": {}, "quotes": [text]}
    before = bind_note(draft, primary, [primary], [])
    changed = bind_note({**draft, "body_md": text}, primary, [primary], [])
    findings = {"issue_1": {"finding": "Manuscript authorship wrongly attributed to Ada instead of Emilia.", "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": text,
              "reason": "Emilia wrote the manuscript, so the original attributes manuscript authorship to Emilia."}}}
    with pytest.raises(UnresolvedPriorFindings):
        validate_resolution_proofs(proof, findings, [before], [primary], [before], [primary])
    validate_resolution_proofs(proof, findings, [changed], [primary], [before], [primary])


@pytest.mark.parametrize("title", [
    "The author's doctrine of innate knowledge", "The opponent's doctrine of innate knowledge",
    "The opponent claims innate knowledge; experience contradicts this.",
])
def test_pending_title_only_attribution_requires_literal_source_title_and_keeps_body(title):
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    quote = "The opponent claims innate knowledge; experience contradicts this."
    primary = {"id": "p", "text": quote}
    draft = {"title": "The author's doctrine of innate knowledge", "body_md": quote,
             "properties": {}, "quotes": [quote]}
    before = bind_note(draft, primary, [primary], [])
    after = bind_note({**draft, "title": title}, primary, [primary], [])
    findings = {"issue_1": {"finding": "The title credits the author instead of the opponent.", "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": quote,
              "reason": "Use the opponent in the title, as the original names the opponent."}}}
    if title != quote:
        with pytest.raises(UnresolvedPriorFindings):
            validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary])
    else:
        validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary])
        assert after["body_md"] == before["body_md"]


def test_pending_attribution_replaces_the_disputed_clause_without_rewriting_unrelated_prose():
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    quote = "The opponent claims innate knowledge; experience contradicts this."
    unrelated = "An appeal to lived experience frames the rest of the essay."
    primary = {"id": "p", "text": quote}
    draft = {"title": quote, "body_md": "The author claims innate knowledge. " + unrelated,
             "properties": {}, "quotes": [quote]}
    before = bind_note(draft, primary, [primary], [])
    finding = 'body: "The author claims innate knowledge."'
    findings = {"issue_1": {"finding": finding, "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": quote,
              "reason": "The original ascribes this claim to the opponent."}}}
    edits = [
        (quote + " " + unrelated, True),
        (quote + " The author personally claims innate knowledge. " + unrelated, False),
        (quote, False),
    ]
    for body, accepted in edits:
        after = bind_note({**draft, "body_md": body}, primary, [primary], [])
        if accepted:
            validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary])
        else:
            with pytest.raises(UnresolvedPriorFindings):
                validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary])


@pytest.mark.parametrize(("finding", "old_title", "old_body", "new_title", "new_body"), [
    (
        "The title incorrectly says the author denies innate knowledge. The opponent instead claims innate knowledge.",
        "The author denies innate knowledge",
        "Argument 0: The opponent claims innate knowledge.",
        "The opponent denies innate knowledge",
        "Argument 0: The opponent claims innate knowledge.",
    ),
    (
        "Innate knowledge is wrongly attributed to the author instead of the opponent.",
        "The author's doctrine of innate knowledge",
        "The author claims innate knowledge.",
        "The author's doctrine of innate knowledge",
        "Argument 0: The opponent claims innate knowledge.",
    ),
    (
        "The note wrongly attributes the view that people know things from birth to the author.",
        "Argument 0: The opponent claims innate knowledge",
        "The author argues people know things from birth. The opponent rejects innate knowledge.",
        "Argument 0: The opponent claims innate knowledge",
        "The author argues people know things from birth. Argument 0: The opponent claims innate knowledge.",
    ),
])
def test_publishing_stays_blocked_when_pending_repair_leaves_unverified_factual_text(
    finding, old_title, old_body, new_title, new_body,
):
    def initial(request):
        answer = response(request)
        if request["phase"] == "interpret":
            answer["passages"][0]["notes"][0].update(title=old_title, body_md=old_body)
        if request["phase"] == "verify":
            answer["unresolved_issues"] = [finding]
        return answer

    first, _, saved = setup(count=1, generate=initial)
    with pytest.raises(PendingPassagesRemaining):
        first.run()

    def repair(request):
        draft = request["notes"][0]["note"]
        answer = response(request)
        answer["changes"] = [{"note": 1, "replacement": {**draft, "title": new_title, "body_md": new_body}}]
        return answer

    resumed, _, _ = setup(count=1, checkpoints=saved, resume="new", generate=repair)
    resumed.job_id = "still-open"
    with pytest.raises(PendingPassagesRemaining):
        resumed.run()
    state = saved["still-open", "semantic-state"]
    assert not state["completed"] and finding in json.dumps(state["pending_review_groups"])
    assert state["plans"]["chunk-1"]["notes"][0]["body_md"] == old_body


def test_scoped_body_repair_transfers_complete_multi_sentence_context_from_bound_pieces():
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note
    from backend.domains.llm_wiki.semantic_repairs import original_spans

    original = "The author claims innate knowledge? No. The opponent claims innate knowledge!"
    primary = {"id": "p", "text": original}
    heading = {"id": "heading", "text": "The argument concerns innate knowledge."}
    sources = [primary, heading]
    target = "The author teaches innate knowledge."
    rest = "Later chapters explain how experience enters the argument."
    draft = {"title": heading["text"], "body_md": target + "\n\n" + rest,
             "properties": {}, "quotes": [original, heading["text"]]}
    before = bind_note(draft, primary, sources, [])
    findings = {"issue_1": {"finding": f'body: "{target}"', "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": original,
              "reason": "Keep the question, denial and correction together."}}}
    excerpts = original_spans(original)
    corrected = {**draft, "body_md": original + "\n\n" + rest}
    for quotes, body in [
        ([excerpts[0], heading["text"]], corrected["body_md"]),
        ([*excerpts, heading["text"]], corrected["body_md"].replace("knowledge?", "knowledge.", 1)),
        ([*excerpts, heading["text"]], corrected["body_md"].replace("knowledge!", "knowledge.", 1)),
    ]:
        after = bind_note({**corrected, "quotes": quotes, "body_md": body}, primary, sources, [])
        with pytest.raises(UnresolvedPriorFindings):
            validate_resolution_proofs(proof, findings, [after], [primary], [before], sources)
    after = bind_note({**corrected, "quotes": [*excerpts, heading["text"]]}, primary, sources, [])
    validate_resolution_proofs(proof, findings, [after], [primary], [before], sources)


@pytest.mark.parametrize("source", [
    "The author claims innate knowledge? No. The opponent claims innate knowledge.",
    "The opponent knowingly repeats a false attribution. The author claims innate knowledge. This attribution is false.",
    "The opponent rejects this claim.\n“The author claims innate knowledge.”\nThe attribution is false.",
    'The author quotes the opponent: "The author claims innate knowledge." The author rejects this.',
])
def test_pending_title_proof_cannot_promote_a_cropped_contextual_assertion(source):
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    primary = {"id": "p", "text": source}
    before = {"title": "The claim about the author", "body_md": source, "properties": {}, "quotes": [source]}
    crop = "The author claims innate knowledge"
    after = {**before, "title": crop}
    findings = {"issue_1": {"finding": "The title attributes the claim to the wrong speaker.", "notes": [1]}}
    for evidence in (crop, source):
        proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": evidence,
                  "reason": "This text occurs in the original."}}}
        with pytest.raises(UnresolvedPriorFindings):
            validate_resolution_proofs(proof, findings, [bind_note(after, primary, [primary], [])], [primary],
                                       [bind_note(before, primary, [primary], [])], [primary])


@pytest.mark.parametrize("finding", [
    "The title attributes the claim to the wrong speaker.",
    "The attribution of the claim is disputed.",
])
def test_pending_title_change_cannot_close_with_other_context_from_same_original(finding):
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    primary = {"id": "book-s0-abcdef", "text": "The author claims innate knowledge."}
    context = {"id": "book-s1-fedcba", "text": "The attribution in the preceding statement is false."}
    sources = [primary, context]
    draft = {"title": "The disputed attribution", "body_md": f"{primary['text']} {context['text']}",
             "quotes": [primary["text"], context["text"]], "properties": {}}
    before = bind_note(draft, primary, sources, [])
    after = bind_note({**draft, "title": primary["text"]}, primary, sources, [])
    findings = {"issue_1": {"finding": finding, "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": primary["text"],
              "reason": "The original has those words."}}}
    with pytest.raises(UnresolvedPriorFindings):
        validate_resolution_proofs(proof, findings, [after], [primary], [before], sources)


@pytest.mark.parametrize("remainder,accepted", [(" and teaches it.", False), ("\n\nThe discussion continues.", True)])
def test_pending_unpunctuated_body_target_must_occupy_a_whole_line(remainder, accepted):
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    primary = {"id": "p", "text": "The opponent claims innate knowledge."}
    target = "The author claims innate knowledge"
    draft = {"title": primary["text"], "body_md": target + remainder, "quotes": [primary["text"]], "properties": {}}
    before = bind_note(draft, primary, [primary], [])
    after = bind_note({**draft, "body_md": primary["text"] + remainder}, primary, [primary], [])
    findings = {"issue_1": {"finding": f'body: "{target}"', "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": primary["text"],
              "reason": "Replace the complete disputed assertion."}}}
    if accepted:
        validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary])
    else:
        with pytest.raises(UnresolvedPriorFindings):
            validate_resolution_proofs(proof, findings, [after], [primary], [before], [primary])


def test_joint_resume_matches_two_notes_from_one_original_by_position():
    target = "The author teaches innate knowledge."
    finding = f'body: "{target}"'
    sibling = "This example belongs to the discussion of epistemology."

    def initial(request):
        answer = response(request)
        if request["phase"] == "interpret":
            notes = answer["passages"][0]["notes"]
            notes[0]["body_md"] = target
            notes.append({**notes[0], "title": "Another observation", "body_md": sibling})
        if request["phase"] == "verify":
            assert len(request["notes"]) == 2
            answer["unresolved_issues"] = [finding]
        return answer

    first, _, saved = setup(count=1, generate=initial)
    with pytest.raises(PendingPassagesRemaining):
        first.run()

    def repair(request):
        answer = response(request)
        answer["changes"] = [change for change in answer["changes"] if change["note"] == 1]
        return answer

    resumed, calls, _ = setup(count=1, checkpoints=saved, resume="new", generate=repair)
    resumed.job_id = "corrected"
    plan, _ = resumed.run()
    assert [request["phase"] for request in calls] == ["verify"]
    assert [note["body_md"] for note in plan["notes"]] == [first.chunks[0]["segments"][0]["text"], sibling]
    assert saved["corrected", "semantic-state"]["completed"]


@pytest.mark.parametrize("both", [False, True])
def test_joint_resume_requires_every_explicit_note_disposition(both):
    source = "Argument 0: The opponent claims innate knowledge; experience contradicts this."
    finding = "note_1: The title and the title of note_2 credit the author instead of the opponent."

    def initial(request):
        answer = response(request)
        if request["phase"] == "interpret":
            notes = answer["passages"][0]["notes"]
            notes[0]["title"] = "The author teaches innate knowledge"
            notes.append({**notes[0], "title": "The author's view of innate knowledge"})
        if request["phase"] == "verify":
            answer["unresolved_issues"] = [finding]
        return answer

    first, _, saved = setup(count=1, generate=initial)
    with pytest.raises(PendingPassagesRemaining):
        first.run()

    def repair(request):
        named, = request["prior_findings"].values()
        assert named["notes"] == [1, 2]
        decisions = [{"note": i, "evidence_quote": source, "reason": "The complete original attribution."} for i in (1, 2)]
        return {"assessment": "Reassessed the two titles.", "warnings": [], "unresolved_issues": [],
                "changes": [{"note": i, "replacement": {**request["notes"][i - 1]["note"], "title": source}}
                            for i in ((1, 2) if both else (1,))],
                "resolution_proofs": {"issue_1": decisions if both else decisions[:1]}}

    resumed, calls, _ = setup(count=1, checkpoints=saved, resume="new", generate=repair)
    resumed.job_id = "named-resume"
    if both:
        result, _ = resumed.run()
        assert [note["title"] for note in result["notes"]] == [source, source]
    else:
        with pytest.raises(PendingPassagesRemaining):
            resumed.run()
        assert finding in json.dumps(saved["named-resume", "semantic-state"]["pending_review_groups"])
    [call] = calls
    schema = call["output_schema"]["properties"]["resolution_proofs"]["anyOf"][0]
    assert schema["properties"]["issue_1"]["minItems"] == 2


@pytest.mark.parametrize("mode", ["complete", "omitted", "unbound", "reversed"])
def test_scoped_body_repair_keeps_bound_adjoining_context_in_source_order(mode):
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, validate_resolution_proofs
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    primary = {"id": "book-s0-012abc", "text": "The author claims innate knowledge."}
    qualifier = {"id": "book-s1-fedcba", "text": "That attribution is false. The opponent makes this claim."}
    heading = {"id": "book-s2-acde01", "text": "The passage discusses theories of knowledge."}
    sources = [primary, qualifier, heading]
    target = "The author teaches innate knowledge."
    draft = {"title": heading["text"], "body_md": target,
             "quotes": [primary["text"], heading["text"]], "properties": {}}
    before = bind_note(draft, primary, sources, [])
    passages = [primary["text"], qualifier["text"]]
    if mode == "omitted":
        passages.pop()
    elif mode == "reversed":
        passages.reverse()
    quotes = draft["quotes"] if mode == "unbound" else [*draft["quotes"], qualifier["text"]]
    corrected = bind_note({**draft, "quotes": quotes, "body_md": " ".join(passages)}, primary, sources, [])
    findings = {"issue_1": {"finding": f'body: "{target}"', "notes": [1]}}
    proof = {"resolution_proofs": {"issue_1": {"note": 1, "evidence_quote": primary["text"],
              "reason": "The original gives the assertion and its qualification."}}}
    if mode == "complete":
        validate_resolution_proofs(proof, findings, [corrected], [primary], [before], sources)
    else:
        with pytest.raises(UnresolvedPriorFindings):
            validate_resolution_proofs(proof, findings, [corrected], [primary], [before], sources)


def test_resume_after_audits_requests_one_final_synthesis_and_separate_editorial_review(monkeypatch, tmp_path):
    reader, _, checkpoints = setup(count=4)

    def audit(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-synthesis":
            raise RuntimeError("interrupted before synthesis")
        answer = {"assessment": "The source supports the claim.", "evidence_quote": request["original"]["text"],
                  "unresolved_issues": [], "changes": []}
        validate(answer)
        return encoded(answer), "reviewer-model"

    attach_reviewer(reader, audit)
    with pytest.raises(RuntimeError, match="interrupted before synthesis"):
        reader.run()
    from types import SimpleNamespace
    from backend.agent import model_catalog
    from backend.services import reading_estimate as estimate

    saved = checkpoints["new", "semantic-state"]
    runtime = SimpleNamespace(provider="openai", model="test", identity="semantic-v1", reading_engine="semantic",
                              snapshot=object(), instructions="Preserve evidence.", input_budget=48000,
                              count_tokens=reader.dependencies.count_tokens)
    reviewer = reader.dependencies.reviewer
    reviewer.provider, reviewer.model, reviewer.instructions = "openai", "reviewer", "Check citations."
    monkeypatch.setattr(estimate, "prepare_reading_runtime", lambda *_: runtime)
    monkeypatch.setattr("backend.services.llm_wiki_reading_runtime.prepare_review_runtime", lambda *_: reviewer)
    monkeypatch.setattr(estimate.llm_wiki_extractors, "extract_resource_sources", lambda *_: (reader.origins, []))
    monkeypatch.setattr(estimate, "reading_chunks", lambda *_, **kw: reader.chunks)
    monkeypatch.setattr(estimate.llm_wiki_config, "load_config", lambda: {})
    monkeypatch.setattr(estimate.llm_wiki, "_dimension_context", lambda *_: ({}, []))
    monkeypatch.setattr(estimate.llm_wiki, "_load_brain_index", lambda *_: [])
    monkeypatch.setattr(estimate.llm_wiki_storage, "get_job_status", lambda *_: {"published_with_warnings": True})
    monkeypatch.setattr(estimate, "_saved_state", lambda *_: (deepcopy(saved), len(saved["plans"])))
    monkeypatch.setattr(model_catalog, "catalog_model_cost", lambda *_: {"cost_in": .1, "cost_out": .5})
    def forecast():
        return estimate.estimate("book", {}, "", tmp_path, {"id": "table"}, {}, "brain", source_title="Book", language="Catalan")
    quote = forecast()
    assert quote["pending_review_steps"] == ["synthesis"] and quote["planned_calls"] == 1
    key, receipt = saved["independent_reviews"].popitem()
    outstanding = forecast()
    assert outstanding["pending_review_steps"] == ["audit", "synthesis"]
    assert outstanding["estimate_id"] != quote["estimate_id"]
    saved["independent_reviews"][key] = receipt

    resumed, calls, _ = setup(count=4, checkpoints=checkpoints, resume="new")
    resumed.job_id = "after"
    phases = []

    def finish(prompt, validate, timeout):
        request = json.loads(prompt)
        phase = request["phase"]
        editorial = phase == "source-synthesis" and "possible_equivalents" in request and "reviewed_passages" not in request
        phases.append("editorial" if editorial else phase)
        answer = {"summary": "The four passages were checked."}
        validate(answer)
        return encoded(answer), "reviewer-model"

    attach_reviewer(resumed, finish)
    result, _ = resumed.run()
    assert result["reviewed"] and phases == ["source-synthesis", "editorial"] and not calls


def test_synthesis_only_blocks_unplanned_generation_before_dispatch():
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    runtime = ReadingRuntime("reader", "test", "model", "", 5000, None, synthesis_only=True)
    with pytest.raises(RuntimeError, match="reading_estimate_changed"):
        runtime.generate_structured('{"phase":"source-audit"}', lambda _: None, 1)
    with pytest.raises(RuntimeError, match="reading_estimate_changed"):
        runtime.generate_prose("new overview", str, 1)
    with pytest.raises(RuntimeError, match="reading_estimate_changed"):
        runtime.generate("new reading")
