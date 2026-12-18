"""The editorial preview reads bound evidence and cannot change publication."""
from copy import deepcopy

import pytest

from backend.domains.llm_wiki.editorial_preview import editorial_preview


def fixture():
    texts = [
        {"id": "p13", "text": "El índice organiza los temas y orienta la navegación por la estructura conceptual.",
         "locator": {"page": 13, "paragraph": 2}},
        {"id": "p29", "text": "El índice facilita navegar por la estructura conceptual y localizar las fichas.",
         "locator": {"page": 29, "paragraph": 2}},
        {"id": "p44", "text": "Haz copias de seguridad.", "locator": {"page": 44, "paragraph": 7}},
    ]
    title = "El índice orienta la navegación por la estructura conceptual"
    notes = [{"managed_key": str(i), "origin_id": "doc", "source_document_key": "edition",
              "source_segment_id": s["id"], "body_md": s["text"],
              "title": title if i < 2 else "Haz copias de seguridad", "review_status": "joint_validated",
              "citations": [{"snapshot_id": "snapshot", "segment_id": s["id"], "origin_id": "doc",
                             "quote": s["text"], "locator": s["locator"]}], "dimensions": {}}
             for i, s in enumerate(texts)]
    return ({"managed_keys": ["0", "1", "2"]}, {"plan": {"notes": notes}, "origin_hashes": ["source-hash"]},
            {"pending_audits": {"audit": {"chunk_id": "last", "locator": texts[2]["locator"], "reason": "Needs review"}},
             "plans": {"last": {"coverage": [{"segment_id": "p44"}]}}},
            {"snapshot": {"content_hash": "source-hash", "segments": texts}})


def test_preview_is_read_only_and_places_doubt_outside_editorial_comparisons():
    inputs = fixture()
    before = deepcopy(inputs)
    preview = editorial_preview(*inputs)
    assert preview["published"] == 3
    assert [row["id"] for row in preview["excluded"]] == ["2"]
    assert preview["excluded"][0]["reason"] == "passage_pending"
    assert preview["pending_passages"][0]["page"] == "44"
    assert len(preview["groups"]) == 1 and preview["groups"][0]["kind"] == "compare"
    assert [{r["page"] for r in n["references"]} for n in preview["groups"][0]["notes"]] == [{"13"}, {"29"}]
    assert inputs == before


def test_unbound_notes_can_never_be_used_as_merge_candidates():
    manifest, checkpoint, state, snapshots = fixture()
    checkpoint["plan"]["notes"][0]["citations"][0]["quote"] = "Una cita inventada"
    preview = editorial_preview(manifest, checkpoint, state, snapshots)
    assert not preview["groups"]
    assert [(n["id"], n["reason"]) for n in preview["excluded"]] == [
        ("0", "evidence_unavailable"), ("2", "passage_pending")]
    assert [n["id"] for n in preview["keep"]] == ["1"]


def test_preview_fails_closed_when_publication_or_pending_source_does_not_match():
    manifest, checkpoint, state, snapshots = fixture()
    manifest["managed_keys"][0] = "changed"
    with pytest.raises(ValueError, match="does not match"):
        editorial_preview(manifest, checkpoint, state, snapshots)
    manifest["managed_keys"][0] = "0"
    state["pending_audits"]["audit"]["locator"] = {"page": 43, "paragraph": 7}
    with pytest.raises(ValueError, match="cannot be bound"):
        editorial_preview(manifest, checkpoint, state, snapshots)
