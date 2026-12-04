import json
from threading import Event

import pytest

from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki import reading_concurrency
from backend.services import ai_usage_ledger, reading_budget


def reserve(key, characters):
    reading_budget.reserve(key, ["x" * characters], {"max_tokens": 1}, {"cost_in": 10, "cost_out": 10}, "test")


def settle(key, cost):
    with ai_usage_ledger.connect() as db:
        reading_budget.settle(db, key, cost)


def test_large_declined_passage_does_not_hide_affordable_passages(tmp_path, monkeypatch):
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    budget = reading_budget.configure(0.20)
    visited = []
    sent = []

    def review(item, _report):
        visited.append(item)
        reserve(item, 40000 if item == "large" else 700)
        sent.append(item)
        settle(item, "0.01")
        return "assessed"

    with reading_budget.session(budget):
        outcomes = reading_concurrency.repair_passages(["large", "short", "another"], review, workers=1)

    assert visited == ["large", "short", "another"]
    assert sent == ["short", "another"]
    assert str(outcomes["large"].error) == "reading_budget_exhausted"
    assert outcomes["another"].future.result() == "assessed"
    assert reading_budget.status(budget)["remaining_usd"] == pytest.approx(0.18)


def test_decline_rechecked_after_settlement_even_when_assessor_objects(tmp_path, monkeypatch):
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    budget = reading_budget.configure(0.15)
    reserved, declined = Event(), Event()
    sent = []
    attempts = []

    def review(item, _report):
        if item == "held":
            reserve(item, 7000)
            sent.append(item)
            reserved.set()
            assert declined.wait(5)
            settle(item, "0.005")
            raise PassageReviewIssue("The correction omits a qualification")
        assert reserved.wait(5)
        attempts.append(item)
        try:
            reserve(item, 1000)
        except reading_budget.ReadingReservationDeclined:
            declined.set()
            raise
        sent.append(item)
        settle(item, "0.01")
        return "assessed"

    with reading_budget.session(budget):
        outcomes = reading_concurrency.repair_passages(["held", "waiting", "following"], review, workers=2)

    assert attempts == ["waiting", "waiting", "following"]
    assert sent == ["held", "waiting", "following"]
    assert isinstance(outcomes["held"].error, PassageReviewIssue)
    assert outcomes["waiting"].future.result() == "assessed"
    assert reading_budget.status(budget)["spent_usd"] == pytest.approx(0.025)


def test_fatal_error_stops_further_passages_during_serial_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    budget = reading_budget.configure(0.10)
    visited = []

    def review(item, _report):
        visited.append(item)
        if item == "large":
            reserve(item, 40000)
        raise TimeoutError("provider outcome unknown")

    with reading_budget.session(budget):
        outcomes = reading_concurrency.repair_passages(["large", "ambiguous", "unvisited"], review, workers=1)
    assert visited == ["large", "ambiguous"]
    assert isinstance(outcomes["ambiguous"].error, TimeoutError)
    assert reading_budget.status(budget)["spent_usd"] == 0


def test_native_reader_resume_saves_later_affordable_passages(tmp_path, monkeypatch):
    from backend.domains.llm_wiki import semantic_reading
    from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
    from backend.tests.test_reading_passage_repair import attach_reviewer
    from backend.tests.test_reading_pending_passages import _review_handler
    from backend.tests.test_semantic_reading import response, setup

    def incomplete(request):
        answer = response(request)
        if request["phase"] == "interpret":
            for passage in answer["passages"]:
                passage["reason"] = "El fragmento está truncado."
        return answer

    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(semantic_reading, "REPAIR_WORKERS", 1)
    budget = reading_budget.configure(0.20)
    reader, _, checkpoints = setup(count=8, generate=incomplete)
    attach_reviewer(reader, _review_handler([], lambda _: ["The attribution needs review"]))
    with pytest.raises(PendingPassagesRemaining):
        reader.run()

    reader, calls, _ = setup(count=8, checkpoints=checkpoints, resume="new", generate=incomplete)
    reader.job_id = "resumed"
    accepted = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        assert request["phase"] == "source-repair"
        item = request["primary_passages"][0]["text"].partition(":")[0]
        reserve(item, 40000 if item == "Argument 0" else 700)
        accepted.append(item)
        settle(item, "0.003")
        return _review_handler([], lambda _: [])(prompt, validate, timeout)

    attach_reviewer(reader, review)
    with reading_budget.session(budget), pytest.raises(reading_budget.ReadingBudgetError):
        reader.run()
    state = checkpoints["resumed", "semantic-state"]
    assert len(accepted) == len(set(accepted)) == 7
    assert len(state["plans"]) >= 4
    assert not state["completed"] and state["review_drafts"] and not state["reviewed_groups"]
    assert not any(c["phase"] == "interpret" for c in calls)
    assert reading_budget.status(budget)["spent_usd"] == pytest.approx(0.021)
