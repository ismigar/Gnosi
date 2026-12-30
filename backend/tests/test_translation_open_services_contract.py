"""Row/page behavioral tests with real request validation and fake providers."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException
from pydantic import ValidationError

from backend.domains.vault.registry.state import RegistryData
from backend.domains.vault.translation import page_service, row_service
from backend.tests.translation_open_fixtures import page_fixture, row_fixture


@pytest.mark.parametrize("kind", ["row", "page"])
def test_translation_inherits_appearance_on_create_and_update(tmp_path: Path, kind: str) -> None:
    appearance: RegistryData = {"icon": "🌳", "cover": "/assets/tree.jpg", "cover_manual": False}
    if kind == "row":
        row_deps, fixture = row_fixture(tmp_path)
    else:
        page_deps, fixture = page_fixture(tmp_path)
    fixture.metadata.update(appearance)
    fixture.metadata["private_note"] = "Source only"
    fixture.existing["es"] = SimpleNamespace(id="child")
    if kind == "row":
        asyncio.run(row_service.translate_row(
            "origin", ["es", "fr"], translate_fn=fixture.text,
            detect_fn=lambda _text: "ca", deepl_api_key="synthetic-key",
            background_tasks=BackgroundTasks(), dependencies=row_deps,
        ))
    else:
        asyncio.run(page_service.translate_page(BackgroundTasks(), {
            "page_id": "origin", "target_languages": ["es", "fr"],
        }, page_deps))
    for request in (fixture.creates[0], fixture.patches[0][1]):
        assert request.metadata is not None
        assert {key: request.metadata.get(str(key)) for key in appearance} == appearance
        assert "private_note" not in request.metadata


def test_row_keeps_open_source_and_duplicate_target_behavior(tmp_path: Path) -> None:
    deps, fixture = row_fixture(tmp_path)
    opaque = fixture.metadata[19]
    raw_id: list[object] = ["id", 42]
    fixture.new_id = raw_id
    result = asyncio.run(row_service.translate_row(
        "origin", [None, 7, " ", "CA", " ES ", "es"], translate_fn=fixture.text,
        detect_fn=lambda _text: "unexpected", deepl_api_key="synthetic-key",
        background_tasks=BackgroundTasks(), dependencies=deps,
    ))
    assert set(result) == {"item_id", "source_lang", "created", "updated", "skipped"}
    assert result["source_lang"] == "ca" and result["updated"] == []
    assert result["skipped"] == [{"lang": "ca", "reason": "same as source"}]
    created = result["created"]
    assert isinstance(created, list) and len(created) == 2
    assert created[0]["id"] is raw_id
    assert len(fixture.creates) == 2  # Lookup is not augmented with new children.
    assert fixture.metadata[19] is opaque and fixture.metadata["title"] == "Original"
    assert fixture.creates[0].metadata["language"] == "ES"
    assert fixture.creates[0].content == "Body-es"
    assert ("record", "origin", "es", str(raw_id)) in fixture.trace


def test_row_reuses_opaque_existing_id_and_preserves_request_validation(tmp_path: Path) -> None:
    deps, fixture = row_fixture(tmp_path)
    raw_id: list[object] = ["opaque"]
    fixture.existing["es"] = SimpleNamespace(id=raw_id)
    disposition, record = asyncio.run(row_service._persist_translation(
        item_id="origin", target_language="es", title="Title", body="   ",
        metadata={"extra": {8: "nested"}}, providers={"fake"}, existing=fixture.existing["es"],
        background_tasks=BackgroundTasks(), dependencies=deps,
    ))
    assert disposition == "updated" and record["id"] is raw_id
    assert fixture.patches[0][0] == str(raw_id) and fixture.patches[0][1].content is None
    assert fixture.trace == [
        ("materialize", fixture.path, f"translate-patch/{raw_id}"),
        ("patch", str(raw_id)), ("record", "origin", "es", str(raw_id)),
    ]
    with pytest.raises(ValidationError):
        asyncio.run(row_service._persist_translation(
            item_id="origin", target_language="es", title="Title", body="Body",
            metadata={8: "top-level invalid HTTP key"}, providers=set(), existing=None,
            background_tasks=BackgroundTasks(), dependencies=deps,
        ))
    assert fixture.creates == []


def test_merge_preserves_snapshot_identity_and_precedence(tmp_path: Path) -> None:
    deps, fixture = row_fixture(tmp_path)
    snapshot_es = object()
    recovered_fr = object()
    fixture.existing["es"] = snapshot_es
    fixture.recovered.update({"es": object(), "fr": recovered_fr})
    fixture.known.update({"es": "ignored", "de": "de-child", "it": "missing"})
    deps = replace(deps, find_page=lambda child: None if child == "missing" else fixture.path)
    result = asyncio.run(row_service._merge_known_translations("origin", ["es", "fr"], tmp_path, deps))
    assert result is fixture.existing and result["es"] is snapshot_es and result["fr"] is recovered_fr
    page = result["de"]
    assert isinstance(page, SimpleNamespace) and page.id == "de-child"
    assert "it" not in result and ("forget", "origin", "it") in fixture.trace


def test_row_property_reread_keeps_list_length_hint_and_callback_order(tmp_path: Path) -> None:
    deps, fixture = row_fixture(tmp_path)
    events: list[str] = []
    props: list[object] = [{"name": "title", "type": "title", "translatable": True}]

    class Properties:
        def __iter__(self) -> Iterator[object]:
            events.append("iter")
            return iter(props)

        def __len__(self) -> int:
            events.append("len")
            return len(props)

    class Table(dict[object, object]):
        reads = 0

        def get(self, key: object, default: object = None) -> object:
            if key == "properties":
                self.reads += 1
                events.append(f"get-{self.reads}")
                return Properties()
            return super().get(key, default)

    fixture.table = Table(id="table", translation_enabled=True)
    asyncio.run(row_service.translate_row(
        "origin", ["es"], translate_fn=fixture.text, detect_fn=lambda _text: "ca",
        deepl_api_key="", background_tasks=BackgroundTasks(), dependencies=deps,
    ))
    assert events == ["get-1", "len", "iter", "get-2", "len", "iter", "len"]


def test_source_status_preserves_persist_before_key_resolution(tmp_path: Path) -> None:
    deps, fixture = row_fixture(tmp_path)
    prop: RegistryData = {8: object(), "id": "status"}
    events: list[str] = []

    def key(_metadata: RegistryData, received: RegistryData) -> str:
        assert received is prop
        events.append("key")
        return "status"

    def write(*_args: object) -> bool:
        events.append("write")
        return False

    deps = replace(deps, status_effect=lambda *_args: (prop, "Done", True),
                   persist_status_options=lambda *_args: events.append("persist"),
                   effect_write_key=key,
                   write_metadata_key=write)
    asyncio.run(row_service._apply_source_status("origin", fixture.path, fixture.metadata, fixture.table, "table", deps))
    assert events == ["persist", "key", "write"]


def test_page_providers_positional_arity_and_existing_raw_id(tmp_path: Path) -> None:
    deps, fixture = page_fixture(tmp_path)
    fixture.existing["es"] = SimpleNamespace(id=42)
    result = asyncio.run(page_service.translate_page(BackgroundTasks(), {
        "page_id": 7, "target_languages": ["ca", "ES", "fr", "fr", None],
    }, deps))
    assert result["page_id"] == "7" and result["status"] == "ok"
    assert result["updated"] == [{"id": 42, "lang": "es", "providers": ["synthetic"], "title": "Original-es"}]
    assert len(fixture.creates) == 2 and fixture.patches[0][0] == "42"
    assert fixture.patches[0][1].content == "Body-es"
    assert ("title", "Original", "ca", "es", "synthetic-key") in fixture.trace
    assert ("markdown", "Body", "ca", "es", "synthetic-key") in fixture.trace
    assert fixture.metadata["title"] == "Original"


@pytest.mark.parametrize("payload,detail", [
    ({"page_id": "", "target_languages": 7}, "page_id is required"),
    ({"page_id": "x", "target_languages": 7, "button_action": "bad"}, "target_languages must be a non-empty list"),
    ({"page_id": "x", "target_languages": ["es"], "button_action": "bad"}, "Unsupported button_action: bad"),
])
def test_page_validation_order(payload: dict[str, object], detail: str) -> None:
    with pytest.raises(HTTPException) as error:
        page_service._validated_payload(payload)
    assert error.value.status_code == 400 and error.value.detail == detail


def test_page_provider_failure_skips_only_failed_language(tmp_path: Path) -> None:
    deps, fixture = page_fixture(tmp_path)

    def title(text: str, src: str, tgt: str, /, *, deepl_api_key: str) -> tuple[str, str]:
        if tgt == "es":
            raise ValueError("synthetic failure")
        return fixture.title(text, src, tgt, deepl_api_key=deepl_api_key)

    deps = replace(deps, load_translators=lambda: (fixture.markdown, title, lambda _text: "ca"))
    result = asyncio.run(page_service.translate_page(BackgroundTasks(), {"page_id": "origin", "target_languages": ["es", "fr"]}, deps))
    assert result["skipped"] == [{"lang": "es", "reason": "translate failed: synthetic failure"}]
    assert len(fixture.creates) == 1 and fixture.creates[0].metadata["translation_lang"] == "fr"


def test_page_dictionary_lookup_value_still_uses_attribute_only(tmp_path: Path) -> None:
    deps, fixture = page_fixture(tmp_path)
    fixture.existing["es"] = {"id": "not-an-attribute"}
    asyncio.run(page_service.translate_page(BackgroundTasks(), {"page_id": "origin", "target_languages": ["es"]}, deps))
    assert len(fixture.creates) == 1 and fixture.patches == []


def test_translation_reads_cloud_metadata_outside_event_loop(tmp_path: Path) -> None:
    row, row_data = row_fixture(tmp_path)
    page, page_data = page_fixture(tmp_path)

    def parse(raw: str, path: Path) -> tuple[RegistryData, str]:
        # A cold cloud sidecar cannot be synchronously leased on a running loop.
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        return row.parse_frontmatter(raw, path)

    def table_by_id(table_id: str | None) -> RegistryData | None:
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        return row.table_by_id(table_id)

    asyncio.run(row_service.translate_row(
        "origin", ["en"], translate_fn=row_data.text, detect_fn=lambda _: "ca",
        deepl_api_key="", background_tasks=BackgroundTasks(),
        dependencies=replace(row, parse_frontmatter=parse, table_by_id=table_by_id),
    ))
    asyncio.run(page_service.translate_page(
        BackgroundTasks(), {"page_id": "origin", "target_languages": ["en"]},
        replace(page, parse_frontmatter=parse),
    ))
    assert row_data.creates[0].content == page_data.creates[0].content == "Body-en"


def test_retranslation_uses_patch_service_with_existing_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.api import vault_routes
    from backend.services.agent_execution_models import ExecutionScope
    from backend.services.agent_execution_scope import execution_scope
    from backend.domains.vault.pages import patch_service, preview_routes
    from backend.domains.vault.schemas.pages import PagePatchRequest
    from backend.domains.vault.translation import lifecycle

    calls: list[tuple[str, str | None]] = []

    async def patch(
        page_id: str, request: PagePatchRequest, tasks: BackgroundTasks,
        user_id: str | None, dependencies: patch_service.PatchPageDependencies,
    ) -> dict[str, object]:
        assert dependencies is preview_routes._PATCH_PAGE_DEPENDENCIES
        assert user_id == "author"
        calls.append((page_id, request.content))
        return {"id": page_id}

    assert vault_routes.patch_page is preview_routes.patch_page
    monkeypatch.setattr(patch_service, "patch_page", patch)
    deps, fixture = row_fixture(tmp_path)
    fixture.existing["en"] = SimpleNamespace(id="child")
    scope = ExecutionScope(user_id="author", workspace_id="workspace", vault_path=str(tmp_path), role="editor")
    with execution_scope(scope):
        result = asyncio.run(row_service.translate_row(
            "origin", ["en"], translate_fn=fixture.text, detect_fn=lambda _: "ca",
            deepl_api_key="", background_tasks=BackgroundTasks(),
            dependencies=replace(deps, patch_page=lifecycle._ROW_TRANSLATION_DEPENDENCIES.patch_page),
        ))
    assert result["skipped"] == []
    assert calls == [("child", "Body-en")]
    assert not fixture.creates
