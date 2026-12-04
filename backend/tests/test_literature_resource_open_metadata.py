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
