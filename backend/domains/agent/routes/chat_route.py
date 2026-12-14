import asyncio
import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Optional, Sequence, cast

from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import BaseMessage, HumanMessage

from backend.agent.context_safety import sanitize_untrusted_context
from backend.agent.recovery import recovery_metadata
from backend.agent.factory import (
    _explicit_brain_write_tool_names,
    build_agent_turn_plan,
)
from backend.domains.agent.routes.attachments import (
    _attachment_scope_key,
    _consume_attachment_context,
)
from backend.domains.agent.routes.chat_stream import stream_agent_events
from backend.domains.agent.routes.chat_stream_state import AgentStreamState
from backend.domains.agent.responses import _response_language
from backend.domains.agent.routes.chat_error_messages import failure_message
from backend.domains.agent.routes.checkpoints import (
    _chat_thread_id,
    _checkpoint_key,
    _thread_lock,
    public_assistant_profile,
)
from backend.domains.agent.routes.contracts import (
    TURN_TIMEOUT_SECONDS,
    ChatRequest,
)
from backend.domains.agent.routes.router import router
from backend.domains.agent.routes.shared import (
    _validated_identifier,
    _validated_skill_ids,
    _vault_scope,
    chat_stream_scope,
)
from backend.domains.agent.routes.state import cfg
from backend.domains.agent.routes.workflow import get_agent_workflow
from backend.services.agent_chat_preparation import ChatPreparation, current_preparation, preparation_worker
from backend.services.agent_team_skill_sources import bind_chat_skill_sources
from backend.services.agent_cancellation import (
    bind_stream as bind_agent_stream,
)
from backend.services.agent_cancellation import (
    cancel as cancel_agent_turn,
    create_cancel_token,
    is_cancelled,
)
from backend.services.agent_cancellation import (
    release as release_agent_turn,
)
from backend.services.agent_replay import record_event as record_replay_event
from backend.services.agent_stream_protocol import protocolize_stream
from backend.services.turn_idempotency import claim as claim_turn
from backend.services.turn_idempotency import finish as finish_turn
from backend.services.workspace_service import WorkspaceContext, require_role
from backend.utils.errors import metadata_unavailable_detail, safe_error_detail
from backend.utils.metadata_io import MetadataUnavailable

log = logging.getLogger(__name__)


async def _resolve_notebook_turn(
    chat_req: ChatRequest,
    workspace_context: WorkspaceContext,
    session_id: str,
) -> tuple[Optional[Dict[str, Any]], str, str]:
    notebook_refs = [item for item in chat_req.context_refs if item.type == "notebook"]
    if not notebook_refs:
        return None, workspace_context.user_id, session_id
    if len(notebook_refs) != len(chat_req.context_refs):
        raise HTTPException(
            status_code=400,
            detail="A notebook conversation cannot mix other context sources.",
        )
    if chat_req.attachments or chat_req.mentions or chat_req.active_skill_ids:
        raise HTTPException(
            status_code=400,
            detail="Notebook conversations accept notebook evidence only.",
        )
    from backend.services import notebook_service

    primary_notebook_id = str(chat_req.notebook_id or notebook_refs[0].ref).strip()
    notebook_turn = await preparation_worker(
        "vault_context", notebook_service.resolve_chat_contexts,
        primary_notebook_id,
        [item.model_dump(mode="python") for item in notebook_refs],
        workspace_context,
    )
    return (
        notebook_turn,
        str(notebook_turn["principal"]),
        _validated_identifier(str(notebook_turn["session_id"]), "session_id"),
    )


async def _prepare_notebook_overview(
    message: str,
    contexts: list[dict[str, Any]],
    *,
    eligible: bool,
) -> Sequence[BaseMessage]:
    if not eligible:
        return []
    from backend.domains.agent.notebook_quick import collect_overview

    return await preparation_worker("vault_context", collect_overview, message, contexts)


def _chat_user_content(
    chat_req: ChatRequest,
    *,
    vault: Path,
    vault_scope: str,
    workspace_context: WorkspaceContext,
    agent_id: str,
    session_id: str,
) -> tuple[str, list[str]]:
    user_content = chat_req.message
    untrusted_context_flags: list[str] = []
    if chat_req.attachments:
        attachment_scope = _attachment_scope_key(
            vault_scope,
            workspace_context.workspace_id,
            workspace_context.user_id,
            agent_id,
            session_id,
        )
        attachment_text = _consume_attachment_context(
            vault,
            chat_req.attachments,
            attachment_scope,
        )
        if attachment_text:
            safe_attachment, flags = sanitize_untrusted_context(
                attachment_text,
                max_chars=24_000,
            )
            untrusted_context_flags.extend(flags[:8])
            user_content += "\n\nVerified attachment context:\n" + safe_attachment

    mention_lines = []
    for mention in chat_req.mentions:
        mention_type = (mention.type or "").strip().lower()
        mention_id = (mention.id or "").strip()
        if mention_type and mention_id:
            mention_label = (mention.label or "").strip() or mention_id
            mention_lines.append(f"- {mention_type}: {mention_label} (id: {mention_id})")
    if mention_lines:
        user_content += "\n\nSelected mentions context:\n" + "\n".join(mention_lines)
    return user_content, untrusted_context_flags


def _chat_inputs(
    *,
    chat_req: ChatRequest,
    workspace_context: WorkspaceContext,
    notebook_turn: Optional[Dict[str, Any]],
    user_content: str,
    authorized_tool_names: set[str],
    llm_selection: Dict[str, Any],
    turn_plan: Dict[str, Any],
    cancel_token: str,
    trace_id: str,
) -> Dict[str, Any]:
    additional_kwargs: Dict[str, Any] = {"gnosi_visible_content": chat_req.message}
    if chat_req.attachments or chat_req.mentions:
        additional_kwargs['gnosi_extra_context'] = True
    if notebook_turn:
        additional_kwargs["gnosi_author_user_id"] = workspace_context.user_id
        if notebook_turn.get("revision") is not None:
            additional_kwargs["gnosi_notebook_revision"] = notebook_turn["revision"]
    if chat_req.turn_id:
        additional_kwargs["gnosi_turn_id"] = chat_req.turn_id
    return {
        "messages": [HumanMessage(content=user_content, additional_kwargs=additional_kwargs)],
        "user_request": chat_req.message,
        "title_edit": {},
        "turn_authorized_tool_names": sorted(authorized_tool_names),
        "active_skill_ids": list((llm_selection or {}).get("active_skill_ids") or []),
        "current_user_role": workspace_context.role,
        "turn_plan": turn_plan,
        "cancel_token": cancel_token,
        "trace_id": trace_id,
        "turn_started_at": time.monotonic(),
    }


async def _finish_failed_turn(
    *,
    cancel_token: str,
    turn_claimed: bool,
    chat_req: ChatRequest,
    vault_scope: str,
    workspace_context: WorkspaceContext,
    chat_principal: str,
    agent_id: str,
    session_id: str,
) -> None:
    cancelled = is_cancelled(cancel_token)
    if cancel_token:
        release_agent_turn(cancel_token)
    if turn_claimed and chat_req.turn_id:
        await asyncio.to_thread(
            finish_turn,
            vault_scope=vault_scope,
            workspace_id=workspace_context.workspace_id,
            user_id=chat_principal,
            agent_id=agent_id,
            session_id=session_id,
            turn_id=chat_req.turn_id,
            state="cancelled" if cancelled else "failed",
        )


def _require_active_turn(token: str) -> None:
    if is_cancelled(token):
        raise HTTPException(status_code=409, detail="Agent turn cancelled.")


def _bind_submission(token: str, chat_req: ChatRequest, scope: dict[str, str]) -> None:
    if chat_req.cancel_id and not bind_agent_stream(token, f"request-{chat_req.cancel_id}", scope):
        raise HTTPException(status_code=409, detail="Submission attempt already active.")
    _require_active_turn(token)


async def _accept_chat_stream(request: Request, token: str, stream_id: str, scope: dict[str, str]) -> None:
    # A legacy client can only abort its HTTP request before the opening frame.
    if await request.is_disconnected():
        cancel_agent_turn(token)
    _require_active_turn(token)
    bind_agent_stream(token, stream_id, scope)


def _setup_error_response(
    error: Exception | asyncio.CancelledError,
    *,
    request: Request,
    timing_state: AgentStreamState,
    chat_req: ChatRequest,
    workspace_context: WorkspaceContext,
    agent_id: str,
    session_id: str,
    assistant_profile: dict[str, str] | None = None,
) -> StreamingResponse:
    if isinstance(error, asyncio.CancelledError):
        raise error
    if not isinstance(error, (HTTPException, MetadataUnavailable)):
        raise HTTPException(status_code=500, detail=safe_error_detail(error, context="POST /api/agent/chat")) from error
    language = _response_language(chat_req.message)
    if isinstance(error, MetadataUnavailable):
        error_code = "metadata_unavailable"
        language, message = metadata_unavailable_detail(request.headers.get("Accept-Language") or language, error.reason)
    else:
        if error.status_code != 503:
            raise error
        error_code = str(error.detail.get("code")) if isinstance(error.detail, dict) else "service_unavailable"
        message_key = "agent_model_unavailable" if error_code == "agent_model_unavailable" else "service_unavailable"
        message = failure_message(language, message_key)
    recovery = recovery_metadata(error_code, retryable=error.retryable if isinstance(error, MetadataUnavailable) else None)

    async def unavailable_generator() -> AsyncIterator[str]:
        yield json.dumps({
            "type": "error", "code": error_code,
            "content": message, "content_language": language,
            "retryable": recovery["retryable"], "recovery": recovery,
        }) + "\n"
        yield json.dumps(timing_state.metrics_payload()) + "\n"
        yield json.dumps({"type": "done", "has_response": False, "message_count": 0}) + "\n"

    return StreamingResponse(
        protocolize_stream(
            unavailable_generator(),
            stream_id=timing_state.trace_id,
            trace_id=timing_state.trace_id,
            turn_id=chat_req.turn_id or "",
            journal_scope=chat_stream_scope(workspace_context, agent_id, session_id),
            assistant_profile=assistant_profile,
        ),
        media_type="application/x-ndjson",
        status_code=200,
    )


def _resolve_chat_command(chat_req: ChatRequest, profiles: list[dict[str, Any]], profile_id: str) -> tuple[ChatRequest, str, bool]:
    from backend.services.agent_commands import resolve_command
    try:
        command = resolve_command(chat_req.message, profiles)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": str(exc)}) from exc
    if not command:
        return chat_req, profile_id, False
    profile_id, message = command
    updated = chat_req.model_copy(update={"profile_id": profile_id, "message": message, "active_skill_ids": None})
    return updated, profile_id, True


# The endpoint's public contract is an incremental NDJSON stream, not one JSON body.
@router.post("/chat", response_model=None, dependencies=[Depends(bind_chat_skill_sources, scope="request")])
async def chat_endpoint(
    request: Request,
    chat_req: ChatRequest,
    workspace_context: WorkspaceContext = Depends(require_role("editor")),
) -> StreamingResponse:
    """
    Main endpoint for chatting with a specific agent.
    """
    original_message = chat_req.message
    assistant_profile = None
    request_started_at = time.monotonic()
    preparation = ChatPreparation(request_started_at)
    preparation_token = current_preparation.set(preparation)
    cancel_token = ""
    trace_id = uuid.uuid4().hex
    turn_claimed = False
    agent_id = ""
    session_id = ""
    vault_scope = ""
    chat_principal = workspace_context.user_id
    notebook_turn: Optional[Dict[str, Any]] = None
    try:
        agent_id = _validated_identifier(chat_req.agent_id, "agent_id")
        session_id = _validated_identifier(chat_req.session_id, "session_id")
        # Transport identity uses the submitted conversation, even when a
        # notebook resolves to a different internal checkpoint principal.
        stream_scope = chat_stream_scope(workspace_context, agent_id, session_id)
        cancel_token = create_cancel_token(owner=asyncio.current_task())
        _bind_submission(cancel_token, chat_req, stream_scope)
        # Checkpoint identity stays stable when the conversation changes profile.
        profile_id = _validated_identifier(chat_req.profile_id or agent_id, "profile_id")
        from backend.services.principal_agent_migration import ensure_migrated
        conversation_ai = await preparation_worker("configuration", ensure_migrated)
        profiles = conversation_ai.get("agents", [])
        chat_req, profile_id, command_selected = _resolve_chat_command(chat_req, profiles, profile_id)
        addressed_profile = next((p for p in profiles if isinstance(p, dict) and p.get("id") == profile_id
                                  and p.get("enabled", True) and not p.get("plugin_suspended")
                                  and p.get("managed_by") != "llm-wiki"), None)
        assistant_profile = public_assistant_profile(addressed_profile)
        if not assistant_profile:
            raise HTTPException(status_code=409, detail="conversation_profile_unavailable")
        requested_skill_ids = _validated_skill_ids(chat_req.active_skill_ids)
        with preparation.stage("vault_context"):
            vault, vault_scope = _vault_scope()
        notebook_turn, chat_principal, session_id = await _resolve_notebook_turn(
            chat_req,
            workspace_context,
            session_id,
        )
        if chat_req.turn_id:
            with preparation.stage("session"):
                turn_claimed = claim_turn(
                    vault_scope=vault_scope,
                    workspace_id=workspace_context.workspace_id,
                    user_id=chat_principal,
                    agent_id=agent_id,
                    session_id=session_id,
                    turn_id=chat_req.turn_id,
                    trace_id=trace_id,
                )
            if not turn_claimed:
                raise HTTPException(
                    status_code=409,
                    detail="This turn has already been accepted or is still running.",
                )

        # Attachments can require a coordinated file download before model selection.
        user_content, untrusted_context_flags = await preparation_worker(
            "vault_context", _chat_user_content, chat_req,
            vault=vault,
            vault_scope=vault_scope,
            workspace_context=workspace_context,
            agent_id=agent_id,
            session_id=session_id,
        )

        learning_memory = None
        learning_project_id = ""
        project_refs: list[dict[str, Any]] = []
        if not notebook_turn:
            from backend.domains.agent.routes.learning_context import prepare_learning_context

            project_text, project_refs, learning_project_id, learning_memory = await preparation_worker(
                "vault_context", prepare_learning_context, workspace_context, agent_id, session_id,
                chat_req.turn_id or "", chat_req.message, target_profile_id=profile_id,
            )
            user_content += project_text

        # 2. Get the workflow only after request-owned uploads are cleaned up.
        turn_context_refs = [item.model_dump(mode="python") for item in chat_req.context_refs]
        from backend.domains.agent.title_context import mention_context_refs
        from backend.agent.agent_context import merge_context_refs
        turn_context_refs = merge_context_refs(turn_context_refs, mention_context_refs(
            chat_req.message, [mention.model_dump(mode="python") for mention in chat_req.mentions]))
        if project_refs:
            turn_context_refs = merge_context_refs(project_refs, turn_context_refs)
        if notebook_turn:
            turn_context_refs = notebook_turn["contexts"]
        authorized_tool_names = _explicit_brain_write_tool_names(
            chat_req.message,
            chat_req.mentions,
        )
        notebook_overview = await _prepare_notebook_overview(
            chat_req.message,
            turn_context_refs,
            eligible=bool(notebook_turn and not command_selected and not authorized_tool_names),
        )
        from backend.domains.agent.format_commands import apply_format_plan
        from backend.domains.agent.procedure_memory import options
        local_options = await asyncio.to_thread(
            options, chat_req, bool(command_selected or notebook_turn or learning_project_id),
            {"vault_scope": vault_scope, "workspace_id": workspace_context.workspace_id, "user_id": workspace_context.user_id},
            agent_id, profile_id)
        workflow_options: dict[str, Any] = {
            **local_options,
            **({"direct_agent": True} if command_selected or notebook_overview else {}),
            **({"memory_project_id": learning_project_id} if learning_project_id else {}),
        }
        _require_active_turn(cancel_token)
        from backend.services.agent_catalog_snapshot import team_metadata_catalog

        # Share discovery between the principal and its roster only while preparing this request.
        team = (addressed_profile or {}).get("team") or {}
        principal_team = team.get("enabled") and profile_id == conversation_ai.get("active_agent_id") and not command_selected
        with preparation.stage("workflow"), team_metadata_catalog(personal_phase="capture" if principal_team else None):
            workflow, llm_selection = await get_agent_workflow(
                request,
                profile_id,
                llm_mode="agent_default",
                user_message=chat_req.message,
                vault_scope=vault_scope,
                vault_path=vault,
                active_skill_ids=requested_skill_ids,
                turn_context_refs=turn_context_refs,
                memory_user_id=workspace_context.user_id,
                **workflow_options,
            )
        workflow_ready_at = time.monotonic()
        setup_breakdown_ms = preparation.finish(workflow_ready_at)

        authorized_tool_names.update(
            (llm_selection or {}).get("turn_grant_tool_names") or [],
        )
        plain_input = (user_content == original_message and chat_req.active_skill_ids is None
                       and not (command_selected or notebook_turn or turn_context_refs or chat_req.mentions
                                or chat_req.attachments or learning_project_id))
        from backend.domains.agent.supplied_tasks import supplied_chat_operation
        supplied = supplied_chat_operation(original_message) if plain_input and not authorized_tool_names else ""
        turn_plan = build_agent_turn_plan(
            chat_req.message,
            context_refs=(llm_selection or {}).get("context_refs") or [],
            tool_metadata=(llm_selection or {}).get("tools") or [],
            authorized_tool_names=authorized_tool_names,
            provider=str((llm_selection or {}).get("provider") or ""),
            supplied_input=bool(supplied),
        )
        apply_format_plan(turn_plan, llm_selection or {})
        interpretation = turn_plan.get("interpretation") or {}
        await asyncio.to_thread(
            record_replay_event,
            trace_id,
            "plan",
            {
                "mode": turn_plan.get("mode"),
                "route": turn_plan.get("route"),
                "execution": turn_plan.get("execution"),
                "operation": interpretation.get("operation"),
                "confidence": interpretation.get("confidence"),
                "abstain": interpretation.get("abstain"),
                "privacy_classification": (turn_plan.get("privacy") or {}).get("classification"),
            },
        )
        turn_timeout_seconds = max(
            1,
            min(
                TURN_TIMEOUT_SECONDS,
                int(
                    (turn_plan.get("budgets") or {}).get(
                        "timeout_seconds",
                        TURN_TIMEOUT_SECONDS,
                    )
                ),
            ),
        )
        turn_timeout_seconds = TURN_TIMEOUT_SECONDS if (llm_selection or {}).get("mode") == "team" else turn_timeout_seconds
        inputs = _chat_inputs(
            chat_req=chat_req,
            workspace_context=workspace_context,
            notebook_turn=notebook_turn,
            user_content=user_content,
            authorized_tool_names=authorized_tool_names,
            llm_selection=llm_selection,
            turn_plan=turn_plan,
            cancel_token=cancel_token,
            trace_id=trace_id,
        )

        inputs["messages"][0].additional_kwargs.update(
            gnosi_visible_content=original_message, gnosi_assistant_profile=assistant_profile,
        )
        # Each turn replaces this value, including a contextual follow-up on the same checkpoint.
        inputs["supplied_operation"] = supplied
        inputs["notebook_overview"] = bool(notebook_overview)
        inputs["messages"].extend(notebook_overview)
        from backend.services.agent_team_contracts import is_greeting
        if plain_input and is_greeting(original_message):
            inputs["messages"][0].additional_kwargs["gnosi_plain_greeting"] = True

        # 3. Configure memory thread (per agent + session)
        thread_id = _chat_thread_id(
            vault_scope=vault_scope,
            workspace_id=workspace_context.workspace_id,
            user_id=chat_principal,
            agent_id=agent_id,
            session_id=session_id,
        )
        config = {
            "configurable": {"thread_id": thread_id, "workbench_session_id": session_id},
            "recursion_limit": 12,
        }
        turn_lock = _thread_lock(thread_id)

        # 4. Persistence setup
        checkpoint_key = _checkpoint_key(
            vault_scope=vault_scope,
            workspace_id=workspace_context.workspace_id,
            user_id=chat_principal,
            agent_id=agent_id,
        )
        db_path = cast(Path, cfg.paths["CHECKPOINTS"]) / f"agent_{checkpoint_key}.sqlite"
        os.makedirs(db_path.parent, exist_ok=True)

        async def event_generator() -> AsyncIterator[str]:
            if learning_memory:
                yield json.dumps({"type": "memory_saved", "memory_id": learning_memory["memory_id"]}) + "\n"
            async for event in stream_agent_events(
                preferred_language=request.headers.get("Accept-Language", ""),
                assistant_profile=assistant_profile,
                request_started_at=request_started_at,
                workflow_ready_at=workflow_ready_at,
                setup_breakdown_ms=setup_breakdown_ms,
                llm_selection={**(llm_selection or {}), "recovery_excluded": bool(command_selected or notebook_turn or learning_project_id)},
                turn_plan=turn_plan,
                trace_id=trace_id,
                vault_scope=vault_scope,
                workspace_context=workspace_context,
                agent_id=agent_id,
                session_id=session_id,
                turn_timeout_seconds=turn_timeout_seconds,
                chat_req=chat_req,
                untrusted_context_flags=untrusted_context_flags,
                turn_lock=turn_lock,
                db_path=db_path,
                workflow=workflow,
                inputs=inputs,
                config=config,
                cancel_token=cancel_token,
                turn_claimed=turn_claimed,
                chat_principal=chat_principal,
            ):
                yield event

        await _accept_chat_stream(request, cancel_token, trace_id, stream_scope)
        return StreamingResponse(
            protocolize_stream(
                event_generator(),
                stream_id=trace_id,
                trace_id=trace_id,
                turn_id=chat_req.turn_id or "",
                journal_scope=stream_scope,
                assistant_profile=assistant_profile,
            ),
            media_type="application/x-ndjson",
        )

    except (Exception, asyncio.CancelledError) as error:
        setup_breakdown_ms = preparation.finish(time.monotonic())
        if isinstance(error, asyncio.CancelledError):
            cancel_agent_turn(cancel_token)
        if vault_scope and isinstance(error, Exception) and (not isinstance(error, HTTPException) or error.status_code >= 500):
            from backend.services.agent_reliability import setup_failure
            await asyncio.to_thread(setup_failure, chat_req, workspace_context, agent_id, vault_scope, trace_id, error)
        await _finish_failed_turn(
            cancel_token=cancel_token,
            turn_claimed=turn_claimed,
            chat_req=chat_req,
            vault_scope=vault_scope,
            workspace_context=workspace_context,
            chat_principal=chat_principal,
            agent_id=agent_id,
            session_id=session_id,
        )
        return _setup_error_response(
            error,
            request=request,
            timing_state=AgentStreamState(
                request_started_at=request_started_at, workflow_ready_at=preparation.finished_at,
                llm_selection={}, turn_plan={}, trace_id=trace_id, setup_breakdown_ms=setup_breakdown_ms,
                request_text=original_message,
            ),
            chat_req=chat_req,
            workspace_context=workspace_context,
            agent_id=agent_id,
            session_id=chat_req.session_id.strip(),
            assistant_profile=assistant_profile,
        )
    finally:
        current_preparation.reset(preparation_token)
