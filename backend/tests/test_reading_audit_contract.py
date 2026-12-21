"""Cross-stage regressions for reading cost and evidence coverage."""
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import semantic_review_evidence as lookup
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.interpretation_context import distinct_observations
from backend.domains.llm_wiki.review_selection import mandatory_passages, sample_passages
from backend.domains.llm_wiki.review_risk import missing_limits
from backend.domains.llm_wiki.structured_overview import extract_with_overview
from backend.services import llm_wiki_storage as storage
from scripts.reading_fidelity import reference, compare


@pytest.mark.parametrize("library", [False, True])
@pytest.mark.parametrize("key,value", [
    ("title", "Opposite conclusion"), ("summary", "987654 subjects."),
    ("source_segment_id", "missing"), ("source_limitations", ["illegible"])])
def test_visible_drift_blocks_savings(key, value, library):
    candidate = reference(library)
    target = candidate if key == "summary" else candidate["notes"][0]
    target[key] = value
    assert not compare(reference(library), candidate, library=library)["quality_passed"]


def test_nested_headings_do_not_hide_remote_contradictions():
    chunks = [dict(id=str(i), segments=[dict(id=str(i), text="Magnetisme" if i in (8, 121) else "Paisatge",
              locator={"section_path": [dict(key=str(i//60), title="Chapter"), dict(key=str(i), title="Subtitle")]})])
              for i in range(240)]
    sample = sample_passages(chunks, granularity="balanced")
    assert len(sample) == 16 and not sample.intersection({"8", "121"})
    key = "semantic-extract-" + fingerprint(["121"])[:20]
    state = dict(overview_route="full", observations={key: dict(review_passages=[], contradictions=["Magnetisme incompatible"])})
    engine = SimpleNamespace(state=state, reader=SimpleNamespace(chunks=chunks), overview=lambda: "map", extract=lambda _: None)
    assert extract_with_overview(engine) == "map"
    assert {"8", "121"} <= mandatory_passages(chunks, state, "balanced")


@pytest.mark.parametrize("condition", ["únicament amb refrigeració", "només durant la tardor", "30 dies si hi ha rebut"])
def test_missing_condition_across_notes(condition):
    source = "Vigent " + condition
    assert missing_limits(source, [{"body_md": "Vigent"}])
    assert not missing_limits(source, [{"body_md": "Vigent"}, {"body_md": condition}])


def test_lookup_budgets_the_added_view_once():
    first = dict(id="1", text="catalitzador " + "a"*6800, locator=dict(page=2))
    other = dict(first, id="2", locator=dict(page=3))
    request = dict(document="", pages=[], query="catalitzador")
    assert lookup.retrieve([first], [request], [], len, 12000)[0] == [first]
    pages = [dict(request, pages=[2, 3], query="")]
    assert lookup.retrieve([first, other], pages, [first], len, 12000)[0] == [other]
    with pytest.raises(RuntimeError, match="complete pages"):
        lookup.retrieve([first, other], pages, [], len, 12000)


def test_observation_frequency_preserves_distinct_voices():
    rows = distinct_observations({"a": {"claim": "yes"}, "b": {"claim": "no"}, "c": {"claim": "yes"}})
    assert len(rows) == 2 and rows[0]["observation_numbers"] == [1, 3]


def test_atomic_checkpoint_round_trip_and_old_format(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "local_root", lambda: tmp_path)
    source = dict(id="x", text="Long passage " * 120)
    state = dict(plans={str(i): dict(evidence_segments=[source]) for i in range(10)})
    path = storage.save_checkpoint("j", "semantic-state", state)
    assert path.stat().st_size < len(json.dumps(state)) / 2
    loaded = storage.load_checkpoint("j", "semantic-state")
    assert loaded == state
    loaded["plans"]["1"]["evidence_segments"][0]["text"] = "modified"
    assert loaded["plans"]["2"]["evidence_segments"][0] == source
    path.write_text(json.dumps(state))
    assert storage.load_checkpoint("j", "semantic-state") == state


def test_changed_auxiliary_context_keeps_literal_drafts_for_fresh_review():
    from copy import deepcopy
    from backend.tests.test_resource_reading_improvements import (
        setup, attach_reviewer, _audit, finalize_origin, reading_chunks, identity_parts, reusable_drafts,
    )
    reader, _, checkpoints = setup(count=12)
    attach_reviewer(reader, _audit)
    reader.run()
    old = checkpoints["new", "semantic-state"]
    changed = deepcopy(reader.origins[0])
    changed["segments"][4]["text"] += " A new example."
    origin = finalize_origin(changed)
    chunks = reading_chunks([origin], budget=1500, count=reader.dependencies.count_tokens)
    seeded = reusable_drafts(old, identity_parts("semantic-v1", chunks, [], []), old["reading_context"],
                             [origin], chunks, [], "reviewer-sol-medium")
    assert len(seeded["plans"]) == 9
    assert not set(seeded["plans"]).intersection({"chunk-4", "chunk-5", "chunk-6"})
    assert not seeded.get("prior_audit_offers")


def test_sibling_cannot_mask_repeated_restrictions():
    for restriction in ("només durant la tardor", "durant 30 dies"):
        a, b = [f"El reactiu {name} funciona {restriction}." for name in "AB"]
        assert missing_limits(a + " " + b, [{"body_md": "El reactiu A funciona."}, {"body_md": b}])
        assert not missing_limits(a + " " + b, [{"body_md": a}, {"body_md": b}])
