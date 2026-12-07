"""Literature keys need only read-only named fields, never a mutable JSON shape."""

from __future__ import annotations

from pathlib import Path
from types import MappingProxyType

import pytest

from backend.domains.vault.registry.records import RecordReader
from backend.domains.vault.registry.state import RegistryData
from backend.services import literature_import_service as literature


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [({"DOI": "https://doi.org/10.1000/synthetic"}, "doi:10.1000/synthetic"),
     ({"PMID": 123}, "pmid:123"), ({"PMCID": "pmc123"}, "pmcid:PMC123"),
     ({"arXiv": "2101.00001v3"}, "arxiv:2101.00001"),
     ({"ISBN": "invalid; 9780306406157"}, "isbn13:9780306406157"),
     ({"Title": "Synthetic", "Any": 2026, "Authors": "Riu, Ada; Sol, Pau"},
      "tay:synthetic|2026|riu"), ({}, "")],
)
def test_resource_keys_accept_open_and_readonly_records(
    metadata: RegistryData, expected: str
) -> None:
    marker = object()
    metadata[None] = marker
    before = dict(metadata)
    assert literature._resource_key(metadata) == expected
    readonly: MappingProxyType[object, object] = MappingProxyType(metadata)
    assert literature._resource_key(readonly) == expected
    assert metadata == before and metadata[None] is marker


def test_resource_key_accepts_string_key_projection() -> None:
    projection: dict[str, str] = {"DOI": "10.1000/synthetic"}
    reader: RecordReader = projection
    assert literature._resource_key(reader) == "doi:10.1000/synthetic"


def test_resource_key_preserves_repeated_get_and_priority() -> None:
    calls: list[str] = []

    class ReadOnly:
        def get(self, key: str, /) -> object:
            calls.append(key)
            assert key == "DOI"
            return "10.1000/first" if len(calls) == 1 else "10.1000/second"

    assert literature._resource_key(ReadOnly()) == "doi:10.1000/second"
    assert calls == ["DOI", "DOI"]


def test_resource_key_keeps_native_reader_exception_identity() -> None:
    failure = RuntimeError("synthetic read failure")

    class ReadOnly:
        def get(self, key: str, /) -> object:
            raise failure

    with pytest.raises(RuntimeError) as caught:
        literature._resource_key(ReadOnly())
    assert caught.value is failure


def test_existing_resource_lookup_preserves_metadata_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from backend.api import vault_routes

    source = tmp_path / "synthetic.md"
    source.write_text("synthetic", encoding="utf-8")
    opaque = object()
    metadata: RegistryData = {
        7: opaque, "id": "resource", "title": "Synthetic", "DOI": "10.1000/synthetic"
    }

    def parse(raw: str, path: Path) -> tuple[RegistryData, str]:
        assert raw == "synthetic" and path == source
        return metadata, ""

    monkeypatch.setattr(vault_routes, "_resolve_table_folder_from_metadata", lambda _md: tmp_path)
    monkeypatch.setattr(vault_routes, "parse_frontmatter", parse)
    existing = literature._existing_resources("table")
    assert existing["doi:10.1000/synthetic"]["metadata"] is metadata
    assert metadata[7] is opaque


def test_existing_resources_caches_unchanged_files_and_invalidates_on_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.api import vault_routes
    from backend.services.workspace_service import WorkspaceContext

    source = tmp_path / "cached.md"
    source.write_text("v1", encoding="utf-8")
    calls = 0

    def parse(raw: str, path: Path) -> tuple[RegistryData, str]:
        nonlocal calls
        calls += 1
        doi = "10.1000/v1" if raw == "v1" else "10.1000/v2"
        return {"id": f"res-{calls}", "title": raw, "DOI": doi}, ""

    monkeypatch.setattr(vault_routes, "_resolve_table_folder_from_metadata", lambda _md: tmp_path)
    monkeypatch.setattr(vault_routes, "parse_frontmatter", parse)

    first = literature._existing_resources("table")
    second = literature._existing_resources("table")
    assert calls == 1
    assert "doi:10.1000/v1" in first and "doi:10.1000/v1" in second

    source.write_text("v2-updated", encoding="utf-8")
    third = literature._existing_resources("table")
    assert calls == 2
    assert "doi:10.1000/v2" in third
    assert "doi:10.1000/v1" not in third

    source.unlink()
    fourth = literature._existing_resources("table")
    assert fourth == {}

    # Empty work lists short-circuit without touching the Resources table.
    monkeypatch.setattr(
        vault_routes,
        "get_reference_table_id",
        lambda: (_ for _ in ()).throw(AssertionError("should not be called for empty works")),
    )
    context = WorkspaceContext("workspace", "tester", "editor", tmp_path, ["read"])
    assert literature.mark_resource_membership([], context) == []


def test_mark_resource_membership_skips_unavailable_cloud_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.api import vault_routes
    from backend.services.workspace_service import WorkspaceContext
    from backend.utils.metadata_io import MetadataUnavailable

    readable = tmp_path / "readable.md"
    readable.write_text("ok", encoding="utf-8")
    unavailable = tmp_path / "cloud_placeholder.md"
    unavailable.write_text("placeholder", encoding="utf-8")

    def fake_read(path: Path, encoding: str = "utf-8") -> str:
        if path == unavailable:
            raise MetadataUnavailable("Cloud storage cannot read the file right now.")
        return path.read_text(encoding=encoding)

    def parse(_raw: str, _path: Path) -> tuple[RegistryData, str]:
        return {"id": "res-ok", "title": "Readable", "DOI": "10.1000/ok"}, ""

    monkeypatch.setattr(literature, "read_vault_text", fake_read)
    monkeypatch.setattr(vault_routes, "_resolve_table_folder_from_metadata", lambda _md: tmp_path)
    monkeypatch.setattr(vault_routes, "parse_frontmatter", parse)
    monkeypatch.setattr(vault_routes, "get_reference_table_id", lambda: "table")

    # Strict mode (used by import_works) still propagates MetadataUnavailable.
    with pytest.raises(MetadataUnavailable):
        literature._existing_resources("table")

    # Best-effort membership annotation skips the unavailable file and still annotates readable ones.
    context = WorkspaceContext("workspace", "tester", "editor", tmp_path, ["read"])
    annotated = literature.mark_resource_membership(
        [
            {"id": "w1", "title": "Readable", "identifiers": {"doi": "10.1000/ok", "isbn13": [], "provider": {}}},
            {"id": "w2", "title": "Other", "identifiers": {"doi": "10.1000/other", "isbn13": [], "provider": {}}},
        ],
        context,
    )
    assert annotated[0]["in_resources"] is True
    assert annotated[0]["resource_id"] == "res-ok"
    assert annotated[1]["in_resources"] is False



def test_browsing_cloud_resources_uses_current_index_without_hydrating_or_weakening_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.api import vault_routes
    from backend.domains.vault.pages import index_service
    from backend.services.workspace_service import WorkspaceContext
    from backend.utils.metadata_io import MetadataUnavailable

    folder = tmp_path / "Resources"
    folder.mkdir()
    sources = {i: folder / f"resource-{i}.md" for i in range(120)}
    for path in sources.values():
        path.write_text("synthetic data", encoding="utf-8")
    reads: list[Path] = []
    index_requests: list[Path] = []

    def no_cloud_read(path: Path, *, encoding: str) -> str:
        reads.append(path)
        raise MetadataUnavailable("Cloud storage cannot read the file right now.")

    def existing_index(vault: Path) -> list[index_service.PageCacheEntry]:
        index_requests.append(vault)
        rows: list[index_service.PageCacheEntry] = []
        for i, path in sources.items():
            info = path.stat()
            rows.append({
                "path": str(path), "id": f"resource-{i}",
                "mtime_ns": info.st_mtime_ns - (1 if i == 1 else 0), "size": info.st_size,
                "metadata": {"id": f"resource-{i}", "title": "Fixture", "DOI": f"10.1000/cloud-{i}"},
                "_cloud_pending": i == 2,
            })
        return rows

    monkeypatch.setattr(literature, "get_primary_vault_path", lambda: tmp_path)
    monkeypatch.setattr(literature, "is_native_vault_file", lambda *_, **_options: True)
    monkeypatch.setattr(literature, "read_vault_text", no_cloud_read)
    monkeypatch.setattr(vault_routes, "_resolve_table_folder_from_metadata", lambda _: folder)
    monkeypatch.setattr(vault_routes, "get_reference_table_id", lambda: "table")
    monkeypatch.setattr(index_service, "get_available_page_entries", existing_index)
    context = WorkspaceContext("workspace", "tester", "editor", tmp_path, ["read"])
    works = [
        {"id": f"work-{i}", "title": "Fixture", "identifiers": {"doi": f"10.1000/cloud-{i}"}}
        for i in range(4)
    ]

    annotated = literature.mark_resource_membership(works, context)
    assert [row["resource_id"] for row in annotated] == ["resource-0", None, None, "resource-3"]
    assert [row["in_resources"] for row in annotated] == [True, False, False, True]
    assert index_requests == [tmp_path]
    assert reads == []

    # The result annotation must not poison the strict import's fresh-read cache.
    with pytest.raises(MetadataUnavailable):
        literature._existing_resources("table")
    assert len(reads) == 1


def test_import_waits_for_cloud_metadata_off_loop_and_serializes_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from fastapi import BackgroundTasks

    from backend.api import vault_routes
    from backend.services.context_vars import active_vault_path
    from backend.services.literature_models import canonical_work
    from backend.services.workspace_service import WorkspaceContext
    from backend.utils import metadata_io

    folder = tmp_path / "resources"
    folder.mkdir()
    stored = folder / "test.md"
    writes = 0

    def read(path: Path, *, encoding: str) -> str:
        # The real native provider cannot wait for this read on the ASGI loop.
        assert not metadata_io._on_event_loop()
        assert active_vault_path.get() == tmp_path
        return path.read_text(encoding=encoding)

    async def save(_request, _tasks, _context):
        nonlocal writes
        writes += 1
        await asyncio.sleep(0.05)
        stored.write_text("test", encoding="utf-8")
        return {"id": "resource-one", "title": "Synthetic resource"}

    monkeypatch.setattr(literature, "get_primary_vault_path", lambda: tmp_path)
    monkeypatch.setattr(literature, "read_vault_text", read)
    monkeypatch.setattr(vault_routes, "_resolve_table_folder_from_metadata", lambda _metadata: folder)
    monkeypatch.setattr(vault_routes, "get_reference_table_id", lambda: "table")
    monkeypatch.setattr(vault_routes, "ensure_reference_table_schema", lambda _table: 0)
    monkeypatch.setattr(vault_routes, "create_page", save)
    monkeypatch.setattr(vault_routes, "parse_frontmatter", lambda _raw, _path: (
        {"DOI": "10.1000/cloud", "id": "resource-one", "title": "Synthetic resource"}, "",
    ))
    monkeypatch.setattr(literature, "work_to_resources", lambda _work: {})
    work = canonical_work(
        "crossref", "synthetic", title="Synthetic resource", identifiers={"doi": "10.1000/cloud"},
    )
    context = WorkspaceContext("workspace", "tester", "editor", tmp_path, ["read"])

    async def run():
        return await asyncio.gather(*(
            literature.import_works([work], BackgroundTasks(), context) for _ in range(2)
        ))

    responses = asyncio.run(run())
    assert writes == 1
    assert sorted(result["imported_count"] for result in responses) == [0, 1]
    assert all(result["resource_ids"] == ["resource-one"] for result in responses)
