"""Offline mixed publication does not turn unfinished review into validation."""
from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from backend.domains.llm_wiki.offline_review import keep_bound_pending_notes
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.domains.llm_wiki.semantic_review import review_plans
from backend.domains.llm_wiki.writing import _pending_review_notice
from backend.domains.vault.knowledge.jobs_routes import LlmWikiPublishSavedRequest
from backend.services import llm_wiki_extractors, reading_estimate
from backend.tests.test_semantic_reading import response
from backend.tests.test_semantic_review_parallel import prepared


@pytest.mark.parametrize("invalid", [{}, {"review_drafts": {"c": {}}}, {"extraction_requests": {"c": {}}},
                                    {"pending_review_groups": {}}, {"plans": {}}, {"notes_map": ""}])
def test_estimate_eligibility_requires_pending_review_and_compatible_complete_extraction(invalid):
    state = {"plans": {"c": {"notes": [{"title": "Evidence"}]}}, "global_map": "Source", "notes_map": "Drafts",
             "pending_review_groups": {"g": {"reason": "Incomplete review"}}}
    assert reading_estimate._can_publish_with_warnings(True, [], {**state, **invalid}) is (not invalid)
    assert not reading_estimate._can_publish_with_warnings(False, [], state)
    assert not reading_estimate._can_publish_with_warnings(True, [{"id": "missing"}], state)


def test_api_requires_boolean_explicit_opt_in():
    assert not LlmWikiPublishSavedRequest().allow_unverified
    assert LlmWikiPublishSavedRequest(allow_unverified=True).allow_unverified
    with pytest.raises(ValidationError):
        LlmWikiPublishSavedRequest.model_validate({"allow_unverified": "true"})


def test_offline_review_retains_saved_changes_and_labels_only_pending_groups():
    def unresolved(request):
        result = response(request)
        if request["phase"] == "verify":
            first = request["notes"][0]
            if str(first["primary"]["text"]).startswith("Argument 0:"):
                result["unresolved_issues"] = ["Independent review found an unresolved source interpretation."]
            elif str(first["primary"]["text"]).startswith("Argument 2:"):
                result["changes"] = [{"note": 1, "replacement": {**first["note"], "title": "Verified saved replacement"}}]
        return result

    engine, overview, notes_map, calls, _ = prepared(unresolved, count=6, size=2)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)
    engine.reader.dependencies.citation_issues = lambda notes, _origins: [[] for _ in notes]
    number_of_calls = len(calls)
    with pytest.raises(ReadingCheckpointUnavailable):
        review_plans(engine, overview, notes_map, checkpoints_only=True)
    mixed = review_plans(engine, overview, notes_map, checkpoints_only=True, allow_unverified=True)
    notes = [note for _, plan in mixed for note in plan["notes"]]
    assert len(calls) == number_of_calls
    assert len(notes) == 6 and sum(n.get("review_status") == "pending" for n in notes) == 2
    assert next(n for n in notes if n["title"] == "Verified saved replacement").get("review_status") is None


def test_pending_notes_keep_valid_locators_and_skip_unverifiable_primary_sources():
    segment = {"id": "primary", "text": "The original report survives.", "locator": {"page": 6}}
    secondary = {"id": "support", "text": "The rest is a loose draft.", "locator": {"page": 7}}
    primary = {"segment_id": "primary", "quote": segment["text"], "source_locator": segment["locator"]}
    unreadable = {"segment_id": "support", "quote": secondary["text"]}
    forged = {"segment_id": "primary", "quote": "A made-up sentence.", "source_locator": {"page": 1}}
    pending = {"title": "Grounded draft", "body_md": "A provisional claim.", "source_segment_id": "primary",
               "review_status": "pending", "citations": [primary, unreadable]}
    invalid = {**pending, "title": "Not grounded", "citations": [forged, unreadable]}
    validated = {**pending, "title": "Verified earlier", "review_status": "validated", "citations": [primary]}
    plan = {"evidence_segments": [segment, secondary], "coverage": [{"segment_id": "primary", "reason": "Read"}],
            "warnings": [], "notes": [pending, invalid, validated]}
    reader = SimpleNamespace(origins=[], dimensions=[], language="ca", dependencies=SimpleNamespace(
        citation_issues=lambda notes, origins: [["Unlocatable"] if n["citations"][0] == unreadable else []
                                                for n in notes]))
    keep_bound_pending_notes([({"segments": [segment]}, plan)], reader)
    assert plan["offline_omitted_notes"] == 1
    filtered, unchanged = plan["notes"]
    assert filtered["citations"] == [primary] and filtered["review_citations_removed"] == 1
    assert unchanged == validated
    notice = _pending_review_notice({**filtered, "review_language": "ca", "review_reason": "Unstable [source](https://example.net)."})
    assert "Pendent de revisió" in notice and "S’han retirat les cites" in notice
    assert r"\[source\]" in notice
    assert not _pending_review_notice(deepcopy(validated))


def test_offline_transcription_is_blocked_before_models_or_media_extraction(monkeypatch, tmp_path):
    transcribe = Mock(side_effect=AssertionError("Must not call a model"))
    video = Mock(side_effect=AssertionError("Must not start video extraction"))
    monkeypatch.setattr(llm_wiki_extractors.document_domain, "extract_audio", transcribe)
    monkeypatch.setattr(llm_wiki_extractors.document_domain, "extract_video", video)
    with llm_wiki_extractors.without_transcription():
        with pytest.raises(llm_wiki_extractors.OfflineTranscriptionRequired):
            llm_wiki_extractors._extract_audio(tmp_path / "piece.wav")
        with pytest.raises(llm_wiki_extractors.OfflineTranscriptionRequired):
            llm_wiki_extractors._extract_video(tmp_path / "piece.mp4")
    transcribe.assert_not_called()
    video.assert_not_called()


def test_warning_publish_rejects_stale_confirmation_and_keeps_legacy_resume_lineage(monkeypatch, tmp_path):
    from backend.api import vault_routes
    from backend.services import agent_execution, llm_wiki_config, llm_wiki_publish_saved, llm_wiki_storage
    from backend.services.llm_wiki_actions import LlmWikiActionError
    import backend.services.llm_wiki_actions as actions

    source = tmp_path / "source.md"
    source.write_text("Body.", encoding="utf-8")
    config = {"attachment_property_ids": []}
    monkeypatch.setattr(vault_routes, "_load_plugins_state", lambda: {})
    monkeypatch.setattr(vault_routes, "_llm_wiki_enabled", lambda _state: True)
    monkeypatch.setattr(vault_routes, "_table_by_id", lambda identifier: {"id": identifier})
    monkeypatch.setattr(vault_routes, "parse_frontmatter", lambda _text, _path: ({"table_id": "sources"}, "Body."))
    monkeypatch.setattr(vault_routes, "_llm_wiki_source_title", lambda *_args: "Source")
    monkeypatch.setattr(vault_routes, "get_p", lambda _kind: tmp_path)
    monkeypatch.setattr(llm_wiki_config, "load_config", lambda: {"brain_table_id": "brain"})
    monkeypatch.setattr(llm_wiki_config, "get_source_config", lambda _identifier: config)
    monkeypatch.setattr(actions, "_source_page_path", lambda *_args: source)
    monkeypatch.setattr(agent_execution, "prepare_snapshot", lambda _skill: SimpleNamespace(
        scope=SimpleNamespace(vault_path=str(tmp_path)), behavior_resources=[]))
    monkeypatch.setattr(agent_execution, "create_job_run", Mock())
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    monkeypatch.setattr(llm_wiki_storage, "_RUNNING_BY_RESOURCE", {})
    local = tmp_path / "local"
    local.mkdir()
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: local)
    worker = Mock()
    monkeypatch.setattr(llm_wiki_publish_saved, "threading", SimpleNamespace(Thread=worker))
    old = llm_wiki_storage.create_job("sources", "resource")
    job_id = old["job_id"]
    llm_wiki_storage.finish_job(job_id, phase="partial")
    assert llm_wiki_storage.get_job_status(job_id).get("resume_lineage") is None
    with pytest.raises(LlmWikiActionError) as refused:
        llm_wiki_publish_saved.start_publish_saved_review(
            "resource", source_table_id="sources", allow_unverified=True, review_checkpoint_job_id="stale")
    assert refused.value.status_code == 409
    worker.assert_not_called()
    accepted = llm_wiki_publish_saved.start_publish_saved_review(
        "resource", source_table_id="sources", allow_unverified=True, review_checkpoint_job_id=job_id)
    worker.return_value.start.assert_called_once()
    assert job_id in llm_wiki_storage.resume_checkpoint_jobs(accepted["job_id"])
    with pytest.raises(LlmWikiActionError):
        llm_wiki_publish_saved.start_publish_saved_review(
            "resource", source_table_id="sources", allow_unverified=True, review_checkpoint_job_id=job_id)
    worker.return_value.start.assert_called_once()


def test_grounded_processing_caveat_is_kept_and_invalid_markdown_gets_a_citation_only_placeholder():
    segment = {"id": "p", "text": "The original report survives.", "locator": {"page": 6}}
    note = {"title": "Grounded draft", "body_md": "The source passage is incomplete.", "source_segment_id": "p",
            "review_status": "pending", "citations": [{"segment_id": "p", "quote": segment["text"]}]}
    broken = {**note, "title": "Broken markup", "body_md": "Claim with an undefined footnote[^invalid]."}
    plan = {"evidence_segments": [segment], "coverage": [{"segment_id": "p", "reason": "Read"}],
            "warnings": [], "notes": [note, broken]}
    reader = SimpleNamespace(origins=[], dimensions=[], language="en",
                             dependencies=SimpleNamespace(citation_issues=lambda notes, origins: [[] for _ in notes]))
    keep_bound_pending_notes([({"segments": [segment]}, plan)], reader)
    retained, placeholder = plan["notes"]
    assert retained == note
    assert placeholder["review_placeholder"] is True and placeholder["review_status"] == "pending"
    assert placeholder["citations"] == note["citations"]
    assert "undefined footnote" not in placeholder["body_md"]
    assert "offline_omitted_notes" not in plan
