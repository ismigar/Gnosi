"""A provisional PDF correction is never a certificate of its own accuracy."""
from types import SimpleNamespace
import pytest

from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki.semantic_review_execution import ask_batch, prepare_batch
from backend.domains.llm_wiki.semantic_review_findings import include_prior_findings
from backend.domains.llm_wiki.semantic_review import review_material
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.tests.test_semantic_review_parallel import prepared, response


def scenario(decide, attempts=None):
    def generate(req):
        if req["phase"] == "source-assessment":
            return decide(req)
        answer = response(req)
        if req["phase"] == "verify":
            assert "disputed_claims" in req and "prior_findings" not in req
            if attempts is not None and not attempts:
                attempts.append("unchanged")
                return answer
            note = dict(req["notes"][0]["note"], body_md="The author rejects the opponent's claim on the basis of experience.")
            answer["changes"] = [{"note": 1, "replacement": note}]
        return answer

    engine, gm, nm, calls, saved = prepared(generate, count=3, size=1)
    reader = engine.reader
    for i, chunk in enumerate(reader.chunks):
        chunk.update(kind="pdf")
        chunk["segments"][0]["locator"]["page"] = i + 1
    engine.state["autonomous_units"] = True
    engine.deps.reviewer = SimpleNamespace(identity="reviewer", count_tokens=len, input_budget=80000,
                                           generate_structured=engine.deps.generate_structured)
    _, entries, targets = review_material(reader, engine.state["plans"])
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    item = {"offset": 0, "size": 1, "prior_findings": ["note_1: Check attribution", "note_1: Check scope"]}
    engine.state["pending_review_groups"] = {keys.key(0, 1): item}
    batch = prepare_batch(engine, entries, targets, 0, gm, nm, set(), keys)
    assert batch.pdf_reviewer
    return reader, include_prior_findings(batch, {"pending": item}), calls, saved


def verdict(**changes):
    row = dict(note=1, citation=1, findings=[1, 2], reading_excerpt="The author rejects",
               reason="The original distinguishes the opponent from the author's position.", status="addressed")
    return dict(decisions=[dict(row, **changes)], unresolved_issues=[])


@pytest.mark.parametrize("bad", [dict(findings=[1]), dict(citation=200), dict(reading_excerpt="invented"),
                                 dict(status="unresolved"), dict(note=0)])
def test_pdf_requires_a_complete_independent_verdict(bad):
    reader, batch, calls, _ = scenario(lambda req: verdict(**bad))
    with pytest.raises(PassageReviewIssue):
        ask_batch(reader, batch)
    assert calls[-1]["phase"] == "source-assessment"


def test_resume_reuses_paid_proposal_and_keeps_proof():
    def decide(req):
        assert len(req["findings"]) == 2 and req["proposed_notes"][0]["body"].startswith("The author rejects")
        if not paused:
            paused.append(True)
            raise RuntimeError("pause")
        return verdict()
    paused = []
    reader, batch, calls, saved = scenario(decide)
    with pytest.raises(RuntimeError, match="pause"):
        ask_batch(reader, batch)
    result, _, _ = ask_batch(reader, batch)
    assert result["resolution_proofs"]["decisions"] == verdict()["decisions"]
    assert sum(c["phase"] == "verify" for c in calls) == 1
    assert any(k.startswith("joint-assessment-") for _, k in saved)


def test_replay_hints_get_fresh_originals_and_ignore_old_response():
    from dataclasses import replace
    from backend.domains.llm_wiki.disputed_review import preload
    reader, batch, _, saved = scenario(lambda req: verdict())
    batch = replace(batch, retrieved=[])
    key = f"semantic-review-{batch.key[:20]}-v{REVIEW_QUALITY_VERSION}-evidence-0"
    request = dict(note=1, document="Other", pages=[3])
    saved[reader.job_id, key] = {"answer": {"evidence_requests": [request], "assessment": "stale"}}
    assert preload(reader, batch) == batch
    request["document"] = "Argument"
    enriched = preload(reader, batch)
    assert enriched.retrieved[0]["text"] == reader.chunks[2]["segments"][0]["text"]
    assert "stale" not in str(enriched.payload)


def test_child_with_only_parent_label_keeps_its_objection():
    _, batch, _, _ = scenario(lambda req: verdict())
    issue = "note_12: verify context"
    result = include_prior_findings(batch, {"child": dict(offset=0, size=1, prior_findings=[issue],
                                                         prior_finding_offsets={issue: [0]})})
    assert result.payload["prior_findings"]["issue_3"] == {"finding": "note_1: verify context", "notes": [1]}


def test_unchanged_proposal_cannot_poison_resume():
    reader, batch, calls, saved = scenario(lambda req: verdict(), [])
    with pytest.raises(PassageReviewIssue, match="correction or new supporting evidence"):
        ask_batch(reader, batch)
    assert not any(key.startswith("joint-proposal-") for _, key in saved)
    result, _, _ = ask_batch(reader, batch)
    assert result["resolution_proofs"] and sum(c["phase"] == "verify" for c in calls) == 2


def test_new_retrieval_objection_promotes_the_followup_and_records_reviewer():
    from backend.domains.llm_wiki.semantic_review_execution import store_result
    def generate(req):
        if req["phase"] == "source-assessment":
            return verdict(findings=[1])
        answer = response(req)
        if req["phase"] == "verify":
            if not req.get("provisional_review") and not req.get("disputed_claims"):
                answer.update(unresolved_issues=["note_1: Check attribution"], evidence_requests=[
                    dict(note=1, reason="Need the author", document="Argument", query="", pages=[2])])
            else:
                assert "disputed_claims" in req and "resolution_proofs" not in req["output_schema"]["required"]
                note = dict(req["notes"][0]["note"], body_md="The author rejects the opponent's claim on the basis of experience.")
                answer["changes"] = [{"note": 1, "replacement": note}]
        return answer
    engine, gm, nm, calls, _ = prepared(generate, count=3, size=1)
    reader = engine.reader
    for i, chunk in enumerate(reader.chunks):
        chunk.update(kind="pdf")
        chunk["segments"][0]["locator"]["page"] = i + 1
    engine.state["autonomous_units"] = True
    engine.deps.reviewer = SimpleNamespace(identity="reviewer", count_tokens=len, input_budget=80000,
                                           generate_structured=engine.deps.generate_structured)
    _, entries, targets = review_material(reader, engine.state["plans"])
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    batch = prepare_batch(engine, entries, targets, 0, gm, nm, set(), keys)
    assert not batch.pdf_reviewer
    store_result(engine, batch, ask_batch(reader, batch))
    assert calls[-1]["phase"] == "source-assessment"
    assert engine.state["pdf_review_revisions"][batch.key] == "reviewer"
    from backend.domains.llm_wiki.semantic_review_execution import run_review_queue
    from backend.services.reading_review_forecast import _known, Group
    calls.clear()
    fresh = prepare_batch(engine, entries, targets, 0, gm, nm, set(), keys)
    assert run_review_queue(engine, iter([fresh]), set(), keys)
    assert not calls
    engine.deps.reviewer.identity = "next"
    assert _known(reader, engine.state, "next")[1][Group(False, True)] == 2
    assert run_review_queue(engine, iter([fresh]), set(), keys)
    assert "disputed_claims" in calls[0]
    assert calls[-1]["phase"] == "source-assessment"
    assert engine.state["pdf_review_revisions"][batch.key] == "next"
    assert engine.state["invalidated_review_groups"][batch.key]["receipt"]["proofs"]["assessment"] != engine.state["resolved_review_findings"][batch.key]["proofs"]["assessment"]
