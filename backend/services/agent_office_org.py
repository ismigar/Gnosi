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


class OfficeDepartmentOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: RoomId
    name: str | None = Field(default=None, min_length=1, max_length=120)
    director_id: str | None = Field(default=None, min_length=1, max_length=128)
    member_ids: list[str] | None = None
    vault_scope: list[str] | None = None
    budget_monthly_eur: float | None = Field(default=None, ge=0.0)


class OfficeOrgConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    departments: list[OfficeDepartment] = Field(default_factory=list)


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

    return OfficeOrgConfig(departments=merged)


def save_office_org_overrides(overrides: list[OfficeDepartmentOverride]) -> OfficeOrgConfig:
    """Persist admin-reviewed department overrides into params.yaml under ``ai.office``."""
    from backend.services.agent_skill_assignments import AgentSkillAssignmentStore

    cfg = load_params(strict_env=False)
    store = AgentSkillAssignmentStore(cfg.params_source, cfg.params)
    with store._lock:
        store._refresh_if_changed()
        ai = store.params.setdefault("ai", {})
        office = ai.setdefault("office", {})
        office["version"] = 1
        office["departments"] = [item.model_dump(exclude_none=True) for item in overrides]
        store.save()
        return load_office_org(deepcopy(ai))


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
