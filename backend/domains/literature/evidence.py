"""Resolve study evidence against a candidate or a pinned notebook revision."""

from typing import Any


EVIDENCE_FIELDS = {
    "design": "Evidence Design",
    "population": "Evidence Population",
    "intervention": "Evidence Intervention",
    "comparison": "Evidence Comparison",
    "sample": "Evidence Sample",
    "outcome": "Evidence Outcome",
}


def contains_quote(text: str, excerpt: str) -> bool:
    normalized = " ".join(excerpt.split())
    return bool(normalized) and normalized in " ".join(text.split())


CUSTOM_FIELD_PREFIX = "Evidence Custom "


def configured_fields(configuration: dict[str, Any]) -> dict[str, str]:
    """Return saved custom study fields, keyed by immutable identifiers."""
    columns = configuration.get("evidence_columns")
    if not isinstance(columns, list):
        return {}
    return {
        column["id"]: column["label"]
        for column in columns
        if isinstance(column, dict)
        and isinstance(column.get("id"), str)
        and column["id"].startswith("custom_")
        and isinstance(column.get("label"), str)
    }


def cell_property(field: str) -> str:
    return EVIDENCE_FIELDS.get(field, CUSTOM_FIELD_PREFIX + field)
