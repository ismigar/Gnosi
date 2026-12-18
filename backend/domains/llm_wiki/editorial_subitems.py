"""Project an editorial relation to the vault's native subitem hierarchy."""
from __future__ import annotations

from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.records import RecordReader, is_record
from backend.utils.open_values import iterable_values

EDITORIAL_PARENT = "llm_wiki_editorial_parent_id"


def single_target(value: object) -> str:
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    if not isinstance(value, str):
        return ""
    return value.strip().strip("[]").rsplit("|", 1)[-1].strip()


def can_move_editorial_child(old: RecordReader, target: str) -> bool:
    current = str(old.get("parent_id") or "")
    generated = str(old.get(EDITORIAL_PARENT) or "")
    # Preserve pre-existing manual hierarchies. Recognize an identical parent
    # without converting a different manual parent into a managed decision.
    return (not current and not generated) or current == target or current == generated


def project_parent(metadata: PageMetadata, old: RecordReader, target: str, child: str) -> None:
    if target == child or not can_move_editorial_child(old, target):
        return
    if target:
        if old.get("parent_id") == target and not old.get(EDITORIAL_PARENT):
            return  # The same manual parent is already in place; do not claim it.
        metadata["parent_id"] = target
        metadata[EDITORIAL_PARENT] = target
    elif old.get(EDITORIAL_PARENT) and str(old.get("parent_id") or "") == old.get(EDITORIAL_PARENT):
        metadata["parent_id"] = None
        metadata[EDITORIAL_PARENT] = ""


def enable_subitems_in_registry(registry: PageMetadata, table_id: str, *, force: bool = False) -> bool:
    table = next((t for t in iterable_values(registry.get("tables") or []) if is_record(t)
                  and t.get("id") == table_id), None)
    if table is None or (table.get("llm_wiki_subitems_initialized") is True and not force):
        return False
    eligible = [v for v in iterable_values(registry.get("views") or [])
                if is_record(v) and v.get("table_id") == table_id]
    # Imported vaults can store the actual main table view as an embedded
    # view. The explicit main/default marker, not presentation, owns settings.
    main = next((v for v in eligible if v.get("is_main") is True), None)
    if main is None:
        main = next((v for v in eligible if v.get("is_default") is True or v.get("id") == "default"), None)
    if main is None:
        return False  # The table's normal view initializer may not have run yet.
    main["enableSubitems"] = True
    table["llm_wiki_subitems_initialized"] = True
    return True
