"""Tests for persistent local disk caching of LLM Wiki page sidecars."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest

from backend.services import llm_wiki_page_cache, llm_wiki_storage


def test_page_state_disk_cache_survives_cold_restart_without_rereading(
    tmp_path: Path, monkeypatch
) -> None:
    local_dir = tmp_path / "local"
    synced_dir = tmp_path / "vault" / ".gnosi" / "llm_wiki"
    pages_dir = synced_dir / "pages"
    pages_dir.mkdir(parents=True)
    sidecar = pages_dir / "note-1.json"
    sidecar.write_text(
        json.dumps({"version": 1, "page_id": "note-1", "metadata": {"llm_wiki_resource_id": "book-1"}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: local_dir)
    monkeypatch.setattr(llm_wiki_storage, "synced_root", lambda: synced_dir)
    llm_wiki_storage._PAGE_STATE_CACHE.clear()  # noqa: SLF001
    llm_wiki_page_cache.reset_state()

    reads: list[Path] = []
    real_read_json = llm_wiki_storage._read_json  # noqa: SLF001

    def counting_read(path: Path) -> object:
        reads.append(path)
        return real_read_json(path)

    monkeypatch.setattr(llm_wiki_storage, "_read_json", counting_read)

    # First read populates RAM cache and marks disk cache dirty.
    first = llm_wiki_storage.load_page_state("note-1")
    assert first == {"llm_wiki_resource_id": "book-1"}
    assert reads == [sidecar]

    llm_wiki_storage.flush_page_state_cache()
    assert (local_dir / llm_wiki_page_cache.CACHE_FILENAME).exists()

    # Simulate an app restart: clear in-memory caches and verify 0 sidecar reads.
    llm_wiki_storage._PAGE_STATE_CACHE.clear()  # noqa: SLF001
    llm_wiki_page_cache.reset_state()
    reads.clear()

    second = llm_wiki_storage.load_page_state("note-1")
    assert second == {"llm_wiki_resource_id": "book-1"}
    assert reads == []

    # Mutating the sidecar invalidates the cached signature and triggers a fresh read.
    sidecar.write_text(
        json.dumps({"version": 1, "page_id": "note-1", "metadata": {"llm_wiki_resource_id": "book-2"}}),
        encoding="utf-8",
    )
    stat = sidecar.stat()
    os.utime(sidecar, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))

    third = llm_wiki_storage.load_page_state("note-1")
    assert third == {"llm_wiki_resource_id": "book-2"}
    assert reads == [sidecar]


def test_page_state_disk_cache_ignores_corrupt_file(tmp_path: Path, monkeypatch) -> None:
    local_dir = tmp_path / "local"
    local_dir.mkdir(parents=True)
    (local_dir / llm_wiki_page_cache.CACHE_FILENAME).write_text("{corrupt", encoding="utf-8")

    synced_dir = tmp_path / "vault" / ".gnosi" / "llm_wiki"
    pages_dir = synced_dir / "pages"
    pages_dir.mkdir(parents=True)
    sidecar = pages_dir / "note-2.json"
    sidecar.write_text(
        json.dumps({"version": 1, "page_id": "note-2", "metadata": {"llm_wiki_resource_id": "book-9"}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: local_dir)
    monkeypatch.setattr(llm_wiki_storage, "synced_root", lambda: synced_dir)
    llm_wiki_storage._PAGE_STATE_CACHE.clear()  # noqa: SLF001
    llm_wiki_page_cache.reset_state()

    assert llm_wiki_storage.load_page_state("note-2") == {"llm_wiki_resource_id": "book-9"}


def test_managed_writes_flush_once_after_batch_and_drop_rolled_back_state(tmp_path, monkeypatch):
    local_dir = tmp_path / "local"
    synced_dir = tmp_path / "synced"
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: local_dir)
    monkeypatch.setattr(llm_wiki_storage, "synced_root", lambda: synced_dir)
    cache = local_dir / llm_wiki_page_cache.CACHE_FILENAME
    flushes = []
    flush = llm_wiki_page_cache.flush

    def record_flush(path, source, **kwargs):
        flushes.append(path)
        flush(path, source, **kwargs)

    monkeypatch.setattr(llm_wiki_page_cache, "flush", record_flush)

    with llm_wiki_storage.batch_page_state_cache():
        for page_id in ("one", "two"):
            path = tmp_path / f"{page_id}.md"
            with llm_wiki_storage.managed_markdown_write(path, {"id": page_id, "llm_wiki_source": page_id}):
                path.write_text(page_id)
        with pytest.raises(OSError):
            with llm_wiki_storage.managed_markdown_write(tmp_path / "aborted.md",
                                                         {"id": "aborted", "llm_wiki_source": "aborted"}):
                raise OSError("Markdown write failed")
        assert not cache.exists()

    assert flushes == [cache]
    entries = json.loads(cache.read_text())["entries"]
    assert set(entries) == {str(synced_dir / "pages" / f"{page_id}.json") for page_id in ("one", "two")}
    assert not (synced_dir / "pages" / "aborted.json").exists()


def test_concurrent_managed_writes_keep_both_entries_on_disk(tmp_path, monkeypatch):
    local_dir = tmp_path / "local"
    synced_dir = tmp_path / "synced"
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: local_dir)
    monkeypatch.setattr(llm_wiki_storage, "synced_root", lambda: synced_dir)
    first_cache_write = Event()
    release_first_write = Event()
    second_flush = Event()
    second_cache_write = Event()
    write_cache = llm_wiki_page_cache.safe_write_json
    flush = llm_wiki_page_cache.flush

    def pause_first_write(path, payload, **kwargs):
        if len(payload["entries"]) == 1:
            first_cache_write.set()
            assert release_first_write.wait(5)
            write_cache(path, payload, **kwargs)
        else:
            write_cache(path, payload, **kwargs)
            second_cache_write.set()

    def observe_flush(path, snapshot, **kwargs):
        if (tmp_path / "second.md").exists():
            second_flush.set()
        flush(path, snapshot, **kwargs)

    def write_page(page_id):
        path = tmp_path / f"{page_id}.md"
        with llm_wiki_storage.managed_markdown_write(path, {"id": page_id, "llm_wiki_source": page_id}):
            path.write_text(page_id)

    monkeypatch.setattr(llm_wiki_page_cache, "safe_write_json", pause_first_write)
    monkeypatch.setattr(llm_wiki_page_cache, "flush", observe_flush)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(write_page, "first")
        try:
            assert first_cache_write.wait(5)
            second = executor.submit(write_page, "second")
            assert second_flush.wait(5)
            # An unordered writer can publish its newer snapshot while the first waits.
            assert not second_cache_write.wait(0.5)
        finally:
            release_first_write.set()
        first.result(timeout=5)
        second.result(timeout=5)

    cache = local_dir / llm_wiki_page_cache.CACHE_FILENAME
    assert set(json.loads(cache.read_text())["entries"]) == {
        str(synced_dir / "pages" / f"{page_id}.json") for page_id in ("first", "second")
    }
