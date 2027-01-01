"""Declarative organizational model for the Workspace Agentic Office.

Maps Gnosi's built-in and user-configured agent profiles into five isometric
departments/rooms, compiles department views into governed ``AgentTeam``
contracts, and provides deterministic department attribution for runs and AI
usage accounting.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.config.app_config import load_params
from backend.services.agent_operation_catalog import default_profile_id
from backend.services.agent_team_models import AgentTeam, DirectRoute, TeamMember, TeamRole
from backend.services.plugin_agent_profiles import declared_profiles

RoomId = Literal["direction", "research", "editorial", "secretariat", "observatory"]
ProcessKind = Literal["workflow", "automation", "sop"]


class OfficeDeskSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slot_id: str = Field(min_length=1, max_length=64)
    role: TeamRole = "worker"
    x: float = Field(ge=0.0, le=100.0)
    y: float = Field(ge=0.0, le=100.0)
    agent_id: str = ""
    label: str = ""


class OfficeProcessRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=160)
    skill_id: str = ""
    operation: str = ""
    kind: ProcessKind = "workflow"
    vault_path: str = ""


class OfficeDepartment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: RoomId
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    room_image: str
    director_id: str
    member_ids: list[str] = Field(default_factory=list)
    vault_scope: list[str] = Field(default_factory=list)
    budget_monthly_eur: float | None = Field(default=None, ge=0.0)
    operations: list[str] = Field(default_factory=list)
    processes: list[OfficeProcessRef] = Field(default_factory=list)
    desk_slots: list[OfficeDeskSlot] = Field(default_factory=list)
    board_slot: tuple[float, float] = (50.0, 20.0)


class OfficeHierarchyLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    child_id: str = Field(min_length=1, max_length=128)
    parent_id: str = Field(min_length=1, max_length=128)


class OfficeNodePosition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(ge=-2000.0, le=5000.0)
    y: float = Field(ge=-2000.0, le=5000.0)


class OfficeAgentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    department_id: RoomId = "direction"
    supervisor_id: str = Field(default="", max_length=128)
    persona: str = Field(default="", max_length=12_000)
    provider: str = Field(default="", max_length=128)
    model: str = Field(default="", max_length=256)
    skill_ids: list[str] = Field(default_factory=list, max_length=32)


class OfficeDepartmentOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: RoomId
    name: str | None = Field(default=None, min_length=1, max_length=120)
    director_id: str | None = Field(default=None, min_length=1, max_length=128)
    member_ids: list[str] | None = None
    vault_scope: list[str] | None = None
    budget_monthly_eur: float | None = Field(default=None, ge=0.0)
    reports_to: dict[str, str] | None = None
    node_positions: dict[str, OfficeNodePosition] | None = None


class OfficeOrgConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    departments: list[OfficeDepartment] = Field(default_factory=list)
    reports_to: dict[str, str] = Field(default_factory=dict)
    node_positions: dict[str, OfficeNodePosition] = Field(default_factory=dict)


def _principal_agent_id(ai_cfg: dict[str, Any]) -> str:
    active = str(ai_cfg.get("active_agent_id") or "").strip()
    if active:
        return active
    for agent in ai_cfg.get("agents", []) or []:
        if isinstance(agent, dict) and agent.get("enabled", True) and not agent.get("managed_by"):
            identifier = str(agent.get("id") or "").strip()
            if identifier:
                return identifier
    return "principal"


def default_departments(ai_cfg: dict[str, Any] | None = None) -> list[OfficeDepartment]:
    """Deduce the five canonical Gnosi office departments from built-in profiles."""
    cfg = ai_cfg if ai_cfg is not None else (load_params(strict_env=False).ai or {})
    principal_id = _principal_agent_id(cfg)
    reading_reviewer_id = default_profile_id("reading-review")

    return [
        OfficeDepartment(
            id="direction",
            name="Direction & Operations",
            description="Principal coordination, project status, weekly review, skill learning, and temporary specialist hiring.",
            room_image="/office/rooms/direction.jpg",
            director_id=principal_id,
            member_ids=[],
            vault_scope=[],
            operations=["learning", "tables", "planning", "jobs"],
            processes=[
                OfficeProcessRef(
                    id="core.gnosi-project-status",
                    name="Project status",
                    skill_id="core.gnosi-project-status",
                    operation="planning",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-weekly-review",
                    name="Weekly review",
                    skill_id="core.gnosi-weekly-review",
                    operation="planning",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-notion-migration",
                    name="Notion migration",
                    skill_id="core.gnosi-notion-migration",
                    operation="notion",
                    kind="workflow",
                ),
            ],
            desk_slots=[
                OfficeDeskSlot(slot_id="dir-main", role="director", x=37.0, y=55.0, agent_id=principal_id, label="Principal"),
                OfficeDeskSlot(slot_id="dir-temp-1", role="expert", x=62.0, y=56.0, label="Specialist slot 1"),
                OfficeDeskSlot(slot_id="dir-temp-2", role="worker", x=68.0, y=61.0, label="Specialist slot 2"),
                OfficeDeskSlot(slot_id="dir-hire", role="allrounder", x=58.0, y=63.0, label="Retention candidate"),
            ],
            board_slot=(28.0, 38.0),
        ),
        OfficeDepartment(
            id="research",
            name="Library & Research",
            description="Knowledge graph synthesis, bibliographic research, grounded notebooks, and source-grounded reading reviews.",
            room_image="/office/rooms/research.jpg",
            director_id="builtin.llm-wiki.default",
            member_ids=[
                "builtin.resources.default",
                "builtin.grounded-notebooks.default",
                reading_reviewer_id,
            ],
            vault_scope=[],
            operations=["knowledge", "literature", "notebook", "reading-review"],
            processes=[
                OfficeProcessRef(
                    id="core.gnosi-research-dossier",
                    name="Research dossier",
                    skill_id="core.gnosi-research-dossier",
                    operation="literature",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="plugin.llm-wiki.maintain",
                    name="Knowledge maintenance",
                    skill_id="plugin.llm-wiki.maintain",
                    operation="knowledge",
                    kind="workflow",
                ),
            ],
            desk_slots=[
                OfficeDeskSlot(slot_id="res-director", role="director", x=52.0, y=48.0, agent_id="builtin.llm-wiki.default", label="Knowledge"),
                OfficeDeskSlot(slot_id="res-lit", role="documentalist", x=39.0, y=58.0, agent_id="builtin.resources.default", label="Literature"),
                OfficeDeskSlot(slot_id="res-nb", role="expert", x=57.0, y=71.0, agent_id="builtin.grounded-notebooks.default", label="Notebooks"),
                OfficeDeskSlot(slot_id="res-review", role="documentalist", x=67.0, y=62.0, agent_id=reading_reviewer_id, label="Reading reviewer"),
            ],
            board_slot=(50.0, 26.0),
        ),
        OfficeDepartment(
            id="editorial",
            name="Editorial & Publishing",
            description="Writing, structured knowledge capture, faithful translation, and social media publishing.",
            room_image="/office/rooms/editorial.jpg",
            director_id="builtin.ai-platform.default",
            member_ids=[
                "builtin.translation.default",
                "builtin.social-publishing.default",
            ],
            vault_scope=[],
            operations=["writing", "capture", "translation", "social"],
            processes=[
                OfficeProcessRef(
                    id="core.gnosi-knowledge-capture",
                    name="Knowledge capture",
                    skill_id="core.gnosi-knowledge-capture",
                    operation="capture",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-translation-workflow",
                    name="Translation workflow",
                    skill_id="core.gnosi-translation-workflow",
                    operation="translation",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-social-publishing",
                    name="Social publishing",
                    skill_id="core.gnosi-social-publishing",
                    operation="social",
                    kind="workflow",
                ),
            ],
            desk_slots=[
                OfficeDeskSlot(slot_id="ed-director", role="director", x=49.0, y=60.0, agent_id="builtin.ai-platform.default", label="Writing & capture"),
                OfficeDeskSlot(slot_id="ed-trans", role="expert", x=27.0, y=58.0, agent_id="builtin.translation.default", label="Translation"),
                OfficeDeskSlot(slot_id="ed-social", role="worker", x=75.0, y=57.0, agent_id="builtin.social-publishing.default", label="Social publishing"),
            ],
            board_slot=(66.0, 34.0),
        ),
        OfficeDepartment(
            id="secretariat",
            name="Secretariat & Relations",
            description="Inbox triage, meeting preparation and minutes, contacts, and commitment follow-ups.",
            room_image="/office/rooms/secretariat.jpg",
            director_id="builtin.mail.default",
            member_ids=[
                "builtin.calendar.default",
            ],
            vault_scope=[],
            operations=["mail", "meeting", "calendar", "contacts"],
            processes=[
                OfficeProcessRef(
                    id="core.gnosi-inbox-triage",
                    name="Inbox triage",
                    skill_id="core.gnosi-inbox-triage",
                    operation="mail",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-meeting-preparation",
                    name="Meeting preparation",
                    skill_id="core.gnosi-meeting-preparation",
                    operation="meeting",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-relationship-brief",
                    name="Relationship brief",
                    skill_id="core.gnosi-relationship-brief",
                    operation="contacts",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-follow-up-manager",
                    name="Follow-up manager",
                    skill_id="core.gnosi-follow-up-manager",
                    operation="mail",
                    kind="workflow",
                ),
            ],
            desk_slots=[
                OfficeDeskSlot(slot_id="sec-director", role="director", x=38.0, y=60.0, agent_id="builtin.mail.default", label="Mail"),
                OfficeDeskSlot(slot_id="sec-cal", role="administrative", x=66.0, y=54.0, agent_id="builtin.calendar.default", label="Meetings"),
                OfficeDeskSlot(slot_id="sec-contacts", role="administrative", x=50.0, y=42.0, label="Contacts & follow-up"),
            ],
            board_slot=(69.0, 36.0),
        ),
        OfficeDepartment(
            id="observatory",
            name="Observatory & Media",
            description="RSS feeds monitoring, topic evolution timelines, daily briefings, and podcast production.",
            room_image="/office/rooms/observatory.jpg",
            director_id="builtin.feeds-reader.default",
            member_ids=[],
            vault_scope=[],
            operations=["reader", "podcast"],
            processes=[
                OfficeProcessRef(
                    id="core.gnosi-daily-briefing",
                    name="Daily briefing",
                    skill_id="core.gnosi-daily-briefing",
                    operation="podcast",
                    kind="workflow",
                ),
                OfficeProcessRef(
                    id="core.gnosi-reader-topic-evolution",
                    name="Reader topic evolution",
                    skill_id="core.gnosi-reader-topic-evolution",
                    operation="reader",
                    kind="workflow",
                ),
            ],
            desk_slots=[
                OfficeDeskSlot(slot_id="obs-director", role="director", x=37.0, y=56.0, agent_id="builtin.feeds-reader.default", label="Feeds & reader"),
                OfficeDeskSlot(slot_id="obs-podcast", role="worker", x=72.0, y=62.0, label="Daily podcast"),
            ],
            board_slot=(53.0, 29.0),
        ),
    ]


def _infer_department_for_profile(profile: dict[str, Any]) -> RoomId:
    """Infer the best office room for a user-created or plugin agent profile."""
    tokens: list[str] = [
        str(profile.get("id") or "").lower(),
        str(profile.get("managed_by") or "").lower(),
        *(str(s).lower() for s in (profile.get("skill_ids") or []) if isinstance(s, str)),
    ]
    joined = " ".join(tokens)

    research_keys = ("llm-wiki", "literature", "resources", "notebook", "reading-review", "research")
    editorial_keys = ("translation", "social", "writing", "capture", "media", "websites")
    secretariat_keys = ("mail", "calendar", "meeting", "contacts", "inbox-triage", "relationship", "follow-up")
    observatory_keys = ("feeds-reader", "reader", "podcast", "daily-briefing")

    scores: dict[RoomId, int] = {
        "research": sum(1 for k in research_keys if k in joined),
        "editorial": sum(1 for k in editorial_keys if k in joined),
        "secretariat": sum(1 for k in secretariat_keys if k in joined),
        "observatory": sum(1 for k in observatory_keys if k in joined),
        "direction": 0,
    }
    best_room, best_score = max(scores.items(), key=lambda pair: pair[1])
    if best_score > 0:
        return best_room
    return "direction"


def load_office_org(ai_cfg: dict[str, Any] | None = None) -> OfficeOrgConfig:
    """Return effective office org config, merging stored admin overrides and all configured agents."""
    cfg = ai_cfg if ai_cfg is not None else (load_params(strict_env=False).ai or {})
    departments = default_departments(cfg)
    raw_office = cfg.get("office") if isinstance(cfg.get("office"), dict) else {}
    raw_overrides = raw_office.get("departments") if isinstance(raw_office.get("departments"), list) else []
    overrides_by_id: dict[str, OfficeDepartmentOverride] = {}
    for item in raw_overrides:
        if not isinstance(item, dict):
            continue
        try:
            parsed = OfficeDepartmentOverride.model_validate(item)
            overrides_by_id[parsed.id] = parsed
        except ValueError:
            continue

    merged: list[OfficeDepartment] = []
    for dept in departments:
        override = overrides_by_id.get(dept.id)
        if override is None:
            merged.append(dept)
            continue
        update: dict[str, Any] = {}
        if override.name is not None:
            update["name"] = override.name
        if override.director_id is not None:
            update["director_id"] = override.director_id
        if override.member_ids is not None:
            update["member_ids"] = list(dict.fromkeys(override.member_ids))
        if override.vault_scope is not None:
            update["vault_scope"] = list(override.vault_scope)
        if override.budget_monthly_eur is not None:
            update["budget_monthly_eur"] = override.budget_monthly_eur
        merged.append(dept.model_copy(update=update))

    # Automatically include every configured agent in ai.agents that is not yet placed.
    assigned_ids: set[str] = set()
    by_id: dict[RoomId, OfficeDepartment] = {}
    for dept in merged:
        by_id[dept.id] = dept
        assigned_ids.add(dept.director_id)
        assigned_ids.update(dept.member_ids)

    extras_by_room: dict[RoomId, list[str]] = {}
    for profile in cfg.get("agents", []) or []:
        if not isinstance(profile, dict):
            continue
        aid = str(profile.get("id") or "").strip()
        if not aid or aid in assigned_ids:
            continue
        target_room = _infer_department_for_profile(profile)
        extras_by_room.setdefault(target_room, []).append(aid)
        assigned_ids.add(aid)

    if extras_by_room:
        merged = [
            dept.model_copy(update={"member_ids": list(dict.fromkeys([*dept.member_ids, *extras_by_room[dept.id]]))})
            if dept.id in extras_by_room
            else dept
            for dept in merged
        ]

    # Build canonical hierarchy (reports_to): default CEO -> room directors -> room members,
    # overlaid with explicit admin edges while rejecting self-loops and cycles.
    principal_id = next((d.director_id for d in merged if d.id == "direction"), _principal_agent_id(cfg))
    default_reports: dict[str, str] = {}
    for dept in merged:
        if dept.id != "direction" and dept.director_id and dept.director_id != principal_id:
            default_reports[dept.director_id] = principal_id
        for member_id in dept.member_ids:
            if member_id and member_id != dept.director_id:
                default_reports[member_id] = dept.director_id

    stored_reports = raw_office.get("reports_to") if isinstance(raw_office.get("reports_to"), dict) else {}
    effective_reports = dict(default_reports)
    for child, parent in stored_reports.items():
        c = str(child or "").strip()
        p = str(parent or "").strip()
        if not c or not p or c == p:
            continue
        effective_reports[c] = p
    effective_reports = _break_hierarchy_cycles(effective_reports, principal_id)

    stored_positions = raw_office.get("node_positions") if isinstance(raw_office.get("node_positions"), dict) else {}
    node_positions: dict[str, OfficeNodePosition] = {}
    for aid, pos in stored_positions.items():
        if isinstance(pos, dict):
            try:
                node_positions[str(aid)] = OfficeNodePosition.model_validate(pos)
            except ValueError:
                continue

    return OfficeOrgConfig(
        departments=merged,
        reports_to=effective_reports,
        node_positions=node_positions,
    )


def _break_hierarchy_cycles(edges: dict[str, str], root_id: str) -> dict[str, str]:
    """Ensure reports_to is a strict forest/DAG without cycles."""
    cleaned: dict[str, str] = {}
    for child, parent in edges.items():
        if child == root_id or child == parent:
            continue
        # Walk ancestors from parent to ensure child is not reachable.
        cursor = parent
        seen = {child}
        cycle = False
        steps = 0
        while cursor and steps < 64:
            if cursor in seen:
                cycle = True
                break
            seen.add(cursor)
            cursor = cleaned.get(cursor) or edges.get(cursor, "")
            steps += 1
        if not cycle:
            cleaned[child] = parent
    return cleaned


def save_office_org_overrides(
    overrides: list[OfficeDepartmentOverride],
    *,
    reports_to: dict[str, str] | None = None,
    node_positions: dict[str, OfficeNodePosition] | None = None,
) -> OfficeOrgConfig:
    """Persist admin-reviewed department overrides, hierarchy edges, and canvas positions,
    and synchronize director->subordinate edges into governed ``ai.agents[*].team`` contracts.
    """
    from backend.services.agent_skill_assignments import AgentSkillAssignmentStore
    from backend.services.agent_team_models import TEAM_SKILL

    cfg = load_params(strict_env=False)
    store = AgentSkillAssignmentStore(cfg.params_source, cfg.params)
    with store._lock:
        store._refresh_if_changed()
        ai = store.params.setdefault("ai", {})
        office = ai.setdefault("office", {})
        office["version"] = 1
        if overrides:
            # Ensure each agent belongs to at most one department when explicitly moved.
            claimed: set[str] = set()
            sanitized_overrides: list[dict[str, Any]] = []
            for item in overrides:
                dumped = item.model_dump(exclude_none=True)
                dir_id = str(dumped.get("director_id") or "").strip()
                if dir_id:
                    claimed.add(dir_id)
                if "member_ids" in dumped and isinstance(dumped["member_ids"], list):
                    unique_members = [m for m in dict.fromkeys(dumped["member_ids"]) if m not in claimed]
                    claimed.update(unique_members)
                    dumped["member_ids"] = unique_members
                sanitized_overrides.append(dumped)
            office["departments"] = sanitized_overrides

        if reports_to is not None:
            principal_id = _principal_agent_id(ai)
            clean_edges = _break_hierarchy_cycles(
                {str(k).strip(): str(v).strip() for k, v in reports_to.items() if str(k).strip() and str(v).strip()},
                principal_id,
            )
            office["reports_to"] = clean_edges

        if node_positions is not None:
            office["node_positions"] = {
                str(k): v.model_dump() for k, v in node_positions.items() if str(k).strip()
            }

        # Synchronize effective hierarchy into governed AgentTeam contracts on manager profiles
        # so runtime delegation in LangGraph / Settings -> AI stays 100% coherent with the diagram.
        effective_org = load_office_org(deepcopy(ai))
        children_by_parent: dict[str, list[str]] = {}
        for child_id, parent_id in effective_org.reports_to.items():
            children_by_parent.setdefault(parent_id, []).append(child_id)

        agents = ai.get("agents")
        if isinstance(agents, list):
            configured_ids = {str(a.get("id")) for a in agents if isinstance(a, dict) and a.get("id")}
            for profile in agents:
                if not isinstance(profile, dict):
                    continue
                aid = str(profile.get("id") or "")
                if not aid or profile.get("managed_by") == "llm-wiki":
                    continue
                direct_reports = [cid for cid in children_by_parent.get(aid, []) if cid in configured_ids and cid != aid]
                existing_team = profile.get("team") if isinstance(profile.get("team"), dict) else {}
                if direct_reports:
                    existing_members = {
                        str(m.get("agent_id")): m
                        for m in (existing_team.get("members") or [])
                        if isinstance(m, dict) and m.get("agent_id")
                    }
                    synced_members = [
                        existing_members.get(cid, {"agent_id": cid, "roles": ["worker"]})
                        for cid in dict.fromkeys(direct_reports)
                    ][:32]
                    profile["team"] = {
                        "version": 1,
                        "enabled": True,
                        "director_id": aid,
                        "members": synced_members,
                        "direct_routes": [
                            r for r in (existing_team.get("direct_routes") or [])
                            if isinstance(r, dict) and set(r.get("agent_ids") or []).issubset({m["agent_id"] for m in synced_members})
                        ],
                        "temporary": existing_team.get("temporary") or {"enabled": False, "models": [], "skill_ids": []},
                    }
                    skills = list(profile.get("skill_ids") or [])
                    if TEAM_SKILL not in skills:
                        profile["skill_ids"] = [*skills, TEAM_SKILL]

        store.save()
        return load_office_org(deepcopy(ai))


def create_office_agent(payload: OfficeAgentCreateRequest) -> dict[str, Any]:
    """Create a governed agent profile from the Office Org Chart and wire it into its room & supervisor."""
    import re
    import uuid
    from backend.services.agent_skill_assignments import AgentSkillAssignmentStore
    from backend.services.agent_team_models import TEAM_SKILL

    cfg = load_params(strict_env=False)
    store = AgentSkillAssignmentStore(cfg.params_source, cfg.params)
    with store._lock:
        store._refresh_if_changed()
        ai = store.params.setdefault("ai", {})
        agents = ai.setdefault("agents", [])
        principal_id = _principal_agent_id(ai)
        principal = next((a for a in agents if isinstance(a, dict) and a.get("id") == principal_id), {})

        slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")[:32] or "agent"
        agent_id = f"office_{slug}_{uuid.uuid4().hex[:6]}"
        while any(isinstance(a, dict) and a.get("id") == agent_id for a in agents):
            agent_id = f"office_{slug}_{uuid.uuid4().hex[:6]}"

        default_skills_by_room: dict[RoomId, list[str]] = {
            "direction": ["core.gnosi-vault", "core.gnosi-planning"],
            "research": ["core.gnosi-vault", "core.gnosi-literature"],
            "editorial": ["core.gnosi-vault", "core.gnosi-translation"],
            "secretariat": ["core.gnosi-vault", "core.gnosi-mail"],
            "observatory": ["core.gnosi-vault", "core.gnosi-reader"],
        }
        skills = list(dict.fromkeys(payload.skill_ids or default_skills_by_room.get(payload.department_id, ["core.gnosi-vault"])))

        new_profile: dict[str, Any] = {
            "id": agent_id,
            "name": payload.name.strip(),
            "enabled": True,
            "icon": "Bot",
            "provider": (payload.provider or str(principal.get("provider") or "")).strip(),
            "model": (payload.model or str(principal.get("model") or "")).strip(),
            "persona": payload.persona.strip(),
            "context": "",
            "context_refs": [],
            "skill_ids": skills,
            "model_strategy": {
                "schema_version": 1,
                "mode": "pinned",
                "decision_engine": "rules",
                "allowed_models": [],
            },
        }
        agents.append(new_profile)

        # Place agent in target department & wire supervisor edge
        current_org = load_office_org(deepcopy(ai))
        office = ai.setdefault("office", {})
        office["version"] = 1
        target_dept = next((d for d in current_org.departments if d.id == payload.department_id), current_org.departments[0])
        supervisor_id = payload.supervisor_id.strip() or target_dept.director_id

        dept_overrides: list[dict[str, Any]] = []
        for dept in current_org.departments:
            members = [m for m in dept.member_ids if m != agent_id]
            if dept.id == payload.department_id:
                members.append(agent_id)
            dept_overrides.append({
                "id": dept.id,
                "director_id": dept.director_id,
                "member_ids": list(dict.fromkeys(members)),
            })
        office["departments"] = dept_overrides

        reports = dict(current_org.reports_to)
        if supervisor_id and supervisor_id != agent_id:
            reports[agent_id] = supervisor_id
        office["reports_to"] = _break_hierarchy_cycles(reports, principal_id)

        # Sync supervisor's governed AgentTeam contract
        supervisor_profile = next(
            (a for a in agents if isinstance(a, dict) and a.get("id") == supervisor_id and a.get("managed_by") != "llm-wiki"),
            None,
        )
        if supervisor_profile is not None:
            existing_team = supervisor_profile.get("team") if isinstance(supervisor_profile.get("team"), dict) else {}
            members_list = list(existing_team.get("members") or [])
            if not any(isinstance(m, dict) and m.get("agent_id") == agent_id for m in members_list):
                members_list.append({"agent_id": agent_id, "roles": ["worker"]})
            supervisor_profile["team"] = {
                "version": 1,
                "enabled": True,
                "director_id": supervisor_id,
                "members": members_list[:32],
                "direct_routes": list(existing_team.get("direct_routes") or []),
                "temporary": existing_team.get("temporary") or {"enabled": False, "models": [], "skill_ids": []},
            }
            sup_skills = list(supervisor_profile.get("skill_ids") or [])
            if TEAM_SKILL not in sup_skills:
                supervisor_profile["skill_ids"] = [*sup_skills, TEAM_SKILL]

        store.save()
        return {
            "agent_id": agent_id,
            "name": new_profile["name"],
            "department_id": payload.department_id,
            "supervisor_id": supervisor_id,
        }


def compile_department_team(department: OfficeDepartment) -> AgentTeam:
    """Compile a declarative department into a governed ``AgentTeam`` contract."""
    member_ids = list(dict.fromkeys([department.director_id, *department.member_ids]))
    members: list[TeamMember] = []
    slot_roles = {slot.agent_id: slot.role for slot in department.desk_slots if slot.agent_id}
    for agent_id in member_ids:
        roles: list[TeamRole] = ["director"] if agent_id == department.director_id else [slot_roles.get(agent_id, "worker")]
        members.append(TeamMember(agent_id=agent_id, roles=roles))

    direct_routes: list[DirectRoute] = []
    for op in dict.fromkeys(department.operations):
        direct_routes.append(DirectRoute(operation=op, agent_ids=[department.director_id]))

    return AgentTeam(
        enabled=True,
        director_id=department.director_id,
        members=members,
        direct_routes=direct_routes,
    )


def department_for_agent(agent_id: str, operation: str = "", ai_cfg: dict[str, Any] | None = None) -> RoomId:
    """Deterministically attribute an agent or operation to an office department."""
    org = load_office_org(ai_cfg)
    normalized_agent = (agent_id or "").strip()
    normalized_op = (operation or "").strip().lower()

    if normalized_agent:
        for dept in org.departments:
            if normalized_agent == dept.director_id or normalized_agent in dept.member_ids:
                return dept.id

    if normalized_op:
        for dept in org.departments:
            if any(normalized_op == op or normalized_op.startswith(f"{op}.") for op in dept.operations):
                return dept.id

    return "direction"


def known_builtin_profile_map() -> dict[str, dict[str, Any]]:
    """Return all declared built-in profiles keyed by agent_id."""
    result: dict[str, dict[str, Any]] = {}
    for templates in declared_profiles().values():
        for template in templates:
            result[str(template["id"])] = template
    return result
