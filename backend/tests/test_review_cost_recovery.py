"""Review retries must preserve paid work without serializing the rest of the book."""
import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import semantic_review_execution as execution
from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
from backend.services import agent_execution
from backend.services.agent_execution_models import AgentOperation
from backend.tests.test_agent_execution import runtime as runtime
from backend.tests.test_semantic_reading import response
from backend.tests.test_semantic_review_parallel import prepared


def test_local_split_does_not_repeat_or_unbatch_unrelated_notes(monkeypatch):
    monkeypatch.setattr(execution, "REVIEW_WORKERS", 1)
    batches = []

    def generate(request):
        if request["phase"] == "verify":
            titles = [entry["note"]["title"] for entry in request["notes"]]
            batches.append(titles)
            if titles[0].startswith("Argument 4:") and len(titles) > 1:
                raise IncompleteReadingBatch()
        return response(request)

    engine, gm, nm, _, checkpoints = prepared(generate, count=16, size=4)
    original = deepcopy(engine.state["plans"])
    assert len(engine.review(gm, nm)) == 16
    assert engine.state["plans"] == original
    assert list(map(len, batches)) == [4, 4, 2, 1, 1, 2, 4, 4]
    saved = checkpoints["new", "semantic-state"]
    assert sum(saved["reviewed_ranges"].values()) == 16
    assert saved["reviewed_ranges"]["12"] == 4


def test_legacy_pdf_resume_preserves_singletons_but_releases_untouched_tail():
    state = {"review_size_limit": 1, "pdf_review_revisions": {"a": "reviewer"},
             "reviewed_ranges": {"0": 4, "5": 1},
             "pending_review_groups": {"b": {"offset": 4, "size": 3}},
             "evidence_round_findings": {"c": {"offset": 7, "size": 1}}}
    execution.localize_legacy_limit(state, 16)
    assert [execution.review_capacity(state, i, 16) for i in range(4, 8)] == [1] * 4
    assert execution.review_capacity(state, 8, 16) == 8
    assert execution.review_capacity(state, 0, 16) == 4
    assert state["reviewed_ranges"] == {"0": 4, "5": 1}


@pytest.mark.parametrize("phase,expected", [("verify", 8192), ("source-audit-batch", 4096)])
def test_single_note_verification_can_finish_evidence_round(runtime, monkeypatch, phase, expected):
    _, snapshot = runtime
    captured = {}

    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: "compiled"), {}

    monkeypatch.setattr("backend.agent.factory.create_agent_workflow", workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="knowledge.process-source.phase",
        input=json.dumps({"phase": phase, "provisional_review": {"changes": []}}),
        options={"reading_review_notes": 1})
    asyncio.run(agent_execution._operation_application(request, snapshot, {}, None))
    assert captured["operation_max_output_tokens"] == expected


def test_resume_forecast_counts_accepted_notes_and_does_not_change_checkpoint():
    from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
    from backend.services.reading_semantic_estimate import phase_estimate

    engine, gm, nm, _, _ = prepared(count=16, size=4)
    engine.review(gm, nm)
    engine.deps.instructions = "Read carefully."
    saved = deepcopy(engine.state)
    saved.update(review_size_limit=1, review_quality_version=REVIEW_QUALITY_VERSION,
                 reviewed_ranges={"0": 4, "5": 1}, reviewed_groups={"a": {}, "b": {}},
                 pdf_review_revisions={"a": "reviewer", "b": "reviewer"},
                 pending_review_groups={"parent": {"offset": 4, "size": 4}})
    previous = deepcopy(saved)
    estimate = phase_estimate(engine.deps, engine.reader.chunks, [], [], saved, 4)
    # Three pending singletons and two fresh groups of four.
    assert estimate["phase_calls"]["review"] == 5
    assert saved == previous


def test_forecast_uses_local_splits_even_before_first_accepted_group(monkeypatch):
    from backend.services.reading_semantic_estimate import phase_estimate

    monkeypatch.setattr(execution, "REVIEW_WORKERS", 1)
    sizes = []

    def generate(request):
        if request["phase"] == "verify":
            sizes.append(len(request["notes"]))
            if len(sizes) <= 5:
                raise IncompleteReadingBatch()
        return response(request)

    engine, gm, nm, _, _ = prepared(generate, count=16, size=16)
    del engine.state["review_size_limit"]
    engine.deps.instructions = "Review."
    with pytest.raises(IncompleteReadingBatch):
        engine.review(gm, nm)
    assert sizes == [16, 8, 4, 2, 1]
    forecast = phase_estimate(engine.deps, engine.reader.chunks, [], [], engine.state, 4)
    assert len(engine.review(gm, nm)) == 16
    assert sizes[5:] == [1, 1, 2, 4, 8]
    assert forecast["phase_calls"]["review"] == len(sizes[5:])
