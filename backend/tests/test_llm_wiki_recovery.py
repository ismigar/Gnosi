"""Rate-limit recovery and durable fragment reuse without live provider calls."""

from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from openai import APIConnectionError, APIStatusError, APITimeoutError, RateLimitError

from backend.domains.llm_wiki import recovery
from backend.services import llm_wiki, llm_wiki_storage


@dataclass
class Clock:
    now: float = 0
    waits: list[float] = field(default_factory=list)

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    # Keep unrelated workers and libraries on the real clock and random module.
    monkeypatch.setattr(
        recovery, "time", SimpleNamespace(monotonic=lambda: clock.now, sleep=clock.sleep),
    )
    monkeypatch.setattr(recovery, "random", SimpleNamespace(uniform=lambda *_args: 0))
    return clock


def test_clock_fixture_does_not_patch_shared_standard_library_modules(clock: Clock) -> None:
    assert recovery.time is not time
    assert recovery.random is not random
    time.sleep(0.001)
    assert clock.now == 0
    assert clock.waits == []
    recovery.time.sleep(5)
    assert clock.now == 5
    assert clock.waits == [5]


def provider_error(
    status: int = 429, *, headers: dict[str, str] | None = None, code: str = "1300",
) -> APIStatusError:
    body = {"object": "error", "message": "Rate limit exceeded", "type": "rate_limited", "code": code}
    response = httpx.Response(
        status, headers=headers, request=httpx.Request("POST", "https://provider.invalid/chat"),
    )
    error_type = RateLimitError if status == 429 else APIStatusError
    return error_type("Rate limit exceeded", response=response, body=body)


def test_mistral_1300_retries_the_same_call_and_reports_waiting(clock: Clock) -> None:
    call = Mock(side_effect=[provider_error(), ("answer", "devstral-latest")])
    waiting, attempting = Mock(), Mock()
    assert recovery.call_with_retry(call, on_wait=waiting, on_attempt=attempting) == (
        "answer", "devstral-latest",
    )
    assert clock.waits == [5]
    assert call.call_count == 2
    assert attempting.call_count == 2
    waiting.assert_called_once_with()


@pytest.mark.parametrize("headers, expected", [
    ({"Retry-After": "45"}, 45),
    ({"Retry-After-Ms": "55000"}, 55),
    ({"Retry-After": "invalid"}, 5),
    ({"Retry-After": "0"}, 5),
])
def test_provider_cooldown_is_a_minimum(
    clock: Clock, headers: dict[str, str], expected: float,
) -> None:
    call = Mock(side_effect=[provider_error(headers=headers), "ok"])
    assert recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock()) == "ok"
    assert clock.waits == [expected]


def test_retry_after_http_date(clock: Clock) -> None:
    date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=40), usegmt=True)
    call = Mock(side_effect=[provider_error(headers={"retry-after": date}), "ok"])
    recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    assert 38 <= clock.waits[0] <= 40


def test_persistent_rate_limit_exhausts_four_retries(clock: Clock) -> None:
    error = provider_error()
    call = Mock(side_effect=error)
    with pytest.raises(RateLimitError) as raised:
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    assert raised.value is error
    assert call.call_count == 5
    assert clock.waits == [5, 10, 20, 40]


def test_zero_request_limit_stops_without_futile_retries(clock: Clock) -> None:
    error = provider_error(headers={"x-ratelimit-limit-req-minute": "0"})
    call, waiting = Mock(side_effect=error), Mock()
    with pytest.raises(RateLimitError):
        recovery.call_with_retry(call, on_wait=waiting, on_attempt=Mock())
    call.assert_called_once()
    waiting.assert_not_called()
    assert clock.waits == []


def test_zero_remaining_requests_still_retries(clock: Clock) -> None:
    error = provider_error(headers={
        "x-ratelimit-limit-req-minute": "1", "x-ratelimit-remaining-req-minute": "0",
    })
    call = Mock(side_effect=[error, "ok"])
    assert recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock()) == "ok"
    assert clock.waits == [5]


@pytest.mark.parametrize("cooldown", ["121", "3600", "inf", "nan"])
def test_long_cooldown_stops_without_retrying_early(clock: Clock, cooldown: str) -> None:
    call = Mock(side_effect=provider_error(headers={"Retry-After": cooldown}))
    with pytest.raises(RateLimitError):
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    call.assert_called_once()
    assert clock.waits == []


def test_cumulative_wait_budget_is_bounded(clock: Clock) -> None:
    call = Mock(side_effect=provider_error(headers={"Retry-After": "60"}))
    with pytest.raises(RateLimitError):
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    assert clock.waits == [60, 60]
    assert call.call_count == 3


def test_slow_calls_share_an_overall_deadline(clock: Clock) -> None:
    timeouts: list[int] = []

    def call(timeout: int) -> str:
        timeouts.append(timeout)
        clock.now += timeout
        raise provider_error()

    with pytest.raises(RateLimitError):
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    assert timeouts == [240, 115]
    assert clock.now == 360


@pytest.mark.parametrize("sizes", [{"input_bytes": 356_022}, {"input_bytes": 2_000, "source_bytes": 356_022}])
def test_long_source_can_complete_after_the_short_request_timeout(clock: Clock, sizes: dict[str, int]) -> None:
    def call(timeout: int) -> str:
        assert timeout == recovery.LONG_REQUEST_TIMEOUT_SECONDS
        clock.now += 300
        return "complete source processed"

    assert recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock(), **sizes) == "complete source processed"


@pytest.mark.parametrize("sizes", [{"input_bytes": 356_022}, {"input_bytes": 2_000, "source_bytes": 356_022}])
def test_long_source_retry_budget_is_finite_and_allows_two_full_attempts(clock: Clock, sizes: dict[str, int]) -> None:
    timeouts = []
    def call(timeout: int) -> str:
        timeouts.append(timeout)
        clock.now += timeout
        raise TimeoutError()

    with pytest.raises(TimeoutError):
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock(), **sizes)
    assert timeouts[:2] == [900, 900]
    assert clock.now == 2 * recovery.LONG_REQUEST_TIMEOUT_SECONDS + recovery.MAX_WAIT_SECONDS


def test_long_source_retry_returns_without_repeating_successful_work(clock: Clock) -> None:
    call = Mock(side_effect=[httpx.ReadTimeout(""), "recovered"])
    assert recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock(), input_bytes=356_022) == "recovered"
    assert call.call_args_list[0].args == call.call_args_list[1].args == (900,)
    assert clock.waits == [5]


@pytest.mark.parametrize("error", [
    provider_error(401), provider_error(403), provider_error(400),
    provider_error(code="insufficient_quota"),
    provider_error(code="billing_hard_limit_reached"),
    ValueError("invalid plan"),
])
def test_permanent_errors_are_not_retried(clock: Clock, error: Exception) -> None:
    call = Mock(side_effect=error)
    with pytest.raises(type(error)):
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    call.assert_called_once()
    assert clock.waits == []


@pytest.mark.parametrize("error", [
    provider_error(503), httpx.ReadTimeout("temporary timeout"),
    httpx.ConnectError("temporary connection failure"),
])
def test_other_transient_provider_errors_recover(clock: Clock, error: Exception) -> None:
    call = Mock(side_effect=[error, "ok"])
    assert recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock()) == "ok"
    assert clock.waits == [5]


def sdk_connection_error() -> APIConnectionError:
    """Reproduce the installed SDK/LangChain chain, including its httpx2 transport."""
    import httpx2
    from langchain_openai.chat_models.base import OpenAIConnectionError

    request = httpx2.Request("POST", "https://provider.invalid/chat")
    transport = httpx2.ReadError("", request=request)
    sdk = APIConnectionError(request=request)
    sdk.__cause__ = transport
    error = OpenAIConnectionError(request=request)
    error.__cause__ = sdk
    return error


@pytest.mark.parametrize("wrapped", [False, True])
def test_sdk_connection_failure_retries_same_phase(clock: Clock, wrapped: bool) -> None:
    error = sdk_connection_error()
    call = Mock(side_effect=[error if wrapped else error.__cause__, "saved result"])
    waiting, attempting = Mock(), Mock()
    assert recovery.call_with_retry(call, on_wait=waiting, on_attempt=attempting) == "saved result"
    assert clock.waits == [5]
    assert call.call_args_list[0].args == call.call_args_list[1].args == (240,)
    waiting.assert_called_once_with()
    assert attempting.call_count == 2


def test_persistent_sdk_connection_failure_stops_at_retry_limit(clock: Clock) -> None:
    error = sdk_connection_error()
    call = Mock(side_effect=error)
    with pytest.raises(APIConnectionError) as raised:
        recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock())
    assert raised.value is error
    assert call.call_count == 5
    assert clock.waits == [5, 10, 20, 40]


@pytest.mark.parametrize("wrapped", [False, True])
def test_sdk_timeout_recovers_and_has_a_readable_message(clock: Clock, wrapped: bool) -> None:
    import httpx2
    from langchain_openai.chat_models.base import OpenAITimeoutError

    request = httpx2.Request("POST", "https://provider.invalid/chat")
    error = OpenAITimeoutError(request) if wrapped else APITimeoutError(request)
    call = Mock(side_effect=[error, "saved result"])
    assert recovery.processing_error_message(error) == recovery.PROVIDER_TIMEOUT_MESSAGE
    assert recovery.call_with_retry(call, on_wait=Mock(), on_attempt=Mock()) == "saved result"
    assert clock.waits == [5]


@pytest.fixture
def ingest(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Exercise the real ingestion and job storage using two small source chunks."""
    monkeypatch.setattr("backend.services.llm_wiki_generation.default_plugin_agent_id", lambda: "principal")
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: tmp_path)
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    monkeypatch.setattr(llm_wiki_storage, "_RUNNING_BY_RESOURCE", {})
    chunks = [{"id": key, "origin_id": "source", "origin_label": "Book", "kind": "text",
               "segments": [{"id": key, "text": f"Evidence {key}", "locator": {}}]}
              for key in ("one", "two")]
    origins = [{"origin_id": "source", "content_hash": "source-v1",
                "segments": [chunk["segments"][0] for chunk in chunks]}]
    monkeypatch.setattr("backend.domains.llm_wiki.chunking.reading_chunks", lambda *_args, **_kwargs: chunks)
    def generate_phase(prompt, **kwargs):
        from backend.services.llm_wiki_generation import configured_agent_id, generate_text
        request = json.loads(prompt)
        if request["phase"] in {"overview", "synthesis"}:
            return json.dumps({"summary": "Global map"}), "test-model"
        if request["phase"] == "extract":
            raw, model = generate_text(prompt, agent_id=configured_agent_id(), **kwargs)
            result = json.loads(raw)
            segment = request["primary_segments"][0]
            for note in result["notes"]:
                note.update(title="Note", body_md="Evidence", source_segment_id=segment["id"],
                            citations=[{"segment_id": segment["id"], "quote": segment["text"]}])
        else:
            result, model = {"notes": request["proposed_notes"], "summary": "Reviewed"}, "test-model"
        result["coverage"] = [{"segment_id": seg["id"], "reason": "extracted"}
                              for seg in request["primary_segments"]]
        return json.dumps(result), model
    monkeypatch.setattr("backend.services.llm_wiki_reading_runtime.prepare_reading_runtime",
                        lambda *_: SimpleNamespace(generate=generate_phase, identity="skill-v2",
                                                   metadata={}, input_budget=24000))
    monkeypatch.setattr(llm_wiki.llm_wiki_config, "load_config", lambda: {})
    monkeypatch.setattr(
        llm_wiki.llm_wiki_extractors, "extract_resource_sources", lambda *_args: (origins, []),
    )
    monkeypatch.setattr(llm_wiki_storage, "save_snapshot", lambda *_args: {"snapshot_id": "v1"})
    monkeypatch.setattr(llm_wiki.llm_wiki_extractors, "chunk_origins", lambda _origins: chunks)
    monkeypatch.setattr(llm_wiki, "_load_brain_index", lambda *_args: [])
    monkeypatch.setattr(llm_wiki, "_dimension_context", lambda *_args: ({}, []))
    monkeypatch.setattr(
        llm_wiki, "_build_chunk_prompt",
        lambda chunk, title, _index, language, _dimensions: f"{chunk['id']}:{title}:{language}",
    )
    monkeypatch.setattr(llm_wiki, "_parse_plan", json.loads)
    monkeypatch.setattr(
        llm_wiki, "_validate_and_reduce_plans",
        lambda plans, *_args: ([note for _, plan in plans for note in plan["notes"]], []),
    )
    apply = Mock(return_value={"created": ["Note one", "Note two"], "updated": []})
    monkeypatch.setattr(llm_wiki, "_apply_plan", apply)
    monkeypatch.setattr(
        llm_wiki.llm_wiki_pdf_annotations, "sync_generated_pdf_annotations", lambda *_args: {},
    )
    monkeypatch.setattr(llm_wiki_storage, "load_manifest", lambda *_args: {})
    monkeypatch.setattr(llm_wiki_storage, "save_manifest", lambda *_args: None)
    monkeypatch.setattr("backend.services.llm_wiki_index_jobs.index_publication", lambda *_args: {})
    monkeypatch.setattr(llm_wiki, "_on_ingest_success", lambda *_args: None)

    def run(*, job_id: str, resume_job_id: str = "", language: str = "English"):
        return llm_wiki.process_resource(
            "resource", "Book", {}, "", "brain", tmp_path,
            source_table_id="sources", source_table={"id": "sources"},
            source_config={"table_id": "sources"}, job_id=job_id,
            resume_job_id=resume_job_id, language=language,
        )

    return run, apply, chunks


def answer(key: str) -> tuple[str, str]:
    return json.dumps({"summary": key, "notes": [{"managed_key": key}]}), "test-model"


@pytest.mark.parametrize(("agent_id", "expected"), [
    ("llm-wiki", "principal"), ("principal", "principal"),
    ("custom-researcher", "principal"), ("", "principal"),
])
def test_ingestion_uses_principal_despite_legacy_selection(ingest, monkeypatch: pytest.MonkeyPatch, agent_id: str, expected: str) -> None:
    from backend.services import llm_wiki_generation

    monkeypatch.setattr(llm_wiki_generation, "default_plugin_agent_id", lambda: "principal")
    config = {**llm_wiki.llm_wiki_config.load_config(), "agent_id": agent_id}
    monkeypatch.setattr(llm_wiki.llm_wiki_config, "load_config", lambda: config)
    generate = Mock(side_effect=[answer("one"), answer("two")])
    monkeypatch.setattr(llm_wiki_generation, "generate_text", generate)
    run, _apply, _chunks = ingest
    job_id = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    run(job_id=job_id)
    assert generate.call_count == 2
    assert all(call.kwargs["agent_id"] == expected for call in generate.call_args_list)


@pytest.mark.parametrize("source_table_id", ["", "sources"])
@pytest.mark.parametrize("phase", ["reading", "error", "done"])
def test_job_id_polling_recovers_persisted_status_after_restart(
    ingest, monkeypatch: pytest.MonkeyPatch, source_table_id: str, phase: str,
) -> None:
    job_id = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    llm_wiki_storage.update_job(job_id, chunks_total=85, chunks_done=2, progress=12)
    if phase != "reading":
        llm_wiki_storage.finish_job(job_id, phase=phase, error="429" if phase == "error" else None)
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    monkeypatch.setattr(llm_wiki_storage, "_RUNNING_BY_RESOURCE", {})

    status = llm_wiki_storage.get_job_status(job_id, source_table_id)

    assert status["job_id"] == job_id
    assert status["resource_id"] == "resource"
    assert status["phase"] == ("partial" if phase == "reading" else phase)
    assert status["running"] is False
    assert status["chunks_done"] == 2
    assert status["chunks_total"] == 85
    if phase == "error":
        assert status["error"] == "429"


def test_persisted_job_lookup_requires_exact_id_and_source_table(
    ingest, monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    for identifier, table in [(job_id, "other"), (f"../{job_id}", "sources")]:
        assert llm_wiki_storage.get_job_status(identifier, table)["phase"] == "idle"


def test_chunk_retry_preserves_progress_and_writes_once(monkeypatch, clock, ingest) -> None:
    run, apply, _chunks = ingest
    observed = []
    job_id = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])

    def sleep(seconds: float) -> None:
        observed.append(llm_wiki_storage.get_job_status(job_id))
        clock.sleep(seconds)

    monkeypatch.setattr(recovery.time, "sleep", sleep)
    generate = Mock(side_effect=[answer("one"), provider_error(), answer("two")])
    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)
    run(job_id=job_id)
    assert len(observed) == 1
    assert clock.waits == [5]
    assert observed[0]["phase"] == "retrying"
    assert observed[0]["running"] is True
    assert observed[0]["chunks_done"] == 1
    assert observed[0]["progress"] == 37
    assert generate.call_args_list[1] == generate.call_args_list[2]
    assert llm_wiki_storage.get_job_status(job_id)["chunks_done"] == 2
    apply.assert_called_once()


@pytest.mark.parametrize("changed", ["none", "source", "language"])
def test_resume_only_reuses_matching_completed_fragments(monkeypatch, clock, ingest, changed) -> None:
    run, apply, chunks = ingest
    first = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    generate = Mock(side_effect=[answer("one"), *[provider_error() for _ in range(5)]])
    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)
    with pytest.raises(RateLimitError):
        run(job_id=first)
    apply.assert_not_called()
    llm_wiki_storage.finish_job(first, phase="partial")
    second = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    if changed == "source":
        chunks[0]["id"] = "changed"
    generate = Mock(side_effect=[answer("one"), answer("two")])
    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)
    run(job_id=second, resume_job_id=first, language="French" if changed == "language" else "English")
    assert generate.call_count == (1 if changed == "none" else 2)
    assert llm_wiki_storage.load_checkpoint(second, "extract-0-0")
    assert llm_wiki_storage.load_checkpoint(second, "extract-1-0")
    assert llm_wiki_storage.get_job_status(second)["chunks_done"] == 2
    apply.assert_called_once()


def test_failed_resume_carries_reused_fragments_into_the_next_job(monkeypatch, clock, ingest) -> None:
    run, apply, _chunks = ingest
    previous = ""
    for attempt in range(3):
        current = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
        responses = ([answer("one")] if attempt == 0 else []) + [provider_error() for _ in range(5)]
        generate = Mock(side_effect=responses)
        monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)
        with pytest.raises(RateLimitError):
            run(job_id=current, resume_job_id=previous)
        assert generate.call_count == (6 if attempt == 0 else 5)
        assert llm_wiki_storage.load_checkpoint(current, "extract-0-0")
        llm_wiki_storage.finish_job(current, phase="partial")
        previous = current
    apply.assert_not_called()


@pytest.fixture
def inline_worker(monkeypatch, tmp_path):
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    from backend.services import agent_execution, agent_execution_store
    from backend.services.agent_execution_models import AgentExecutionSnapshot, ExecutionScope
    snapshot = AgentExecutionSnapshot(scope=ExecutionScope(user_id="test", workspace_id="test", vault_path=str(tmp_path), role="owner"), agent_id="principal", profile={"id":"principal"}, skill_ids=["plugin.llm-wiki.process-source"], instructions=[], catalog_revision="test", revision="test")
    monkeypatch.setattr(agent_execution, "prepare_snapshot", lambda *_args, **_kwargs: snapshot)
    monkeypatch.setattr(agent_execution_store, "resolve_data_dir", lambda **_kwargs: tmp_path)

    class InlineThread:
        def __init__(self, *, target, **_kwargs):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(llm_wiki, "threading", SimpleNamespace(Thread=InlineThread))
    assert threading.Thread is not InlineThread
    monkeypatch.setattr("backend.services.context_vars.get_active_vault_path", lambda: None)


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("pending_quality", [False, True])
@pytest.mark.parametrize("failure,expected_error", [
    (provider_error(), "Rate limit"),
    (TimeoutError(), recovery.PROVIDER_TIMEOUT_MESSAGE),
])
def test_worker_resumes_a_failed_job_unless_forced(inline_worker, monkeypatch, clock, ingest, tmp_path, force, pending_quality, failure, expected_error) -> None:
    _run, _apply, _chunks = ingest
    generate = Mock(side_effect=[answer("one"), *[failure for _ in range(5)]])
    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)
    kwargs = dict(
        source_table_id="sources", source_table={"id": "sources"},
        source_config={"table_id": "sources"}, max_cost_usd=1.0,
    )
    first = llm_wiki.start_ingest("resource", "Book", {}, "", "brain", tmp_path, **kwargs)
    status = llm_wiki_storage.get_job_status(str(first["job_id"]))
    assert status["phase"] == "partial"
    assert status["running"] is False
    assert status["progress"] == 37
    assert expected_error in status["error"]
    if pending_quality:
        llm_wiki_storage.finish_job(str(first['job_id']), phase='done', quality_status='needs_review')
        assert llm_wiki_storage.get_job_status(str(first['job_id']))['phase'] == 'partial'
    generate = Mock(side_effect=[answer("one"), answer("two")])
    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)
    second = llm_wiki.start_ingest("resource", "Book", {}, "", "brain", tmp_path, force=force, **kwargs)
    assert generate.call_count == (2 if force else 1)
    second_status = llm_wiki_storage.get_job_status(str(second["job_id"]))
    assert second_status["phase"] == "done"
    assert (second_status['budget_id'] == status['budget_id']) is not force


@pytest.mark.parametrize("phase,expected", [("done", "done"), ("partial", "partial")])
def test_saved_publication_status_after_restart(ingest, monkeypatch, phase, expected):
    job = llm_wiki_storage.create_job("sources", "resource")
    identifier = str(job["job_id"])
    llm_wiki_storage.save_checkpoint(identifier, "reduced-plan", {
        "plan": {"operator_published": True, "reviewed": False},
    })
    llm_wiki_storage.finish_job(identifier, phase=phase, quality_status="needs_review",
                               pages_touched=192, reviewed=False, published_with_warnings=False)
    raw = llm_wiki_storage._job_path(identifier).read_bytes()
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    for lookup, table in [(identifier, ""), ("resource", "sources")]:
        status = llm_wiki_storage.get_job_status(lookup, table)
        assert status["phase"] == expected
        assert status["published_with_warnings"] is (phase == "done")
        assert status["reviewed"] is False and status["pages_touched"] == 192
    assert llm_wiki_storage._job_path(identifier).read_bytes() == raw


def test_quality_pending_status_remains_resumable_after_restart_without_rewriting_audit(ingest, monkeypatch):
    job = llm_wiki_storage.create_job('sources', 'resource')
    identifier = str(job['job_id'])
    llm_wiki_storage.finish_job(identifier, phase='done', quality_status='needs_review',
                               budget_id='original-budget', warnings=['Unresolved citation'], chunks_done=191)
    raw = llm_wiki_storage._job_path(identifier).read_bytes()
    monkeypatch.setattr(llm_wiki_storage, '_JOBS', {})
    for lookup, table in [(identifier, ''), ('resource', 'sources')]:
        status = llm_wiki_storage.get_job_status(lookup, table)
        assert status['phase'] == 'partial' and not status['running']
        assert status['budget_id'] == 'original-budget' and status['chunks_done'] == 191
        assert status['warnings'] == ['Unresolved citation']
    assert llm_wiki_storage._job_path(identifier).read_bytes() == raw


@pytest.mark.parametrize('version', [None, -1, 'current'])
def test_completed_semantic_acceptance_is_versioned_without_forcing_a_new_budget(ingest, version):
    from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
    job = llm_wiki_storage.create_job('sources', 'resource')
    identifier = str(job['job_id'])
    current = version == 'current'
    llm_wiki_storage.finish_job(identifier, phase='done', reading_engine='semantic',
        quality_status='validated', reviewed=True, budget_id='original',
        quality_review_version=REVIEW_QUALITY_VERSION if current else version)
    status = llm_wiki_storage.get_job_status(identifier)
    assert status['phase'] == ('done' if current else 'partial')
    assert status['reviewed'] is current
    assert status['quality_status'] == ('validated' if current else 'needs_review')
    assert status['budget_id'] == 'original'


@pytest.mark.parametrize("error,expected", [
    (TimeoutError(), recovery.PROVIDER_TIMEOUT_MESSAGE),
    (httpx.ReadTimeout(""), recovery.PROVIDER_TIMEOUT_MESSAGE),
    (RuntimeError(), "RuntimeError"),
    (ValueError("No readable source"), "No readable source"),
])
def test_processing_errors_always_explain_the_failure(error, expected):
    assert recovery.processing_error_message(error) == expected


def test_resume_candidates_respect_resource_and_forced_restart_lineage(ingest):
    old = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    llm_wiki_storage.update_job(old, running=False, phase="partial")
    recent = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    llm_wiki_storage.update_job(recent, running=False, phase="error")
    assert set(llm_wiki_storage.resume_checkpoint_jobs(recent)) == {old, recent}
    fresh = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    llm_wiki_storage.update_job(fresh, running=False, phase="partial", resume_lineage=fresh)
    assert llm_wiki_storage.resume_checkpoint_jobs(fresh) == [fresh]


def test_forecast_pause_preserves_work_until_authorized(inline_worker, monkeypatch, clock, ingest, tmp_path):
    from decimal import Decimal
    from backend.services import ai_usage_ledger, reading_budget, reading_budget_grant, reading_progress

    calls = []

    def generate(*args, **kwargs):
        key = ("one", "two")[len(calls)]
        reading_budget.reserve(key, "text", {"max_tokens": 10}, {"cost_in": 1, "cost_out": 1}, "openrouter")
        calls.append(key)
        with ai_usage_ledger.connect() as db:
            reading_budget.settle(db, key, .5)
        return answer(key)

    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text", generate)

    def start(limit, quote, spent):
        return llm_wiki.start_ingest(
            "resource", "Book", {}, "", "brain", tmp_path, source_table_id="sources",
            source_table={"id": "sources"}, source_config={"table_id": "sources"},
            max_cost_usd=limit, reading_plan=reading_progress.baseline(
                {"cost_usd": quote, "budget": {"spent_usd": spent}}))

    first = start(1, .9, 0)
    status = llm_wiki_storage.get_job_status(first["job_id"])
    assert calls == ["one"]
    assert status["phase"] == "partial" and status["error"] == "reading_budget_forecast_exceeded"
    assert status["paused_forecast_usd"] > 1
    assert status["budget"]["spent_usd"] == .5 and status["budget"]["reserved_usd"] == 0
    with pytest.raises(reading_budget.ReadingBudgetError, match="forecast_exceeded"):
        start(2, .5, .5)
    reading_budget_grant.extend(reading_budget.book_account(tmp_path, "sources", "resource"),
                                status["budget_id"], additional_usd=Decimal("1"), operation_id="approval")
    second = start(2, .5, .5)
    assert llm_wiki_storage.get_job_status(second["job_id"])["phase"] == "done"
    assert calls == ["one", "two"]


@pytest.mark.parametrize("phase", ["partial", "error"])
def test_failed_synthesis_preserves_publication_and_blocks_republication(ingest, monkeypatch, phase):
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_publish_saved import _confirmed_review_checkpoint

    job = llm_wiki_storage.create_job("sources", "resource")
    identifier = str(job["job_id"])
    llm_wiki_storage.finish_job(identifier, phase=phase, error="provider refused synthesis",
                                reading_plan={"synthesis_only": True})
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    status = llm_wiki_storage.get_job_status("resource", "sources")
    assert status["published_with_warnings"] and status["phase"] == phase
    assert status["error"] == "provider refused synthesis"
    with pytest.raises(LlmWikiActionError):
        _confirmed_review_checkpoint(status, None, False)


@pytest.mark.parametrize("changed", [False, True])
def test_replace_notes_only_after_validated_reading(inline_worker, ingest, monkeypatch, tmp_path, changed):
    from backend.domains.llm_wiki.contextual_reading import fingerprint

    _, apply, chunks = ingest
    index = [{"id": "linked", "same_source": True}]
    expected = fingerprint(["skill-v2", chunks, [], index])
    monkeypatch.setattr(llm_wiki, "_load_brain_index", lambda *_: list(index))
    monkeypatch.setattr("backend.services.llm_wiki_generation.generate_text",
                        Mock(side_effect=[answer("one"), answer("two")]))
    if changed:
        index.append({"id": "other", "same_source": False})

    def replace_notes():
        apply.assert_not_called()
        index.clear()

    job = llm_wiki.start_ingest(
        "resource", "Book", {}, "", "brain", tmp_path, force=True,
        source_table_id="sources", source_table={"id": "sources"}, source_config={"table_id": "sources"},
        expected_reading_identity=expected, before_publication=replace_notes,
    )
    status = llm_wiki_storage.get_job_status(str(job["job_id"]))
    if changed:
        assert status["error"] == "reading_estimate_changed"
        assert index[0]["id"] == "linked"
        apply.assert_not_called()
    else:
        assert status["phase"] == "done"
        assert not index
        apply.assert_called_once()


@pytest.mark.parametrize("phase", ["partial", "error"])
@pytest.mark.parametrize("same_lineage", [True, False])
def test_failed_passage_resume_preserves_prior_publication_only_in_same_lineage(
    monkeypatch, tmp_path, phase, same_lineage,
):
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_publish_saved import _confirmed_review_checkpoint

    monkeypatch.setattr(llm_wiki_storage, 'local_root', lambda: tmp_path)
    monkeypatch.setattr(llm_wiki_storage, '_JOBS', {})
    monkeypatch.setattr(llm_wiki_storage, '_RUNNING_BY_RESOURCE', {})
    published = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    llm_wiki_storage.finish_job(published, phase="done", resume_lineage="reading",
                                published_with_warnings=True)
    (tmp_path / "manifest.json").write_text(json.dumps({
        "last_job_id": published, "published_with_warnings": True,
    }))
    monkeypatch.setattr(llm_wiki_storage, "manifest_path", lambda *_: tmp_path / "manifest.json")
    retry = str(llm_wiki_storage.create_job("sources", "resource")["job_id"])
    llm_wiki_storage.finish_job(
        retry, phase=phase, resume_lineage="reading" if same_lineage else "fresh",
        error="reading_budget_pending_cost", reading_plan={"synthesis_only": False},
    )
    monkeypatch.setattr(llm_wiki_storage, "_JOBS", {})
    status = llm_wiki_storage.get_job_status("resource", "sources")
    assert status["job_id"] == retry and status["phase"] == phase
    assert status["error"] == "reading_budget_pending_cost"
    assert (status.get("published_with_warnings") is True) is same_lineage
    if same_lineage:
        with pytest.raises(LlmWikiActionError, match="already published"):
            _confirmed_review_checkpoint(status, retry, True)
    else:
        assert _confirmed_review_checkpoint(status, retry, True) == retry
