"""Confirmation preparation and execution for bulk template application."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.domains.agent.gnosi_support import (
    _confirmation,
    _file_revision,
    _json,
    _page_files,
    _parse,
    _require_file_revision,
    _resolve_page,
    _table,
)
from backend.utils.metadata_io import MetadataUnavailable

MAX_BULK_TEMPLATE_PAGES = 500
_PREVIEW_PAGE_LIMIT = 50


def _norm_key(value: Any) -> str:
    decomposed = unicodedata.normalize("NFKD", str(value or "").casefold())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def _table_id_of(metadata: Dict[str, Any]) -> str:
    return str(metadata.get("table_id") or metadata.get("database_table_id") or "").strip()


def _resolve_template(
    template_id_or_title: str,
    table_id: str = "",
) -> tuple[Optional[Path], Optional[Dict[str, Any]], Optional[str]]:
    needle = str(template_id_or_title or "").strip()
    if not needle:
        return None, None, "A template id or title is required."
    needle_cf = needle.casefold()
    needle_norm = _norm_key(needle)
    matches: list[tuple[Path, Dict[str, Any]]] = []
    for path in _page_files():
        try:
            metadata, _body = _parse(path)
        except MetadataUnavailable:
            raise
        except Exception:
            continue
        if metadata.get("is_template") is not True:
            continue
        row_table_id = _table_id_of(metadata)
        if table_id and row_table_id != table_id:
            continue
        page_id = str(metadata.get("id") or "").strip()
        title = str(metadata.get("title") or path.stem).strip()
        if (
            page_id.casefold() == needle_cf
            or title.casefold() == needle_cf
            or path.stem.casefold() == needle_cf
            or (needle_norm and _norm_key(title) == needle_norm)
        ):
            matches.append((path, metadata))
    if not matches:
        return None, None, f"Template not found: {needle}"
    if len(matches) > 1:
        return (
            None,
            None,
            f"Multiple templates match '{needle}'. Specify table_id_or_name to disambiguate.",
        )
    path, metadata = matches[0]
    if not _table_id_of(metadata):
        return None, None, f"Template '{needle}' does not belong to a table."
    return path, metadata, None


def _candidate_field_keys(table: Optional[Dict[str, Any]], filter_field: str) -> set[str]:
    target_norm = _norm_key(filter_field)
    keys = {target_norm}
    for prop in (table or {}).get("properties") or ():
        if not isinstance(prop, dict):
            continue
        prop_id = str(prop.get("id") or "")
        prop_name = str(prop.get("name") or "")
        aliases = [str(alias) for alias in (prop.get("aliases") or ()) if alias]
        candidates = [prop_id, prop_name, *aliases]
        if any(_norm_key(candidate) == target_norm for candidate in candidates if candidate):
            for candidate in candidates:
                if candidate:
                    keys.add(_norm_key(candidate))
    return {k for k in keys if k}


def _value_matches(actual: Any, expected_norm: str) -> bool:
    if actual is None:
        return False
    if isinstance(actual, list):
        return any(_value_matches(item, expected_norm) for item in actual)
    if isinstance(actual, dict):
        return any(
            _value_matches(actual.get(k), expected_norm)
            for k in ("label", "name", "title", "value", "id")
            if k in actual
        )
    return _norm_key(actual) == expected_norm


def _row_matches_filter(
    metadata: Dict[str, Any],
    field_keys: set[str],
    expected_norm: str,
) -> bool:
    for key, value in metadata.items():
        if _norm_key(key) in field_keys and _value_matches(value, expected_norm):
            return True
    return False


def _collect_explicit_targets(
    page_ids_or_titles: List[str],
    table_id: str,
) -> tuple[List[Dict[str, str]], Optional[str]]:
    targets: List[Dict[str, str]] = []
    seen: set[str] = set()
    for raw_identifier in page_ids_or_titles:
        identifier = str(raw_identifier or "").strip()
        if not identifier:
            continue
        path = _resolve_page(identifier)
        if not path:
            return [], f"Page not found: {identifier}"
        metadata, _body = _parse(path)
        if metadata.get("is_template") is True:
            return [], f"Target page is a template and cannot be overwritten: {identifier}"
        if _table_id_of(metadata) != table_id:
            return [], f"Page '{identifier}' does not belong to the template's table."
        page_id = str(metadata.get("id") or identifier)
        if page_id in seen:
            continue
        seen.add(page_id)
        targets.append(
            {
                "id": page_id,
                "title": str(metadata.get("title") or path.stem)[:500],
                "revision": _file_revision(path),
            }
        )
    return targets, None


def _collect_filtered_targets(
    table: Optional[Dict[str, Any]],
    table_id: str,
    filter_field: str,
    filter_value: str,
) -> List[Dict[str, str]]:
    field_keys = _candidate_field_keys(table, filter_field)
    expected_norm = _norm_key(filter_value)
    targets: List[Dict[str, str]] = []
    for path in _page_files():
        try:
            metadata, _body = _parse(path)
        except MetadataUnavailable:
            raise
        except Exception:
            continue
        if metadata.get("is_template") is True or _table_id_of(metadata) != table_id:
            continue
        if not _row_matches_filter(metadata, field_keys, expected_norm):
            continue
        page_id = str(metadata.get("id") or "").strip()
        if not page_id:
            continue
        targets.append(
            {
                "id": page_id,
                "title": str(metadata.get("title") or path.stem)[:500],
                "revision": _file_revision(path),
            }
        )
    return sorted(targets, key=lambda item: (item["title"].casefold(), item["id"]))


def prepare_bulk_apply_template(
    template_id_or_title: str,
    page_ids_or_titles: Optional[List[str]] = None,
    table_id_or_name: Optional[str] = None,
    filter_field: Optional[str] = None,
    filter_value: Optional[str] = None,
) -> str:
    """Prepare a confirmation preview for applying a table template to selected rows."""
    table_obj = _table(table_id_or_name) if table_id_or_name else None
    if table_id_or_name and not table_obj:
        return _json({"error": f"Table not found: {table_id_or_name}"})
    scoped_table_id = str(table_obj.get("id") or "") if table_obj else ""
    template_path, template_meta, template_error = _resolve_template(
        template_id_or_title, table_id=scoped_table_id
    )
    if template_error or not template_path or not template_meta:
        return _json({"error": template_error or "Template not found."})
    template_table_id = _table_id_of(template_meta)
    effective_table = table_obj or _table(template_table_id)
    table_label = str((effective_table or {}).get("name") or template_table_id)
    template_id = str(template_meta.get("id") or "").strip()
    template_title = str(template_meta.get("title") or template_path.stem)[:500]
    if not template_id:
        return _json({"error": f"Template '{template_title}' has no stable id."})

    if page_ids_or_titles:
        targets, target_error = _collect_explicit_targets(page_ids_or_titles, template_table_id)
        if target_error:
            return _json({"error": target_error})
    elif filter_field and filter_value is not None and str(filter_value).strip():
        targets = _collect_filtered_targets(
            effective_table, template_table_id, filter_field, str(filter_value)
        )
    else:
        return _json(
            {
                "error": (
                    "Provide either page_ids_or_titles or both filter_field and filter_value."
                )
            }
        )

    if not targets:
        return _json({"error": "No matching non-template pages found in that table."})
    if len(targets) > MAX_BULK_TEMPLATE_PAGES:
        return _json(
            {
                "error": (
                    f"Matched {len(targets)} pages, exceeding the limit of "
                    f"{MAX_BULK_TEMPLATE_PAGES} pages per confirmation."
                )
            }
        )

    return _confirmation(
        "bulk_apply_template",
        {
            "template_id": template_id,
            "template_title": template_title,
            "template_revision": _file_revision(template_path),
            "table_id": template_table_id,
            "pages": targets,
        },
        {
            "count": len(targets),
            "template": template_title,
            "table": table_label,
            "pages": [
                {"id": item["id"], "title": item["title"]}
                for item in targets[:_PREVIEW_PAGE_LIMIT]
            ],
        },
    )


async def execute_bulk_apply_template(
    arguments: dict[str, Any], workspace_id: str, background_tasks: Any
) -> dict[str, Any]:
    """Apply a confirmed template snapshot to verified target pages."""
    del workspace_id, background_tasks
    template_id = str(arguments.get("template_id") or "").strip()
    template_revision = str(arguments.get("template_revision") or "").strip()
    table_id = str(arguments.get("table_id") or "").strip()
    pages = list(arguments.get("pages") or [])
    if not template_id or not table_id or not pages or len(pages) > MAX_BULK_TEMPLATE_PAGES:
        raise ValueError("The bulk template application arguments are invalid.")

    template_path = _resolve_page(template_id)
    if not template_path:
        raise ValueError(f"Template not found: {template_id}")
    _require_file_revision(template_path, template_revision, f"Template '{template_id}'")
    template_meta, _body = _parse(template_path)
    if template_meta.get("is_template") is not True or _table_id_of(template_meta) != table_id:
        raise ValueError("The template is no longer valid for this table.")

    page_ids: List[str] = []
    for entry in pages:
        if not isinstance(entry, dict):
            raise ValueError("Each target page entry must be an object.")
        page_id = str(entry.get("id") or "").strip()
        revision = str(entry.get("revision") or "").strip()
        if not page_id or not revision:
            raise ValueError("Each target page requires an id and revision.")
        path = _resolve_page(page_id)
        if not path:
            raise ValueError(f"Page not found: {page_id}")
        _require_file_revision(path, revision, f"Page '{page_id}'")
        metadata, _page_body = _parse(path)
        if metadata.get("is_template") is True or _table_id_of(metadata) != table_id:
            raise ValueError(f"Page '{page_id}' is no longer a valid row in this table.")
        page_ids.append(page_id)

    from backend.domains.vault.citations.lookup_routes import (
        BulkApplyTemplateRequest,
        bulk_apply_template as apply_template_route,
    )

    raw_result = await apply_template_route(
        BulkApplyTemplateRequest(template_id=template_id, page_ids=page_ids)
    )
    result: Dict[str, Any] = dict(raw_result)
    conflicts = list(result.get("conflicts") or [])
    errors = list(result.get("errors") or [])
    status = "partial" if (conflicts or errors) else "completed"
    return {
        "status": status,
        "template_id": template_id,
        "updated_count": int(result.get("updated") or 0),
        "skipped_count": len(list(result.get("skipped") or [])),
        "page_ids": list(result.get("updated_ids") or []),
        **({"conflicts": conflicts} if conflicts else {}),
        **({"errors": errors} if errors else {}),
    }
