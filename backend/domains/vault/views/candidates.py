"""Conservative server prefilter for vault views. The client evaluates the full tree."""
from __future__ import annotations

import re
import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.domains.vault.schemas.pages import PageInfo, TablePagesSnapshot
from backend.domains.vault.views.filters import meta_value_for_field


class ViewPredicate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=1, max_length=160)
    operator: Literal["equals", "contains", "not_equals", "not_contains", "is_empty", "is_not_empty"]
    value: str = Field(max_length=512)


class ViewCandidateQuery(BaseModel):
    """All clauses must match, with at least one alternative per clause."""

    model_config = ConfigDict(extra="forbid")
    clauses: list[Annotated[list[ViewPredicate], Field(min_length=1, max_length=8)]] = Field(
        min_length=1, max_length=8,
    )


class TableCandidateQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clauses: list[Annotated[list[ViewPredicate], Field(min_length=1, max_length=8)]] = Field(max_length=8)


class TableCandidates(TablePagesSnapshot):
    templates: list[PageInfo]


class ViewCandidates(BaseModel):
    pages: list[PageInfo]
    total: int


def _normalize(value: str) -> str:
    return re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", value.lower()))


def _possible(page: PageInfo, rule: ViewPredicate, *, standalone: bool = False) -> bool:
    raw = page.title if rule.field == "title" else meta_value_for_field(page.metadata, rule.field)
    if standalone and rule.field != "title":
        # Standalone renderers use exact metadata keys, then top-level page
        # properties. Ancestor membership is evaluated by the client.
        raw = page.metadata.get(rule.field)
        if raw is None and rule.field in PageInfo.model_fields:
            return True
        if page.metadata.get("llm_wiki_section_field") == rule.field:
            return True
    # Keep complex values for the client (structured authors, periods, numeric coercion).
    values = raw if isinstance(raw, list) else [raw]
    if any(item is not None and not isinstance(item, str) for item in values):
        return True
    texts = [item for item in values if isinstance(item, str) and item]
    if any(re.match(r"^-?\d{4,}-\d{2}-\d{2}.*/", item) for item in texts):
        return True
    if rule.operator == "is_empty":
        return not texts
    if rule.operator == "is_not_empty":
        return bool(texts)
    target = _normalize(rule.value)
    if not target:
        return True
    if rule.operator in ("equals", "not_equals"):
        match = any(_normalize(text) == target for text in texts)
    else:
        match = any(target in _normalize(text) for text in texts)
    return not match if rule.operator.startswith("not_") else match


def candidates(pages: list[PageInfo], query: ViewCandidateQuery) -> ViewCandidates:
    selected = []
    total = 0
    for page in pages:
        if page.metadata.get("is_template"):
            selected.append(page)
            continue
        total += 1
        if all(any(_possible(page, rule) for rule in clause) for clause in query.clauses):
            selected.append(page)
    return ViewCandidates(pages=selected, total=total)

def table_candidates(table_id: str, raw: list[PageInfo], visible: list[PageInfo], query: TableCandidateQuery) -> TableCandidates:
    """Filter only after canonical visibility, deduplication and enrichment."""
    return TableCandidates(
        table_id=table_id, raw_count=len(raw), visible_count=len(visible),
        templates=[page for page in raw if page.metadata.get("is_template")],
        pages=[page for page in visible if all(
            any(_possible(page, rule, standalone=True) for rule in clause) for clause in query.clauses
        )],
    )
