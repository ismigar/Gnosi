"""Matching and reading registered bibliographic field names."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any
from unicodedata import normalize

from backend.services.reference_catalog import (
    REFERENCE_CREATOR_ROLES, REFERENCE_DATE_FIELDS, REFERENCE_FIELD_LABELS,
    REFERENCE_TEXT_FIELDS, REFERENCE_ZOTERO_FIELDS,
)


def _normalize_property_name(name: str) -> str:
    return "".join(char for char in normalize("NFD", name.lower()) if char.isalnum())


_CITATION_KEY_NAMES = frozenset(
    _normalize_property_name(name) for name in ["Citation Key", *REFERENCE_FIELD_LABELS["Citation Key"]]
)


def is_citation_key_name(name: object) -> bool:
    return isinstance(name, str) and _normalize_property_name(name) in _CITATION_KEY_NAMES


def has_citation_key_alias(prop: Mapping[Any, Any]) -> bool:
    aliases = prop.get("aliases")
    return isinstance(aliases, (list, tuple)) and any(is_citation_key_name(alias) for alias in aliases)


def citation_key_property_name(table: Mapping[str, object] | Mapping[object, object] | None) -> str | None:
    properties = (table or {}).get("properties", []) or []
    if not isinstance(properties, Iterable):
        raise TypeError("Citation table properties must be iterable")
    aliased_name = None
    for prop in properties:
        if not isinstance(prop, Mapping):
            raise TypeError("Citation table properties must contain mappings")
        if is_citation_key_name(str(prop.get("name") or "")):
            name = prop.get("name")
            if not isinstance(name, str):
                raise TypeError("Citation Key property name must be a string")
            return name
        if aliased_name is None and has_citation_key_alias(prop):
            candidate = prop.get("name")
            if isinstance(candidate, str):
                aliased_name = candidate
    return aliased_name


def citation_key_value(metadata: Mapping[Any, Any], registered_name: str | None = None) -> Any:
    if registered_name and metadata.get(registered_name):
        return metadata[registered_name]
    if "Citation Key" in metadata:
        return metadata["Citation Key"]
    matches = [value for name, value in metadata.items() if is_citation_key_name(name)]
    return matches[0] if len(matches) == 1 else None


_FIELDS = set(REFERENCE_FIELD_LABELS) | set(REFERENCE_TEXT_FIELDS) | set(REFERENCE_DATE_FIELDS) | set(REFERENCE_CREATOR_ROLES)
_CANONICAL = {_normalize_property_name(field): field for field in _FIELDS}
_ALIASES: dict[str, set[str]] = {}
for _field in _FIELDS:
    for _alias in (
        *REFERENCE_FIELD_LABELS.get(_field, ()), *REFERENCE_ZOTERO_FIELDS.get(_field, ()),
        REFERENCE_TEXT_FIELDS.get(_field) if _field != "Institució" else None,
        REFERENCE_DATE_FIELDS.get(_field), REFERENCE_CREATOR_ROLES.get(_field),
    ):
        if _alias and not (_field == "Estat de publicació" and _normalize_property_name(_alias) == "status"):
            _ALIASES.setdefault(_normalize_property_name(_alias), set()).add(_field)


def reference_field_name(name: str) -> str | None:
    normalized = _normalize_property_name(name)
    matches = _ALIASES.get(normalized, set())
    return _CANONICAL.get(normalized) or (next(iter(matches)) if len(matches) == 1 else None)


def with_reference_field_names(metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Read equivalent field names for citation output without changing stored metadata."""
    result = dict(metadata)
    matching: dict[str, list[tuple[int, Any]]] = {}
    for name, value in metadata.items():
        if not isinstance(name, str):
            continue
        field = reference_field_name(name)
        if field and field not in metadata:
            rank = int(_normalize_property_name(name) == _normalize_property_name(field))
            matching.setdefault(field, []).append((rank, value))
    for field, candidates in matching.items():
        rank = max(score for score, _ in candidates)
        preferred = [value for score, value in candidates if score == rank]
        if len(preferred) == 1:
            result[field] = preferred[0]
    return result
