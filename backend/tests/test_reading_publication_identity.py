"""Regression probes for publication identity and incremental reading."""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from backend.domains.llm_wiki.chunking import reading_chunks
from backend.domains.llm_wiki.incremental_reading import reusable_drafts
from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki.reading_identity import identity_parts
from backend.services import llm_wiki, llm_wiki_actions, llm_wiki_storage
from backend.services.reading_replacement import Replacement
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_resource_reading_improvements import _audit
from backend.tests.test_semantic_reading import setup


def test_repeated_title_preserves_distinct_claims_and_deduplicates_only_exact_duplicates():
    def reduce(reverse=False, appendix=False):
        segments = [{"text": "Keep cool. Keep dry.", "locator": {"page": 1}}]
        if appendix:
            segments.append({"text": "Appendix.", "locator": {"page": 2}})
        origin = finalize_origin(dict(kind="text", label="Book", input_order=0, segments=segments))
        segment = origin["segments"][0]
        notes = [dict(title="Safety", body_md=quote, source_segment_id=segment["id"],
                      citations=[dict(segment_id=segment["id"], quote=quote)])
                 for quote in ("Keep cool.", "Keep dry.")]
        if reverse:
            notes.reverse()
        result, warnings = llm_wiki._validate_and_reduce_plans(
            [({"segments": [segment]}, {"notes": [*notes, deepcopy(notes[0])]})], [origin], [])
        assert not warnings and len(result) == 2
        return {note["body_md"]: note["managed_key"] for note in result}

    original = reduce()
    assert len(set(original.values())) == 2
    assert reduce(True) == reduce(True, True) == original


@pytest.mark.parametrize("edit", ["body", "fields", "new"])
def test_replacement_checks_original_revisions_again_after_writing(monkeypatch, tmp_path, edit):
    path = tmp_path / "note.md"
    sidecar = tmp_path / "note.json"
    path.write_text("Old note")
    sidecar.write_text("{}")
    linked = [("old", path)]
    monkeypatch.setattr(llm_wiki_storage, "page_state_path", lambda _: sidecar)
    monkeypatch.setattr(llm_wiki_actions, "linked_brain_notes", lambda *_: linked)
    trash = Mock(return_value=["old"])
    monkeypatch.setattr(llm_wiki_actions, "trash_linked_brain_notes", trash)
    replacement = Replacement("book", "brain")
    replacement()
    linked.append(("new", path))
    if edit == "new":
        replacement.retire()
        assert {k for k, _, _ in trash.call_args.kwargs["confirmed"]} == {"old"}
        return
    (path if edit == "body" else sidecar).write_text("Edited after confirmation")
    with pytest.raises(RuntimeError, match="reading_estimate_changed"):
        replacement.retire()
    trash.assert_not_called()


def test_shifted_drafts_use_new_citations_and_require_fresh_reviews(monkeypatch):
    reader, _, checkpoints = setup(count=6)
    attach_reviewer(reader, _audit)
    reader.dependencies.batch_size = 1
    monkeypatch.setattr("backend.domains.llm_wiki.semantic_context.relevant", lambda *_a, **_kw: [])
    reader.run()
    old = checkpoints["new", "semantic-state"]
    changed = deepcopy(reader.origins[0])
    changed["segments"].insert(0, {"text": "New introduction.", "locator": {"section": "Intro"}})
    origin = finalize_origin(changed)
    chunks = reading_chunks([origin], budget=1500, count=reader.dependencies.count_tokens)
    parts = identity_parts("semantic-v1", chunks, [], [])

    def reuse():
        return reusable_drafts(old, parts, old["reading_context"], [origin], chunks, [], "reviewer-sol-medium")

    result = reuse()
    assert set(result["plans"]) == {f"chunk-{i}" for i in range(3, 8)}
    assert not result.get("prior_audit_offers")
    for chunk in chunks[2:]:
        note = result["plans"][chunk["id"]]["notes"][0]
        assert note["citations"][0]["segment_id"] == chunk["segments"][0]["id"]
    chunks[2]["visual_revision"] = "new-image"
    assert "chunk-3" not in reuse()["plans"]
