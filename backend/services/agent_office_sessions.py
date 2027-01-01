"""Room @mention session routing, artifact reference extraction, and SOP process helpers."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.config.app_config import load_params
from backend.services.agent_execution_models import ExecutionScope
from backend.services.agent_office_org import (
    OfficeDepartment,
    OfficeProcessRef,
    RoomId,
    load_office_org,
)

MENTION_RE = re.compile(r"@([a-zA-Z0-9._-]+)")
BROADCAST_TOKENS = frozenset({"all", "room", "sala", "tots", "todos"})

ArtifactKind = Literal["note", "pdf", "image", "video", "table"]


class OfficeArtifactRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: ArtifactKind
    path: str = Field(min_length=1, max_length=512)
    title: str = ""


class RoomDispatchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department_id: RoomId
    routing_mode: Literal["director_default", "explicit_mentions", "room_broadcast"]
    target_agent_ids: list[str] = Field(default_factory=list)
    participants: list[str] = Field(default_factory=list)
    unmatched_mentions: list[str] = Field(default_factory=list)
    clean_message: str = ""


def _agent_aliases(dept: OfficeDepartment, ai_cfg: dict[str, Any]) -> dict[str, str]:
    """Build case-insensitive alias -> canonical agent_id map for a department."""
    profiles = {
        str(p.get("id")): p
        for p in (ai_cfg.get("agents", []) or [])
        if isinstance(p, dict) and p.get("id")
    }
    aliases: dict[str, str] = {}
    ordered = list(dict.fromkeys([dept.director_id, *dept.member_ids]))
    for aid in ordered:
        aliases[aid.lower()] = aid
        # Short alias (e.g., builtin.mail.default -> mail, builtin.llm-wiki.default -> llm-wiki)
        parts = aid.split(".")
        if len(parts) == 3 and parts[0] == "builtin" and parts[2] == "default":
            aliases[parts[1].lower()] = aid
        profile = profiles.get(aid) or {}
        name = str(profile.get("name") or "").strip()
        if name:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            if slug:
                aliases[slug] = aid
            first_word = slug.split("-")[0]
            if first_word and first_word not in aliases:
                aliases[first_word] = aid
    for slot in dept.desk_slots:
        if slot.agent_id and slot.label:
            slug = re.sub(r"[^a-z0-9]+", "-", slot.label.lower()).strip("-")
            if slug:
                aliases[slug] = slot.agent_id
    return aliases


def resolve_room_mentions(
    department_id: RoomId,
    message: str,
    existing_participants: list[str] | None = None,
    ai_cfg: dict[str, Any] | None = None,
) -> RoomDispatchPlan:
    """Resolve who should answer a room message without duplicate participants or accidental broadcasts.

    Rules:
    - No ``@mention`` -> routes ONLY to the department director.
    - ``@agent`` -> routes ONLY to the unique matched agents (never duplicates existing participants).
    - ``@room`` / ``@sala`` / ``@all`` / ``@tots`` -> explicit broadcast to all room members.
    """
    cfg = ai_cfg if ai_cfg is not None else (load_params(strict_env=False).ai or {})
    org = load_office_org(cfg)
    dept = next((d for d in org.departments if d.id == department_id), None)
    if dept is None:
        raise LookupError(f"office_department_not_found:{department_id}")

    room_roster = list(dict.fromkeys([dept.director_id, *dept.member_ids]))
    aliases = _agent_aliases(dept, cfg)
    raw_mentions = MENTION_RE.findall(message or "")

    # Deduplicated participant set preserves order and never adds an agent twice.
    participants: list[str] = list(dict.fromkeys(existing_participants or [dept.director_id]))

    if not raw_mentions:
        targets = [dept.director_id]
        for aid in targets:
            if aid not in participants:
                participants.append(aid)
        return RoomDispatchPlan(
            department_id=department_id,
            routing_mode="director_default",
            target_agent_ids=targets,
            participants=participants,
            clean_message=(message or "").strip(),
        )

    lowered = [m.lower() for m in raw_mentions]
    if any(token in BROADCAST_TOKENS for token in lowered):
        targets = list(room_roster)
        for aid in targets:
            if aid not in participants:
                participants.append(aid)
        return RoomDispatchPlan(
            department_id=department_id,
            routing_mode="room_broadcast",
            target_agent_ids=targets,
            participants=participants,
            clean_message=(message or "").strip(),
        )

    matched: list[str] = []
    unmatched: list[str] = []
    for token in raw_mentions:
        canonical = aliases.get(token.lower())
        if canonical is None:
            if token not in unmatched:
                unmatched.append(token)
        elif canonical not in matched:
            matched.append(canonical)

    if not matched:
        # Unrecognized @tokens fall back safely to the department director.
        targets = [dept.director_id]
        routing_mode: Literal["director_default", "explicit_mentions", "room_broadcast"] = "director_default"
    else:
        targets = matched
        routing_mode = "explicit_mentions"

    for aid in targets:
        if aid not in participants:
            participants.append(aid)

    return RoomDispatchPlan(
        department_id=department_id,
        routing_mode=routing_mode,
        target_agent_ids=targets,
        participants=participants,
        unmatched_mentions=unmatched,
        clean_message=(message or "").strip(),
    )


def extract_artifact_refs(text: str) -> list[OfficeArtifactRef]:
    """Extract typed in-vault artifact references (notes, PDFs, images, videos) from agent output."""
    if not text:
        return []
    refs: list[OfficeArtifactRef] = []
    seen: set[str] = set()

    # Wikilinks [[Folder/Note]]
    for match in re.finditer(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|([^\]]+))?\]\]", text):
        raw_path = match.group(1).strip()
        title = (match.group(2) or raw_path.rsplit("/", 1)[-1]).strip()
        if not raw_path or raw_path in seen:
            continue
        seen.add(raw_path)
        refs.append(OfficeArtifactRef(kind="note", path=raw_path, title=title))

    # Relative markdown/media file paths mentioned in text
    ext_map: dict[str, ArtifactKind] = {
        ".md": "note",
        ".pdf": "pdf",
        ".png": "image",
        ".jpg": "image",
        ".jpeg": "image",
        ".webp": "image",
        ".gif": "image",
        ".mp4": "video",
        ".webm": "video",
        ".mov": "video",
    }
    for match in re.finditer(r"(?<![:/\w])([A-Za-z0-9_./-]+\.(?:md|pdf|png|jpe?g|webp|gif|mp4|webm|mov))\b", text, re.IGNORECASE):
        raw_path = match.group(1).strip()
        if raw_path.startswith("..") or "/.." in raw_path or raw_path in seen:
            continue
        suffix = Path(raw_path).suffix.lower()
        kind = ext_map.get(suffix)
        if kind is None:
            continue
        seen.add(raw_path)
        refs.append(OfficeArtifactRef(kind=kind, path=raw_path, title=Path(raw_path).name))

    return refs


def list_room_processes(scope: ExecutionScope, department_id: RoomId) -> list[OfficeProcessRef]:
    """Return built-in workflows plus any Vault SOP Markdown notes assigned to this room."""
    org = load_office_org()
    dept = next((d for d in org.departments if d.id == department_id), None)
    if dept is None:
        raise LookupError(f"office_department_not_found:{department_id}")

    processes = list(dept.processes)
    vault_root = Path(scope.vault_path)
    for folder_name in ("Oficina/Processos", "Office/Processes"):
        sop_dir = vault_root / folder_name
        if not sop_dir.is_dir():
            continue
        for md_file in sorted(sop_dir.glob("*.md"))[:50]:
            try:
                head = md_file.read_text(encoding="utf-8", errors="ignore")[:1024]
            except OSError:
                continue
            dept_match = re.search(r"^\s*department\s*:\s*([a-z0-9_-]+)\s*$", head, re.MULTILINE)
            if dept_match and dept_match.group(1).strip().lower() != department_id:
                continue
            if not dept_match and department_id != "direction":
                continue
            rel = md_file.relative_to(vault_root).as_posix()
            processes.append(
                OfficeProcessRef(
                    id=f"sop:{rel}",
                    name=md_file.stem.replace("-", " ").replace("_", " ").strip().title(),
                    skill_id="core.gnosi-vault",
                    operation="sop",
                    kind="sop",
                    vault_path=rel,
                )
            )
    return processes
