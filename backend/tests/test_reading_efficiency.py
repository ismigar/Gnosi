"""Offline cost and fidelity controls for the adaptive reader."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import pre_review_consolidation as stage
from backend.domains.llm_wiki.adaptive_audits import expand
from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch, grow_after_success, lowered
from backend.domains.llm_wiki.reading_navigation import navigation
from backend.services.reading_outcomes import outcomes, unchanged
from backend.tests.test_pre_review_consolidation import _fake_engine
from backend.tests.test_semantic_reading import setup, response
from scripts.reading_fidelity import reference, compare


def test_recover_capacity_after_a_difficult_batch_without_losing_evidence():
    sizes = []

    def interrupted(request):
        if request["phase"] == "interpret":
            sizes.append(len(request["primary_passages"]))
            if len(sizes) == 1:
                raise IncompleteReadingBatch()
        return response(request)

    reader, _, saved = setup(count=32, generate=interrupted)
    result, _ = reader.run()
    assert sizes.count(2) >= 4 and sizes[-1] == 4
    assert len({n["source_segment_id"] for n in result["notes"]}) == 32
    assert saved["new", "semantic-state"]["batch_size_limit"] == 4


def test_repeated_limit_reductions_back_off_and_respect_user_cap():
    state = {"batch_size_limit": 1}
    lowered(state)
    lowered(state)
    for _ in range(7):
        grow_after_success(state, 2, 1)
    assert state["batch_size_limit"] == 1
    resumed = deepcopy(state)
    grow_after_success(resumed, 2, 1)
    for _ in range(20):
        grow_after_success(resumed, 2, 2)
    assert resumed["batch_size_limit"] == 2


def test_navigation_keeps_scope_relevant_material_and_exceptions():
    context = "Opening thesis. Scope. " + "A separate field concerns botany and ecosystems. " * 24
    context += "Mira rejects weekly voting. Neighbour. Tides track lunar cycles. Conclusion."
    engine = SimpleNamespace(state={"reading_efficiency": 1}, deps=SimpleNamespace(count_tokens=len))
    chunks = [dict(segments=[dict(text="The lunar cycle affects tides.")])]
    short = navigation(engine, chunks, context)
    assert len(short) < len(context)
    assert all(t in short for t in ("Opening", "Scope", "Mira rejects", "Tides track", "Conclusion"))
    chunks[0]["segments"][0]["text"] = "Mira does not support voting."
    assert navigation(engine, chunks, context) == context
    engine.state.clear()
    assert navigation(engine, [dict(segments=[dict(text="lunar")])], context) == context


def test_disjoint_grounded_drafts_skip_optional_model_but_shared_sources_do_not(monkeypatch):
    engine = _fake_engine(notes_per_chunk=3)
    engine.state["reading_efficiency"] = 1
    topics = ["Tides follow lunar cycles", "Glaciers slowly carve valleys", "Birds migrate each winter"]
    for chunk in engine.reader.chunks:
        notes = engine.state["plans"][chunk["id"]]["notes"]
        chunk["segments"] = []
        for i, text in enumerate(topics):
            key = f"{chunk['id']}-{i}"
            chunk["segments"].append(dict(id=key, text=text))
            notes[i].update(title=text, body_md=text, source_segment_id=key, citations=[dict(segment_id=key, quote=text)])
    engine.state["plans"]["chunk-2"]["notes"][0]["body_md"] += " Glaciers affect tides."
    calls = []

    def ask(key, *_):
        calls.append(key)
        return {"keep": [1, 2, 3], "merge": [], "drop": []}

    monkeypatch.setattr(stage, "reading_worker", lambda _: SimpleNamespace(ask=ask, models=[]))
    stage.consolidate_overdense_plans(engine, "")
    assert calls == ["pre-review-consolidate-chunk-2"]
    assert len(engine.state["distinct_chunks"]) == 3
    assert all(len(p["notes"]) == 3 for p in engine.state["plans"].values())


def test_severe_omission_rechecks_chapter_and_earlier_similar_passages():
    reviewed = []
    for chapter in ("Early", "Late"):
        segments = [dict(id=chapter + str(i), text="plain text", locator={"chapter": chapter}) for i in range(6)]
        reviewed.append((dict(origin_id="book", segments=segments), {"notes": [{"source_segment_id": chapter + "5"}]}))
    case = SimpleNamespace(primary=reviewed[1][0]["segments"][2], occurrence="late", chunk=reviewed[1][0], drafts=[])
    accepted = {"late": ({"changes": [{"position": 0}]}, [])}
    state = {"reading_efficiency": 1}
    assert expand(state, reviewed, [case], accepted, set())
    extra = state["adaptive_passages"]
    assert set(extra) >= {"Late0", "Late1", "Late3", "Late4"}
    assert len([k for k in extra if k.startswith("Early")]) == 1
    assert "Early5" not in extra and "Late5" not in extra
    assert not expand(deepcopy(state), reviewed, [case], accepted, set())


def test_report_distinguishes_paid_corrections_from_reuse_and_verified_ideas():
    state = dict(completed=True, final_note_count=4, independent_reviews={
        "current": {"answer": {"changes": [{"position": 0, "replacement": {"title": "New"}}, {"position": 1}]}},
        "old": {"reused": True, "answer": {"changes": []}}})
    usage = [dict(phase="source-audit", settled_usd=.12, unsettled=0)]
    metrics = outcomes(state, usage)
    assert metrics["audit_usd_per_change"] == .06 and metrics["audit_usd_per_addition"] == .12
    assert metrics["usd_per_final_note"] == .03 and metrics["reused_audits"] == 1
    usage[0]["unsettled"] = 1
    assert outcomes(state, usage)["audit_usd_per_change"] is None
    assert unchanged('{"p1":{"unresolved_issues":[]}}', "source-audit-batch")
    assert not unchanged('{"changes":[],"warnings":["unclear"]}', "verify")
    assert unchanged("not available", "verify") is None
    before, after = reference(), reference()
    before["notes"].pop()
    before["settled_usd"], after["settled_usd"] = .10, .12
    assert compare(before, after)["marginal_usd_per_gained_idea"] == pytest.approx(.02)
    assert compare(after, before)["net_saving_usd"] is None


@pytest.mark.parametrize("shared", ["EU aid cap is ten per day", "a cap of ten", "45", "UN", "tax cut", "tax", "X"])
def test_shared_short_claim_or_identifier_still_goes_to_consolidation(shared):
    from backend.domains.llm_wiki.consolidation_sources import clearly_distinct
    notes = []
    for title, scope in [("Limits", "under current funding rules"), ("Ceiling", "across regional programmes"),
                         ("Maximum", "during winter months")]:
        body = f"{shared} {scope}"
        notes.append(dict(title=title, body_md=body, source_segment_id=title,
                          citations=[dict(segment_id=title, quote=body)]))
    assert not clearly_distinct(notes)
