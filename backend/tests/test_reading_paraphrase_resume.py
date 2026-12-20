"""Compare incremental interpretation and an independent fresh run."""
from copy import deepcopy

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.tests.test_resource_reading_improvements import (
    _audit, attach_reviewer, finalize_origin, identity_parts, reading_chunks, reusable_drafts, setup,
)
from backend.tests.test_semantic_reading import response


def paraphrase(request):
    answer = response(request)
    if request["phase"] == "interpret":
        answer.update(questions=[], contradictions=[])
        for passage in answer["passages"]:
            passage["notes"][0].update(title="The opponent and experience",
                                       body_md="Experience contradicts the opponent's claim of innate knowledge.")
    return answer


def test_new_example_reuses_grounded_drafts_without_trusting_old_audits():
    reader, calls, checkpoints = setup(count=12, generate=paraphrase)
    attach_reviewer(reader, _audit)
    reader.run()
    old = checkpoints["new", "semantic-state"]
    baseline = deepcopy(reader.origins[0])

    def edit(i, suffix):
        source = deepcopy(baseline)
        source["segments"][i]["text"] += suffix
        reader.origins = [finalize_origin(source)]
        reader.chunks = reading_chunks(reader.origins, budget=1500, count=reader.dependencies.count_tokens)
        parts = identity_parts("semantic-v1", reader.chunks, [], [])
        return reusable_drafts(old, parts, old["reading_context"], reader.origins, reader.chunks, [], "reviewer-sol-medium")

    assert not edit(-1, " In conclusion, the argument was wrong.")
    assert not edit(4, " Knowledge is innate.")
    assert not edit(4, " This concerns only 20 subjects.")
    seeded = edit(4, " A new example.")
    assert len(seeded["plans"]) == 9
    assert not seeded.get("prior_audit_offers")
    assert all(obs["review_passages"] for obs in seeded["observations"].values())
    reader.job_id = "revised"
    reader.dependencies.draft_source = {"job": "new", "digest": canonical_hash(seeded)}
    calls.clear()
    result, _ = reader.run()
    assert sum(len(c["primary_passages"]) for c in calls if c["phase"] == "interpret") == 3
    assert sum(len(c["notes"]) for c in calls if c["phase"] == "verify") == 12
    fresh, _, _ = setup(count=12, generate=paraphrase)
    attach_reviewer(fresh, _audit)
    fresh.origins, fresh.chunks = reader.origins, reader.chunks
    expected, _ = fresh.run()
    assert result["notes"] == expected["notes"] and result["summary"] == expected["summary"]
