"""Read Brain fields through stable roles and immutable property IDs."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Protocol

from backend.domains.vault.registry.records import RecordReader, is_record
from backend.services.field_resolver import get_meta_value
from backend.services.plugin_fields import bindings, role_property
from backend.utils.open_values import iterable_values

LEGACY_NAMES = {
    "idea_type": ("Tipus", "Idea type", "Tipus d’idea", "Tipo de idea", "Type d’idée"),
    "page": ("Pàgina", "Page", "Página"),
    "position": ("Posició", "Position", "position", "Posición"),
}


def role_id(table: RecordReader, config: RecordReader, role: str) -> str:
    roles = config.get("brain_roles")
    field_id = str(roles.get(role) or "") if is_record(roles) else ""
    if field_id and any(
        is_record(p) and p.get("id") == field_id
        for p in iterable_values(table.get("properties") or [])
    ):
        return field_id
    prop = role_property(table, "llm-wiki", role)
    return str((prop or {}).get("id") or "")


def role_value(
    metadata: RecordReader, table: RecordReader, config: RecordReader, role: str
) -> object:
    field_id = role_id(table, config, role)
    if field_id:
        return get_meta_value(metadata, table, field_id)
    # Compatibility for unbound legacy records; registered roles use only IDs.
    return next(
        (
            metadata.get(name)
            for name in LEGACY_NAMES.get(role, ())
            if metadata.get(name) not in (None, "")
        ),
        None,
    )


class _MetadataItems(Protocol):
    """Read-only metadata entries consumed by source-relation matching."""

    def items(self) -> Iterable[tuple[object, object]]: ...


def fonts_ids(meta: _MetadataItems, table: dict[str, object] | None = None) -> list[str]:
    """Extract linked page ids from any known source relation metadata."""
    source_keys: set[str] = set()
    for prop in iterable_values((table or {}).get("properties") or []):
        if isinstance(prop, dict) and bindings(prop).get("llm-wiki", "").startswith("source:"):
            source_keys.update(str(value) for value in (prop.get("id"), prop.get("name")) if value)
            source_keys.update(str(value) for value in iterable_values(prop.get("aliases") or []))
    values: list[object] = []
    for key, raw in (meta or {}).items():
        normalized = re.sub(r"[^a-z0-9]+", "", str(key).casefold())
        if (
            str(key) in source_keys
            or normalized in {"fonts", "font", "sources", "source"}
            or str(key).startswith("Font ·")
        ):
            values.extend(raw if isinstance(raw, list) else ([raw] if raw else []))
    out = []
    for value in values:
        text = str(value or "").strip().strip("[]")
        if "|" in text:
            out.append(text.rsplit("|", 1)[1].strip())
    return list(dict.fromkeys(out))
