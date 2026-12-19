"""A disputed note can move only with independently assessed, unambiguous original evidence."""
from types import SimpleNamespace
import pytest

from backend.domains.llm_wiki.semantic_review import review_material
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.tests.test_semantic_review_parallel import prepared, response
from backend.tests.test_disputed_review import verdict


def case(*, external=False, status="addressed", ambiguous=False, existing=False):
    def generate(req):
        if req["phase"] == "source-assessment":
            assert req["earlier_primary"] == original["id"]
            assert req["primary"] == corrected["id"]
            return verdict(findings=[1], status=status)
        answer = response(req)
        if req.get("disputed_claims"):
            note = dict(req["notes"][0]["note"], body_md="The author rejects the opponent's claim on the basis of experience.",
                        quotes=[corrected["text"]])
            answer["changes"] = [{"note": 1, "replacement": note}]
        return answer

    engine, gm, nm, calls, _ = prepared(generate, count=3, size=1)
    reader = engine.reader
    for i, chunk in enumerate(reader.chunks):
        chunk.update(kind="pdf")
        chunk["segments"][0]["locator"]["page"] = i + 1
    original = reader.chunks[0]["segments"][0]
    corrected = reader.chunks[1]["segments"][0]
    if existing:
        draft = engine.state["plans"][reader.chunks[0]["id"]]["notes"][0]
        draft["body_md"] = "The author rejects the opponent's claim on the basis of experience."
        draft["citations"].append({"segment_id": corrected["id"], "quote": corrected["text"]})
    if external:
        reader.chunks[1]["origin_id"] = "different document with the same label"
    if ambiguous:
        reader.chunks[2]["segments"][0]["text"] = corrected["text"]
    engine.state["autonomous_units"] = True
    engine.deps.reviewer = SimpleNamespace(identity="reviewer", count_tokens=len, input_budget=80000,
                                           generate_structured=engine.deps.generate_structured)
    _, entries, targets = review_material(reader, engine.state["plans"])
    key = ReviewCheckpointKeys(entries, [t[4] for t in targets]).key(0, 1)
    engine.state["pending_review_groups"] = {key: {"offset": 0, "size": 1, "passages": {"a": {}}, "prior_findings": ["note_1: Wrong primary"]}}
    return engine, gm, nm, calls, key


@pytest.mark.parametrize("existing", [False, True])
def test_reanchor_requires_assessment_moves_coverage_and_replays_without_calls(existing):
    engine, gm, nm, calls, key = case(existing=existing)
    reviewed = engine.review(gm, nm)
    assert not reviewed[0][1]["notes"]
    assert "moved" in reviewed[0][1]["coverage"][0]["reason"]
    assert len(reviewed[1][1]["notes"]) == 2
    moved = reviewed[1][1]["notes"][-1]
    assert moved["source_segment_id"] == moved["citations"][0]["segment_id"] == reviewed[1][0]["segments"][0]["id"]
    assert engine.state["resolved_review_findings"][key]["proofs"]["reanchor"]
    request = next(c for c in calls if c.get("disputed_claims"))
    selection = quote_selection(request)
    assert any(selection.quotes[i] == moved["citations"][0]["quote"] for i in selection.primary_ids[0])
    calls.clear()
    assert engine.review(gm, nm) == reviewed
    assert not calls


@pytest.mark.parametrize("options", [{"external": True}, {"status": "unresolved"}, {"ambiguous": True}])
def test_bad_reanchor_never_enters_accepted_groups(options):
    engine, gm, nm, calls, key = case(**options)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(gm, nm)
    assert key not in engine.state["reviewed_groups"]
    assert key in engine.state["pending_review_groups"]


def test_saved_reanchor_is_bound_to_the_assessed_wording():
    from backend.domains.llm_wiki.semantic_review import review_plans
    engine, gm, nm, calls, key = case()
    engine.review(gm, nm)
    calls.clear()
    engine.state["reviewed_groups"][key]["changes"][0]["replacement"]["title"] = "Unverified alternative"
    with pytest.raises(ValueError, match="independent assessment"):
        review_plans(engine, gm, nm, checkpoints_only=True)
    assert not calls
