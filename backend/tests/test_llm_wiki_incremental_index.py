"""Publication remains successful when some Brain files live only in the cloud."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from backend.domains.llm_wiki.index_rendering import dimension_keys
from backend.platform.files.availability import MetadataUnavailable
from backend.services import llm_wiki_index_jobs as jobs
from backend.services import llm_wiki_indices as indexes
from backend.services import llm_wiki_storage as storage


def test_publish_applies_readable_delta_and_retries_only_the_blocked_note(monkeypatch, tmp_path: Path) -> None:
    prop = {"id": "category", "name": "Category", "type": "select"}
    pages = []
    for identifier, resource, group in [
        ("updated", "book", "New"), ("cloud", "book", "New"),
        ("unrelated", "another-book", "New"), ("different", "another-book", "Separate"),
    ]:
        path = tmp_path / f"{identifier}.md"
        path.write_text(f"fresh content from {identifier}")
        pages.append(SimpleNamespace(id=identifier, title=identifier, path=path, metadata={
            "id": identifier, "note_type": "lectura", "Category": group,
            "llm_wiki_resource_id": resource, "llm_wiki_source_table_id": "sources",
        }))

    monkeypatch.setattr(indexes, "_brain_pages", lambda _id: pages)
    monkeypatch.setattr(indexes, "_table", lambda _id: {"properties": [prop]})
    monkeypatch.setattr(indexes.llm_wiki_legacy_ports, "local_data_path", lambda: tmp_path)
    monkeypatch.setattr(storage, "local_root", lambda: tmp_path / "llm_wiki")
    monkeypatch.setattr(storage, "index_page_metadata", lambda page: page.metadata)
    monkeypatch.setattr(indexes, "search_vector", lambda _: [1.0])
    monkeypatch.setattr("backend.agent.vault_tools.clear_wiki_search_cache", lambda _: None)
    monkeypatch.setattr(indexes, "_resolve_page_title", lambda _: "")
    monkeypatch.setattr(indexes, "append_log", Mock(side_effect=MetadataUnavailable()))
    monkeypatch.setattr(indexes, "rebuild_indexes", Mock(side_effect=AssertionError("full rebuild")))

    saved = {}
    def upsert(_brain, title, role, key, content, *_args, **_kwargs):
        saved[key] = (role, content)
        return {"id": key, "title": title}

    blocked = True
    file_reads = []
    def read(path):
        file_reads.append(path.stem)
        if path.stem == "cloud" and blocked:
            raise MetadataUnavailable(path=path)
        assert path.stem in {"updated", "cloud"}
        return {}, path.read_text()

    def records():
        return {entry["id"]: entry for entry in indexes.load_search_cache("brain")}

    monkeypatch.setattr(indexes, "_upsert_managed_page", upsert)
    monkeypatch.setattr(indexes, "_read_page", read)
    baseline = [
        {"id": identifier, "title": identifier, "excerpt": "old searchable text"}
        for identifier in ("updated", "cloud", "unrelated", "different")
    ]
    indexes.upsert_search_records("brain", baseline, replace_snapshot=True)
    (tmp_path / "llm_wiki" / "search-brain.json").write_text(json.dumps({"notes": baseline}))
    config = {"ui_locale": "ca", "index_field_ids": ["category"]}
    report = {
        "index_changed_ids": ["updated", "cloud"], "index_resource_ids": ["updated", "cloud"],
        "index_prior_groups": {"category": sorted(dimension_keys({"Category": "Old"}, prop))},
    }

    first = jobs.index_publication("brain", config, "sources", "book", "Book", report)
    assert first["pending_notes"] == 1
    assert first["resource_indexes"] == 1
    assert file_reads == ["cloud", "updated"]
    assert records()["cloud"]["excerpt"] == "old searchable text"
    assert records()["unrelated"]["excerpt"] == "old searchable text"
    assert records()["updated"]["excerpt"] == "fresh content from updated"
    assert indexes.search_index_status("brain")["stale"] is True
    assert {row["id"] for row in indexes.search_index_candidates("brain", "searchable")} == {
        "cloud", "unrelated", "different",
    }
    assert "[[updated|updated]]" in saved["resource:sources:book"][1]
    assert "[[unrelated|unrelated]]" not in saved["resource:sources:book"][1]
    assert len([key for key in saved if key.startswith("dimension:")]) == 1
    dimension = next(content for role, content in saved.values() if role == "dimension-index")
    assert "[[unrelated|unrelated]]" in dimension
    assert [line.split()[0] for line in dimension.splitlines() if "[[" in line] == ["1.", "2.", "3."]
    assert saved["resource:sources:book"][1].startswith("1. [[")
    assert str(report["warnings"]).startswith("['Les notes s’han publicat.")

    blocked = False
    file_reads.clear()
    result = jobs.retry_pending_indexes("brain", config)
    assert result is not None and result["pending_notes"] == 0
    assert file_reads == ["cloud"]
    assert records()["cloud"]["excerpt"] == "fresh content from cloud"
    assert jobs.retry_pending_indexes("brain", config) is None
    indexes.upsert_search_records("brain", [records()["updated"], records()["cloud"]], replace_snapshot=True)
    assert {r["id"] for r in indexes.search_index_candidates("brain", "fresh")} == {"updated", "cloud"}
    assert indexes.search_index_status("brain")["record_count"] == 2


def test_target_cloud_index_does_not_block_search_or_other_indexes(monkeypatch, tmp_path: Path) -> None:
    resource = "cloudbook"
    path = tmp_path / "changed.md"
    path.write_text("available")
    note = {"id": "note", "path": path, "title": "Changed", "metadata": {
        "note_type": "lectura", "llm_wiki_resource_id": resource, "llm_wiki_source_table_id": "sources",
    }}
    monkeypatch.setattr(indexes, "_brain_pages", lambda _: [note])
    monkeypatch.setattr(indexes, "_table", lambda _: {})
    monkeypatch.setattr(storage, "local_root", lambda: tmp_path)
    monkeypatch.setattr(storage, "index_page_metadata", lambda p: p["metadata"])
    monkeypatch.setattr(indexes, "_read_page", lambda _: ({}, "available"))
    apply = Mock(return_value=1)
    monkeypatch.setattr(jobs.llm_wiki_search_index, "apply_search_delta", apply)
    calls = []
    def save(_brain, _title, role, key, _content, *_args, **_kwargs):
        calls.append(role)
        if role == "resource-index":
            raise MetadataUnavailable()
        return {"id": key, "title": key}
    monkeypatch.setattr(indexes, "_upsert_managed_page", save)
    report = jobs.refresh_published_resource("brain", {}, "sources", resource, {"index_changed_ids": ["note"]})
    assert report["pending_notes"] == 0 and report["pending_indexes"] == 1
    assert apply.call_count == 1 and calls == ["resource-index", "general-index"]
    queue = json.loads((tmp_path / "index-pending.json").read_text())
    assert len(queue) == 1


def test_publication_does_not_wait_for_busy_global_maintenance(monkeypatch, tmp_path: Path) -> None:
    from threading import Event, Thread

    monkeypatch.setattr(storage, "local_root", lambda: tmp_path)
    refresh = Mock(side_effect=AssertionError("maintenance owns the index lock"))
    monkeypatch.setattr(jobs, "_refresh_index_scope", refresh)
    locked, release = Event(), Event()

    def hold():
        with indexes._INDEX_LOCK:
            locked.set()
            release.wait(5)

    thread = Thread(target=hold)
    thread.start()
    try:
        assert locked.wait(2)
        report = jobs.refresh_published_resource("brain", {}, "sources", "book", {"index_changed_ids": ["new"]})
        assert report["pending_notes"] == 1
        assert report["pending_indexes"] == 1
        refresh.assert_not_called()
        assert next(iter(json.loads((tmp_path / "index-pending.json").read_text()).values()))["changed"] == ["new"]
    finally:
        release.set()
        thread.join(timeout=5)


def test_later_publication_cannot_be_acknowledged_by_old_retry(monkeypatch, tmp_path: Path) -> None:
    from threading import Event, Thread

    monkeypatch.setattr(storage, "local_root", lambda: tmp_path)
    started, release = Event(), Event()
    def apply(_config, _entry, *, allow_cloud):
        assert not allow_cloud
        started.set()
        assert release.wait(5)
        return {"pending_indexes": 0}, set()

    monkeypatch.setattr(jobs, "_refresh_index_scope", apply)
    first = Thread(target=jobs.refresh_published_resource, args=(
        "brain", {}, "sources", "book", {"index_changed_ids": ["old"]},
    ))
    first.start()
    try:
        assert started.wait(2)
        report = jobs.refresh_published_resource("brain", {}, "sources", "book", {"index_changed_ids": ["new"]})
        assert report["pending_notes"] == 2
    finally:
        release.set()
        first.join(timeout=5)
    assert not first.is_alive()
    assert next(iter(json.loads((tmp_path / "index-pending.json").read_text()).values()))["changed"] == ["new", "old"]


def test_general_index_numbers_each_sorted_list_independently(monkeypatch):
    save = Mock()
    monkeypatch.setattr(indexes, "_upsert_managed_page", save)
    indexes._rebuild_general_index(
        "brain", [{"id": "b", "title": "B"}, {"id": "a", "title": "A"}],
        [{"id": "c", "title": "Category"}], {"ui_locale": "ca"},
    )
    assert save.call_args.args[4].splitlines() == [
        "## Field indexes", "", "1. [[c|Category]]", "",
        "## Processed resources", "", "1. [[a|A]]", "2. [[b|B]]",
    ]


def test_system_pages_survive_stale_catalogue_and_language_change(monkeypatch, tmp_path):
    import pytest
    import yaml

    ports = indexes.llm_wiki_legacy_ports
    monkeypatch.setattr(indexes, "_brain_pages", lambda _: [])
    monkeypatch.setattr(indexes, "_table", lambda _: {})
    monkeypatch.setattr(storage, "synced_root", lambda: tmp_path / "states")
    monkeypatch.setattr(storage, "_page_cache_path", lambda: None)
    monkeypatch.setattr(ports, "resolve_table_folder", lambda _: tmp_path)
    monkeypatch.setattr(ports, "register_page", lambda _: None)
    monkeypatch.setattr(ports, "unique_filepath", lambda folder, title, ext: folder / f"{title}-{len(list(folder.glob('*.md')))}{ext}")

    def save(path, metadata, body):
        path.write_text("---\n" + yaml.safe_dump(metadata) + "---\n" + body)

    def parse(raw, path):
        _, header, body = raw.split("---", 2)
        return yaml.safe_load(header), body.lstrip()

    monkeypatch.setattr(ports, "parse_frontmatter", parse)
    monkeypatch.setattr(ports, "save_page", save)
    manual = tmp_path / "Brain log.md"
    save(manual, {"id": "manual", "table_id": "brain", "title": "Brain log"}, "Private")
    original = manual.read_bytes()
    first = indexes.ensure_system_pages("brain", {"ui_locale": "en"})
    log = next(p for p in tmp_path.glob("*.md") if first["log"] in p.read_text())
    log.write_text(log.read_text().replace("_The log is empty._", "Existing entry"))
    general = next(p for p in tmp_path.glob("*.md") if first["general-index"] in p.read_text())
    general.write_text(general.read_text().replace("_There are no resource or field indexes yet._", "[[resource]]"))
    second = indexes.ensure_system_pages("brain", {"ui_locale": "ca"})
    assert first == second
    assert len(list(tmp_path.glob("*.md"))) == 4
    assert "Existing entry" in log.read_text()
    assert manual.read_bytes() == original
    assert "[[resource]]" in general.read_text()
    assert "Registre del Cervell" in log.read_text()
    storage.page_state_path(first["log"]).unlink()
    with pytest.raises(MetadataUnavailable):
        indexes.ensure_system_pages("brain", {})
    assert len(list(tmp_path.glob("*.md"))) == 4
