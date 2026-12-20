"""Tests for confirmation-gated bulk_apply_template agent tool."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from backend.agent import action_confirmations, gnosi_tools
from backend.domains.agent import gnosi_support, gnosi_template_actions
from backend.domains.agent.gnosi_support import ActionConflictError
from backend.domains.agent.write_intent import _explicit_brain_write_tool_names
from backend.services.gnosi_ai_contributions import core_gnosi_registrations


def test_bulk_apply_template_is_registered_as_confirmed_non_destructive_vault_tool():
    assert "bulk_apply_template" in action_confirmations.ALLOWED_CONFIRMATION_ACTIONS
    assert any(tool.name == "bulk_apply_template" for tool in gnosi_tools.CONFIRMED_WRITE_TOOLS)

    registrations = {
        descriptor.id: descriptor
        for descriptor, _handler in core_gnosi_registrations()
    }
    descriptor = registrations["core.gnosi.bulk-apply-template"]
    assert descriptor.confirmation.value == "always"
    assert descriptor.metadata.get("domain") == "vault"
    assert descriptor.metadata.get("prepares_confirmation") is True
    effect_values = {effect.value for effect in descriptor.effects}
    assert effect_values == {"local_write", "bulk_write"}


def test_bulk_apply_template_write_intent_is_fail_closed():
    assert _explicit_brain_write_tool_names(
        "Totes les notes de tipús índex aplica'ls-hi la plantilla Nota índex"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "Apply the template Nota índex to all index notes"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "Now apply the template Nota índex to all index notes"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "Notes de tipus índex. Aplica'ls-hi la plantilla Nota índex"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "Només aplica la plantilla Nota índex a les notes de tipus índex"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "Nota: aplica la plantilla Nota índex"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "Main table: apply template Nota índex"
    ) == {"bulk_apply_template"}
    assert _explicit_brain_write_tool_names(
        "No apliquis la plantilla Nota índex"
    ) == set()
    assert _explicit_brain_write_tool_names(
        "Com puc aplicar la plantilla Nota índex?"
    ) == set()


def _write_md(path: Path, metadata: dict[str, Any], body: str = "") -> None:
    lines = ["---"]
    for key, value in metadata.items():
        if isinstance(value, bool):
            lines.append(f"{key}: {'true' if value else 'false'}")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append(body)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _parse_simple_md(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_text(encoding="utf-8")
    _, fm, body = raw.split("---", 2)
    meta: dict[str, Any] = {}
    for line in fm.strip().splitlines():
        key, _, value = line.partition(":")
        val = value.strip()
        if val == "true":
            meta[key.strip()] = True
        elif val == "false":
            meta[key.strip()] = False
        else:
            meta[key.strip()] = val
    return meta, body.lstrip("\n")


def test_prepare_and_execute_bulk_apply_template_by_filter(tmp_path: Path, monkeypatch):
    from backend.services.context_vars import active_vault_path

    # isolated_request_vault resets the request context after each test.
    active_vault_path.set(tmp_path)
    tpl = tmp_path / "Nota índex.md"
    row1 = tmp_path / "Índex Filosofia.md"
    row2 = tmp_path / "Índex Història.md"
    other = tmp_path / "Nota normal.md"
    other_table = tmp_path / "Altra taula.md"

    _write_md(
        tpl,
        {"id": "tpl-1", "title": "Nota índex", "table_id": "brain", "is_template": True},
        "# Plantilla índex",
    )
    _write_md(
        row1,
        {"id": "row-1", "title": "Índex Filosofia", "table_id": "brain", "tipus_de_nota": "Nota índex"},
        "antic 1",
    )
    _write_md(
        row2,
        {"id": "row-2", "title": "Índex Història", "table_id": "brain", "tipus_de_nota": "Nota índex"},
        "antic 2",
    )
    _write_md(
        other,
        {"id": "row-3", "title": "Nota normal", "table_id": "brain", "tipus_de_nota": "Nota permanent"},
        "normal",
    )
    _write_md(
        other_table,
        {"id": "row-4", "title": "Altra taula", "table_id": "other", "tipus_de_nota": "Nota índex"},
        "altra",
    )

    pages = [tpl, row1, row2, other, other_table]
    by_id = {"tpl-1": tpl, "row-1": row1, "row-2": row2, "row-3": other, "row-4": other_table}
    captured: dict[str, Any] = {}

    monkeypatch.setattr(gnosi_template_actions, "_page_files", lambda: pages)
    monkeypatch.setattr(gnosi_template_actions, "_parse", _parse_simple_md)
    monkeypatch.setattr(gnosi_template_actions, "_resolve_page", lambda ident: by_id.get(ident))
    monkeypatch.setattr(
        gnosi_template_actions,
        "_table",
        lambda name: (
            {
                "id": "brain",
                "name": "Cervell digital",
                "properties": [{"id": "tipus_de_nota", "name": "Tipus de nota"}],
            }
            if str(name).casefold() in {"brain", "cervell digital"}
            else None
        ),
    )

    def fake_confirmation(action: str, arguments: dict[str, Any], details: dict[str, Any]) -> str:
        captured["action"] = action
        captured["arguments"] = arguments
        captured["details"] = details
        return json.dumps({"type": "confirmation_required", "action": action, "details": details})

    monkeypatch.setattr(gnosi_template_actions, "_confirmation", fake_confirmation)

    raw_result = gnosi_tools.bulk_apply_template.invoke(
        {
            "template_id_or_title": "Nota índex",
            "table_id_or_name": "Cervell digital",
            "filter_field": "Tipus de nota",
            "filter_value": "Nota índex",
        }
    )
    assert json.loads(raw_result)["action"] == "bulk_apply_template"
    assert captured["details"]["count"] == 2
    assert captured["details"]["template"] == "Nota índex"
    assert captured["details"]["table"] == "Cervell digital"
    assert [p["id"] for p in captured["arguments"]["pages"]] == ["row-1", "row-2"]

    called_route: dict[str, Any] = {}

    async def fake_route(payload: Any) -> dict[str, Any]:
        data = payload.model_dump(exclude_unset=True) if hasattr(payload, "model_dump") else dict(payload)
        called_route.update(data)
        return {
            "updated": len(data["page_ids"]),
            "updated_ids": list(data["page_ids"]),
            "skipped": [],
            "conflicts": [],
            "errors": [],
        }

    from backend.domains.vault.citations import lookup_routes

    monkeypatch.setattr(lookup_routes, "bulk_apply_template", fake_route)

    exec_result = asyncio.run(
        gnosi_tools.execute_confirmed_action(
            "bulk_apply_template",
            captured["arguments"],
            workspace_id="personal",
        )
    )
    assert exec_result["status"] == "completed"
    assert exec_result["updated_count"] == 2
    assert called_route.pop("expected_etags") == {
        key: gnosi_template_actions._snapshot(by_id[key])[1] for key in ("tpl-1", "row-1", "row-2")
    }
    assert called_route == {"template_id": "tpl-1", "page_ids": ["row-1", "row-2"]}

    # Optimistic concurrency: mutating a target row after confirmation must fail closed.
    row1.write_text(row1.read_text(encoding="utf-8") + "mutated", encoding="utf-8")
    with pytest.raises(ActionConflictError):
        asyncio.run(
            gnosi_tools.execute_confirmed_action(
                "bulk_apply_template",
                captured["arguments"],
                workspace_id="personal",
            )
        )


def test_prepare_bulk_apply_template_rejects_template_target(tmp_path: Path, monkeypatch):
    tpl = tmp_path / "Nota índex.md"
    _write_md(
        tpl,
        {"id": "tpl-1", "title": "Nota índex", "table_id": "brain", "is_template": True},
        "# Plantilla",
    )
    monkeypatch.setattr(gnosi_template_actions, "_page_files", lambda: [tpl])
    monkeypatch.setattr(gnosi_template_actions, "_parse", _parse_simple_md)
    monkeypatch.setattr(gnosi_template_actions, "_resolve_page", lambda ident: tpl if ident == "tpl-1" else None)
    monkeypatch.setattr(gnosi_template_actions, "_table", lambda _name: {"id": "brain", "name": "Cervell digital"})

    result = json.loads(
        gnosi_tools.bulk_apply_template.invoke(
            {
                "template_id_or_title": "Nota índex",
                "page_ids_or_titles": ["tpl-1"],
            }
        )
    )
    assert "cannot be overwritten" in result["error"]
    assert gnosi_support._file_revision(tpl)


def test_index_first_filtering_does_not_read_unrelated_cloud_files(tmp_path: Path, monkeypatch):
    from types import SimpleNamespace

    tpl = tmp_path / "Nota índex.md"
    matched = tmp_path / "Índex A.md"
    unmatched = tmp_path / "Cloud Only Unrelated.md"
    _write_md(
        tpl,
        {"id": "tpl-1", "title": "Nota índex", "table_id": "brain", "is_template": True},
        "# Plantilla",
    )
    _write_md(
        matched,
        {"id": "row-1", "title": "Índex A", "table_id": "brain", "tipus_de_nota": "Nota índex"},
        "body",
    )
    _write_md(
        unmatched,
        {"id": "row-2", "title": "Cloud Only Unrelated", "table_id": "brain", "tipus_de_nota": "Permanent"},
        "should never be opened",
    )

    indexed = [
        SimpleNamespace(
            id="tpl-1",
            title="Nota índex",
            path=str(tpl),
            metadata={"id": "tpl-1", "title": "Nota índex", "table_id": "brain", "is_template": True},
        ),
        SimpleNamespace(
            id="row-1",
            title="Índex A",
            path=str(matched),
            metadata={"id": "row-1", "title": "Índex A", "table_id": "brain", "tipus_de_nota": "Nota índex"},
        ),
        SimpleNamespace(
            id="row-2",
            title="Cloud Only Unrelated",
            path=str(unmatched),
            metadata={"id": "row-2", "title": "Cloud Only Unrelated", "table_id": "brain", "tipus_de_nota": "Permanent"},
        ),
    ]
    monkeypatch.setattr(gnosi_template_actions, "_indexed_table_pages", lambda _tid: indexed)
    monkeypatch.setattr(
        gnosi_template_actions,
        "_page_files",
        lambda: (_ for _ in ()).throw(AssertionError("should not scan all vault files")),
    )
    monkeypatch.setattr(
        gnosi_template_actions,
        "_table",
        lambda _name: {
            "id": "brain",
            "name": "Cervell digital",
            "properties": [{"id": "tipus_de_nota", "name": "Tipus de nota"}],
        },
    )
    touched: list[Path] = []
    real_rev = gnosi_template_actions._snapshot

    def tracking_rev(path: Path):
        touched.append(path)
        return real_rev(path)

    monkeypatch.setattr(gnosi_template_actions, "_snapshot", tracking_rev)
    monkeypatch.setattr(
        gnosi_template_actions,
        "_confirmation",
        lambda action, arguments, details: json.dumps({"action": action, "details": details}),
    )

    raw = gnosi_tools.bulk_apply_template.invoke(
        {
            "template_id_or_title": "Nota índex",
            "table_id_or_name": "Cervell digital",
            "filter_field": "Tipus de nota",
            "filter_value": "Nota índex",
        }
    )
    assert json.loads(raw)["details"]["count"] == 1
    assert unmatched not in touched
    assert matched in touched and tpl in touched


def test_execute_bulk_apply_template_runs_off_event_loop_and_materializes_on_demand(
    tmp_path: Path, monkeypatch
):
    tpl = tmp_path / "Nota índex.md"
    row1 = tmp_path / "Índex 1.md"
    _write_md(
        tpl,
        {"id": "tpl-1", "title": "Nota índex", "table_id": "brain", "is_template": True},
        "# Plantilla",
    )
    _write_md(
        row1,
        {"id": "row-1", "title": "Índex 1", "table_id": "brain", "tipus_de_nota": "Nota índex"},
        "body",
    )

    by_id = {"tpl-1": tpl, "row-1": row1}
    monkeypatch.setattr(gnosi_template_actions, "_resolve_page", lambda ident: by_id.get(ident))
    monkeypatch.setattr(gnosi_template_actions, "_parse", _parse_simple_md)

    materialized: list[Path] = []

    async def fake_materialize(paths: Any, *, concurrency: int = 4) -> None:
        assert concurrency <= 8
        materialized.extend(list(paths))

    monkeypatch.setattr(gnosi_template_actions, "materialize_vault_paths", fake_materialize)

    # Assert revision checks never execute on the running asyncio event loop.
    real_require = gnosi_template_actions._verified_snapshot

    def assert_off_loop_require(path: Path, expected: str, target: str):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        return real_require(path, expected, target)

    monkeypatch.setattr(gnosi_template_actions, "_verified_snapshot", assert_off_loop_require)

    async def fake_route(payload: Any) -> dict[str, Any]:
        return {
            "updated": 1,
            "updated_ids": ["row-1"],
            "skipped": [],
            "conflicts": [],
            "errors": [],
        }

    from backend.domains.vault.citations import lookup_routes

    monkeypatch.setattr(lookup_routes, "bulk_apply_template", fake_route)

    result = asyncio.run(
        gnosi_tools.execute_confirmed_action(
            "bulk_apply_template",
            {
                "template_id": "tpl-1",
                "template_revision": gnosi_template_actions._snapshot(tpl)[1],
                "table_id": "brain",
                "pages": [{"id": "row-1", "revision": gnosi_template_actions._snapshot(row1)[1]}],
            },
            workspace_id="personal",
        )
    )
    assert result["status"] == "completed"
    assert materialized == [tpl, row1]


def test_materialize_vault_paths_deduplicates_bounds_concurrency_and_closes_leases(
    tmp_path: Path, monkeypatch
):
    files = [tmp_path / f"note-{i}.md" for i in range(12)]
    for f in files:
        f.write_text("hello", encoding="utf-8")
    missing = tmp_path / "does-not-exist.md"

    active = 0
    max_active = 0
    seen: list[Path] = []
    closed: list[Path] = []

    class _FakeLease:
        def __init__(self, target: Path) -> None:
            self._target = target

        def __enter__(self) -> "_FakeLease":
            return self

        def __exit__(self, *exc: object) -> None:
            closed.append(self._target)

    async def fake_snapshot(target: Path, *, root: Path | None = None) -> _FakeLease:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        seen.append(target)
        await asyncio.sleep(0.01)
        active -= 1
        return _FakeLease(target)

    monkeypatch.setattr(gnosi_support, "vault_file_snapshot_async", fake_snapshot)
    monkeypatch.setattr(gnosi_support, "_vault", lambda: tmp_path)

    asyncio.run(gnosi_support.materialize_vault_paths([*files, *files[:3], missing], concurrency=20))

    assert len(seen) == 12
    assert missing not in seen
    assert max_active <= 8
    assert len(closed) == 12
