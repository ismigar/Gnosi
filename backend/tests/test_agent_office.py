"""Tests for the Workspace Agentic Office (org, state, stream, usage ROI, CLI governance, mentions)."""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.agent.json_tool_model import JsonToolModel
from backend.domains.agent.cli_subscription_llm import (
    SubscriptionCliChatModel,
    _sanitized_env,
    assert_subscription_cli_allowed,
    build_cli_command,
    estimate_api_equivalent_usd,
)
from backend.services import agent_execution_store as run_store
from backend.services import ai_usage_dashboard as usage_dashboard
from backend.services import ai_usage_ledger as usage_ledger
from backend.services.agent_execution_models import AgentRun, ExecutionScope
from backend.services.agent_office_org import (
    compile_department_team,
    default_departments,
    department_for_agent,
)
from backend.services.agent_office_sessions import (
    extract_artifact_refs,
    list_room_processes,
    resolve_room_mentions,
)
from backend.services.agent_office_state import (
    build_office_snapshot,
    notify_office_change,
    office_event_stream,
)


def _scope(vault: Path, *, user_id: str = "u-alice", workspace_id: str = "ws-1", role: str = "owner") -> ExecutionScope:
    return ExecutionScope(
        user_id=user_id,
        workspace_id=workspace_id,
        vault_path=str(vault),
        role=role,  # type: ignore[arg-type]
    )


def _patch_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, gnosi_mode: str = "org") -> Path:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr("backend.config.data_dir.resolve_data_dir", lambda create=True: data_dir)
    monkeypatch.setattr("backend.services.agent_execution_store.resolve_data_dir", lambda create=True: data_dir)
    monkeypatch.setattr("backend.services.agent_office_state.resolve_data_dir", lambda create=True: data_dir)
    monkeypatch.setattr("backend.services.ai_usage_ledger.resolve_data_dir", lambda create=True: data_dir)

    fake_cfg = SimpleNamespace(
        gnosi_mode=gnosi_mode,
        ai={
            "active_agent_id": "principal",
            "agents": [
                {"id": "principal", "name": "Principal", "enabled": True, "provider": "openai", "model": "gpt-4o"},
                {"id": "builtin.llm-wiki.default", "name": "Knowledge", "enabled": True, "provider": "openai", "model": "gpt-4o"},
                {"id": "builtin.resources.default", "name": "Literature assistance", "enabled": True, "provider": "openai", "model": "gpt-4o-mini"},
                {"id": "builtin.ai-platform.default", "name": "Writing & capture", "enabled": True, "provider": "anthropic", "model": "claude-sonnet-4-5"},
                {"id": "builtin.translation.default", "name": "Translation", "enabled": True, "provider": "openai", "model": "gpt-4o-mini"},
                {"id": "builtin.social-publishing.default", "name": "Social publishing", "enabled": True, "provider": "openai", "model": "gpt-4o-mini"},
                {"id": "builtin.mail.default", "name": "Mail", "enabled": True, "provider": "claude-cli", "model": "sonnet"},
                {"id": "builtin.calendar.default", "name": "Meetings", "enabled": True, "provider": "openai", "model": "gpt-4o-mini"},
                {"id": "builtin.feeds-reader.default", "name": "Feeds & podcasts", "enabled": True, "provider": "deepseek", "model": "deepseek-chat"},
            ],
            "subscriptions": {
                "claude-cli": {"monthly_fee_usd": 100.0},
            },
        },
        paths={"LOCAL_DATA": str(data_dir)},
        get=lambda key, default=None: {"currency": "USD"} if key == "settings" else default,
    )
    monkeypatch.setattr("backend.config.app_config.load_params", lambda strict_env=False: fake_cfg)
    monkeypatch.setattr("backend.services.agent_office_org.load_params", lambda strict_env=False: fake_cfg)
    monkeypatch.setattr("backend.services.agent_office_state.load_params", lambda strict_env=False: fake_cfg)
    monkeypatch.setattr("backend.domains.agent.cli_subscription_llm.load_params", lambda strict_env=False: fake_cfg)
    return vault_dir


def test_default_five_departments_and_team_compilation() -> None:
    departments = default_departments({"active_agent_id": "principal", "agents": []})
    ids = [d.id for d in departments]
    assert ids == ["direction", "research", "editorial", "secretariat", "observatory"]
    for dept in departments:
        team = compile_department_team(dept)
        assert team.enabled is True
        assert team.director_id == dept.director_id
        assert any(m.agent_id == dept.director_id and "director" in m.roles for m in team.members)

    assert department_for_agent("builtin.resources.default") == "research"
    assert department_for_agent("builtin.translation.default") == "editorial"
    assert department_for_agent("builtin.mail.default") == "secretariat"
    assert department_for_agent("builtin.feeds-reader.default") == "observatory"
    assert department_for_agent("unknown-agent", "mail") == "secretariat"


def test_custom_user_agents_auto_assigned_to_rooms(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vault = _patch_env(monkeypatch, tmp_path, gnosi_mode="personal")
    from backend.services.agent_office_org import load_office_org

    custom_cfg = {
        "active_agent_id": "principal",
        "agents": [
            {"id": "principal", "name": "Agent principal", "enabled": True},
            {"id": "custom-general", "name": "Assistent personal", "enabled": True, "skill_ids": ["core.gnosi-vault"]},
            {"id": "custom-researcher", "name": "Investigador PDF", "enabled": True, "skill_ids": ["core.gnosi-literature"]},
            {"id": "custom-mail", "name": "Secretari correu", "enabled": True, "skill_ids": ["core.gnosi-mail"]},
        ],
    }
    org = load_office_org(custom_cfg)
    by_id = {d.id: d for d in org.departments}
    assert "custom-general" in by_id["direction"].member_ids
    assert "custom-researcher" in by_id["research"].member_ids
    assert "custom-mail" in by_id["secretariat"].member_ids

    # Also verify snapshot assigns valid desk slots even when rooms overflow predefined slots.
    snap = build_office_snapshot(_scope(vault))
    assert all(a.slot is not None for d in snap.departments for a in d.agents)


def test_hierarchy_cycle_breaking_and_team_sync() -> None:
    from backend.services.agent_office_org import _break_hierarchy_cycles, load_office_org

    # Cycle A -> B -> A must be broken cleanly while valid chain C -> B -> principal stays intact.
    cleaned = _break_hierarchy_cycles(
        {"a": "b", "b": "a", "c": "d", "d": "principal", "self": "self"},
        "principal",
    )
    assert "self" not in cleaned
    assert not (cleaned.get("a") == "b" and cleaned.get("b") == "a")
    assert cleaned["c"] == "d" and cleaned["d"] == "principal"

    org = load_office_org({
        "active_agent_id": "principal",
        "agents": [
            {"id": "principal", "name": "Principal", "enabled": True},
            {"id": "builtin.mail.default", "name": "Mail", "enabled": True},
            {"id": "builtin.calendar.default", "name": "Meetings", "enabled": True},
        ],
    })
    assert org.reports_to["builtin.mail.default"] == "principal"
    assert org.reports_to["builtin.calendar.default"] == "builtin.mail.default"


def test_workspace_snapshot_masks_personal_data_for_other_users(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vault = _patch_env(monkeypatch, tmp_path, gnosi_mode="org")
    alice = _scope(vault, user_id="u-alice", role="editor")
    bob_admin = _scope(vault, user_id="u-bob", role="admin")

    now = time.time()
    run = AgentRun(
        run_id="run-mail-1",
        agent_id="builtin.mail.default",
        skill_id="core.gnosi-inbox-triage",
        operation="mail",
        origin="chat",
        status="running",
        created_at=now,
        updated_at=now,
        provider="claude-cli",
        model="sonnet",
    )
    run_store.create(run, alice, {"mode": "chat"}, {"scope": alice.model_dump()})

    # Owner (Alice) sees full details.
    alice_snap = build_office_snapshot(alice)
    sec_alice = next(d for d in alice_snap.departments if d.department.id == "secretariat")
    mail_alice = next(a for a in sec_alice.agents if a.agent_id == "builtin.mail.default")
    assert mail_alice.status == "working"
    assert mail_alice.private_to_owner is False
    assert mail_alice.current_run_id == "run-mail-1"

    # Another workspace member (even admin Bob) sees active status but masked PERSONAL_DATA details.
    bob_snap = build_office_snapshot(bob_admin)
    sec_bob = next(d for d in bob_snap.departments if d.department.id == "secretariat")
    mail_bob = next(a for a in sec_bob.agents if a.agent_id == "builtin.mail.default")
    assert mail_bob.status == "working"
    assert mail_bob.private_to_owner is True
    assert mail_bob.current_run_id == ""
    assert mail_bob.current_operation == "private"


def test_office_event_stream_pushes_updates_on_change(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vault = _patch_env(monkeypatch, tmp_path, gnosi_mode="personal")
    alice = _scope(vault, user_id="u-alice", role="owner")

    async def _collect() -> list[dict]:
        events: list[dict] = []
        stream = office_event_stream(alice, heartbeat_seconds=10.0, check_interval_seconds=5.0, max_events=2)
        first = json.loads(await anext(stream))
        events.append(first)

        now = time.time()
        run_store.create(
            AgentRun(
                run_id="run-res-1",
                agent_id="builtin.resources.default",
                skill_id="core.gnosi-literature",
                operation="literature",
                origin="chat",
                status="running",
                created_at=now,
                updated_at=now,
            ),
            alice,
            {"mode": "chat"},
            {"scope": alice.model_dump()},
        )
        notify_office_change(alice.workspace_id)
        second = json.loads(await anext(stream))
        events.append(second)
        return events

    events = asyncio.run(_collect())
    assert events[0]["type"] == "office_snapshot"
    assert events[1]["type"] == "office_update"
    assert events[1]["snapshot"]["total_working"] == 1


def test_department_usage_and_subscription_roi(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vault = _patch_env(monkeypatch, tmp_path, gnosi_mode="personal")
    monkeypatch.setattr("backend.services.ai_usage_dashboard.currency_context", lambda: {"code": "USD", "symbol": "$", "usd_rate": 1.0})
    alice = _scope(vault, user_id="u-alice", role="owner")

    usage_ledger.write_call(
        provider="claude-cli",
        model_id="sonnet",
        input_tokens=1_000_000,
        output_tokens=500_000,
        cost_usd=0,
        cost_source="subscription",
        api_equivalent_cost_usd=150.0,
        metadata={
            "agent_id": "builtin.mail.default",
            "agent_name": "Mail",
            "operation": "mail",
            "origin": "chat",
            "run_id": "r1",
            "workspace_id": "ws-1",
            "user_id": "u-alice",
            "profile": "default",
        },
    )
    usage_ledger.write_call(
        provider="openai",
        model_id="gpt-4o",
        input_tokens=100_000,
        output_tokens=50_000,
        cost_usd=2.5,
        cost_source="estimated",
        metadata={
            "agent_id": "builtin.resources.default",
            "agent_name": "Literature assistance",
            "operation": "literature",
            "origin": "chat",
            "run_id": "r2",
            "workspace_id": "ws-1",
            "user_id": "u-alice",
            "profile": "default",
        },
    )

    report = usage_dashboard.office_usage_report(alice, days=30)
    assert report["total_cost_usd"] == pytest.approx(2.5)
    assert report["total_api_equivalent_cost_usd"] == pytest.approx(152.5)

    sec = next(d for d in report["departments"] if d["department_id"] == "secretariat")
    res = next(d for d in report["departments"] if d["department_id"] == "research")
    assert sec["api_equivalent_cost_usd"] == pytest.approx(150.0)
    assert res["cost_usd"] == pytest.approx(2.5)

    sub = next(s for s in report["subscription_roi"] if s["provider"] == "claude-cli")
    assert sub["monthly_fee_usd"] == pytest.approx(100.0)
    assert sub["api_equivalent_cost_usd"] == pytest.approx(150.0)
    assert sub["net_savings_usd"] == pytest.approx(50.0)


def test_subscription_cli_governance_and_tos_guard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_env(monkeypatch, tmp_path, gnosi_mode="org")
    with pytest.raises(PermissionError, match="subscription_cli_requires_local_personal_mode"):
        assert_subscription_cli_allowed()

    _patch_env(monkeypatch, tmp_path, gnosi_mode="personal")
    assert_subscription_cli_allowed()

    # Native CLI tools must be explicitly disabled.
    claude_cmd = build_cli_command("claude-cli", "sonnet", "sys")
    assert "--tools" in claude_cmd and claude_cmd[claude_cmd.index("--tools") + 1] == ""
    assert "--max-turns" in claude_cmd and claude_cmd[claude_cmd.index("--max-turns") + 1] == "1"
    assert "--no-session-persistence" in claude_cmd

    codex_cmd = build_cli_command("codex-cli", "o4-mini", "sys")
    assert "--sandbox" in codex_cmd and codex_cmd[codex_cmd.index("--sandbox") + 1] == "read-only"
    assert "--skip-git-repo-check" in codex_cmd
    assert "--ephemeral" in codex_cmd
    assert "features.shell_tool=false" in codex_cmd
    assert "mcp_servers={}" in codex_cmd

    # Secrets must be stripped from subprocess env.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-anthropic")
    monkeypatch.setenv("GNOSI_JWT_SECRET", "secret-jwt")
    env = _sanitized_env()
    assert "ANTHROPIC_API_KEY" not in env
    assert "GNOSI_JWT_SECRET" not in env

    # bind_tools must wrap in Gnosi's JsonToolModel so GovernedToolNode stays in control.
    model = SubscriptionCliChatModel(provider="claude-cli", model_name="sonnet")
    bound = model.bind_tools([])
    assert isinstance(bound, JsonToolModel)
    assert estimate_api_equivalent_usd("claude-cli", "sonnet", 1_000_000, 0) == pytest.approx(3.0)


def test_room_mentions_prevent_accidental_broadcast_and_duplicates(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_env(monkeypatch, tmp_path, gnosi_mode="personal")

    # 1. No mention -> director only (never broadcast to all members).
    plan_default = resolve_room_mentions("editorial", "Prepare the newsletter draft")
    assert plan_default.routing_mode == "director_default"
    assert plan_default.target_agent_ids == ["builtin.ai-platform.default"]

    # 2. Explicit @translation -> only Translation agent, no duplicates when re-mentioned.
    plan_mention = resolve_room_mentions(
        "editorial",
        "@translation translate this to Catalan please @translation",
        existing_participants=["builtin.ai-platform.default", "builtin.translation.default"],
    )
    assert plan_mention.routing_mode == "explicit_mentions"
    assert plan_mention.target_agent_ids == ["builtin.translation.default"]
    assert plan_mention.participants == ["builtin.ai-platform.default", "builtin.translation.default"]

    # 3. Explicit @sala -> broadcast to all unique room members.
    plan_broadcast = resolve_room_mentions("editorial", "@sala review launch plan")
    assert plan_broadcast.routing_mode == "room_broadcast"
    assert plan_broadcast.target_agent_ids == [
        "builtin.ai-platform.default",
        "builtin.translation.default",
        "builtin.social-publishing.default",
    ]


def test_artifact_extraction_and_sop_discovery(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vault = _patch_env(monkeypatch, tmp_path, gnosi_mode="personal")
    sop_dir = vault / "Oficina" / "Processos"
    sop_dir.mkdir(parents=True)
    (sop_dir / "revisio-bibliografica.md").write_text("---\ndepartment: research\n---\n# Revisió\n", encoding="utf-8")

    alice = _scope(vault)
    processes = list_room_processes(alice, "research")
    assert any(p.kind == "sop" and p.vault_path == "Oficina/Processos/revisio-bibliografica.md" for p in processes)

    refs = extract_artifact_refs(
        "Saved [[Recerca/Resum]] and exported media/reel-final.mp4 plus docs/paper.pdf. Ignored ../secret.md."
    )
    assert [(r.kind, r.path) for r in refs] == [
        ("note", "Recerca/Resum"),
        ("video", "media/reel-final.mp4"),
        ("pdf", "docs/paper.pdf"),
    ]
