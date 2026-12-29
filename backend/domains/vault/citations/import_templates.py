"""Resolve table-local defaults once per resource import batch."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from backend.domains.vault.citations.export_contracts import Metadata, ReferenceProperty, ReferenceTable
from backend.domains.vault.schemas.pages import PageSaveRequest
from backend.services.csl_type_resolver import resolve_zotero_type
from backend.services.reference_field_names import reference_field_name
from backend.services.resource_kind import resource_kind
from backend.utils.metadata_io import read_vault_text

if TYPE_CHECKING:
    from backend.domains.vault.citations.io_api import ReferencesIoDependencies


def _keys(prop: ReferenceProperty) -> list[str]:
    return [k for k in (prop.get("name"), prop.get("id"), *(prop.get("aliases") or [])) if k]


def is_kind(prop: ReferenceProperty) -> bool:
    return any(reference_field_name(k) == "Item Type" for k in _keys(prop))


class ImportTemplates:
    def __init__(self, table: ReferenceTable, deps: ReferencesIoDependencies, catalog: list[str]):
        self.table = table
        self.deps = deps
        self.catalog = catalog
        self.kind_keys = next((_keys(p) for p in table.get("properties", []) if p.get("name") and is_kind(p)), ["Item Type"])
        self.index: dict[str, str] | None = None
        self.loaded: dict[str, tuple[Metadata, str]] = {}

    def _kind(self, data: Metadata) -> str:
        value = next((data[k] for k in (*self.kind_keys, "Item Type", "itemType") if data.get(k)), "")
        return resolve_zotero_type(value) or str(value)

    def _index(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for page in self.deps.page_snapshot():
            data = getattr(page, "metadata", None) or {}
            if not data.get("is_template") or getattr(page, "resolved_table_id", None) != self.table["id"]:
                continue
            page_id = str(getattr(page, "id", ""))
            kind = self._kind(data)
            if kind:
                result.setdefault(kind, page_id)
            if data.get("is_default_template"):
                result.setdefault("", page_id)
        return result

    def _load(self, kind: str) -> tuple[Metadata, str] | None:
        if self.index is None:
            self.index = self._index()
        key = kind if kind in self.index else ""
        page_id = self.index.get(key)
        if not page_id:
            return None
        if page_id not in self.loaded:
            path = self.deps.find_page(page_id)
            if not path:
                return None
            root = self.deps.active_vault_path()
            raw = read_vault_text(path, root=Path(root) if root else None)
            self.loaded[page_id] = self.deps.parse_frontmatter(raw, path)
        data, body = self.loaded[page_id]
        if not data.get("is_template") or (data.get("database_table_id") or data.get("table_id")) != self.table["id"]:
            return None
        if (key and self._kind(data) != key) or (not key and not data.get("is_default_template")):
            return None
        return data, body

    def apply(self, request: PageSaveRequest) -> PageSaveRequest:
        data = request.metadata
        kind = self.deps.normalize_item_type(resource_kind(data), self.catalog)
        data.pop("Item Type", None)
        data[self.kind_keys[0]] = kind
        template = self._load(resolve_zotero_type(kind) or kind)
        if template:
            defaults, body = template
            for prop in self.table.get("properties", []):
                name = prop.get("name", "")
                keys = _keys(prop)
                if not name or prop.get("type") == "title" or is_kind(prop):
                    continue
                canonical = reference_field_name(name)
                if canonical == "Citation Key" or canonical in data or any(k in data for k in keys):
                    continue
                key = next((k for k in keys if k in defaults), None)
                if key:
                    data[name] = defaults[key]
            if "icon" in defaults:
                data.setdefault("icon", defaults["icon"])
            if "cover" in defaults and "cover" not in data:
                data["cover"] = defaults["cover"]
                if "cover_manual" in defaults:
                    data["cover_manual"] = defaults["cover_manual"]
            request.content = "\n\n".join(filter(None, (body, request.content)))
        return request
