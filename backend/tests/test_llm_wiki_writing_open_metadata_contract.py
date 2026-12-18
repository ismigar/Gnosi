"""Synthetic persistence contracts for Wiki metadata and property records."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import pytest

from backend.domains.llm_wiki import writing
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.state import RegistryData
from backend.services import llm_wiki


@dataclass
class _Page:
    id: str
    path: Path
    metadata: PageMetadata


def _dependencies(root: Path) -> writing.WritingDependencies:
    return writing.WritingDependencies(
        get_pages_for_table=lambda table_id: [],
        get_unique_filepath=lambda folder, title, suffix: folder / f"{title}{suffix}",
        resolve_table_folder=lambda metadata: root,
        table_by_id=lambda table_id: {},
        parse_frontmatter=lambda content, path: ({}, "Body"),
        register_page_in_index=lambda path: None,
        save_page_md=lambda path, metadata, body: None,
        load_config=lambda: {},
        note_type_value=lambda kind, config, prop=None: "Reading",
        page_metadata=lambda page: page.metadata if isinstance(page, _Page) else {},
        merge_page_metadata=lambda metadata, page_id: metadata,
        prepare_managed_markdown=lambda metadata: metadata,
        base_note_metadata=llm_wiki._base_note_metadata,
        fonts_ids=llm_wiki._fonts_ids,
        page_path=lambda page: page.path if isinstance(page, _Page) else None,
        apply_dimensions=llm_wiki._apply_dimensions_to_metadata,
        effective_dimensions=llm_wiki._effective_dimensions,
        render_citations=lambda citations, title, page_id, table_id: "",
        replace_note_block=llm_wiki._replace_note_block,
        today=lambda: "2026-01-01",
        uuid_factory=lambda: "synthetic-created",
        generated_note_type="lectura",
    )


@pytest.mark.parametrize("status_type", ["status", "select"])
def test_generated_notes_start_as_drafts_and_keep_creation_on_reprocess(
    tmp_path: Path, status_type: str
) -> None:
    table: RegistryData = {"properties": [
        {"id": "state", "name": "Workflow", "type": status_type,
         "config": {"role": "status", "default_option": "Revisat"}},
        {"id": "created", "name": "Creation date", "type": "created_time"},
        {"id": "modified", "name": "Last modified", "type": "last_edited_time"},
    ]}
    saved: list[PageMetadata] = []
    path = tmp_path / "Reading.md"
    note = {"title": "Reading", "managed_key": "key", "body_md": "Evidence"}
    dependencies = replace(
        _dependencies(tmp_path),
        table_by_id=lambda table_id: table,
        save_page_md=lambda path, metadata, body: saved.append(dict(metadata)),
    )
    writing.apply_plan({"notes": [note]}, "source", "Source", "brain",
                       source_config={"assignment_field_ids": ["state"]}, source_dimensions={"state": "Acabada"},
                       dependencies=dependencies)
    original = saved[-1]
    assert original["Workflow"] == "Esborrany"
    assert original["Creation date"] == original["Last modified"]
    assert datetime.fromisoformat(str(original["Creation date"])).tzinfo is not None

    path.write_text("Existing note", encoding="utf-8")
    original["Workflow"] = "Revisat"
    original["Last modified"] = "2000-01-01T00:00:00+00:00"
    page = _Page("synthetic-created", path, original)
    dependencies = replace(
        dependencies,
        get_pages_for_table=lambda table_id: [page],
        parse_frontmatter=lambda content, path: (dict(original), "User text"),
    )
    result = writing.apply_plan({"notes": [note]}, "source", "Source", "brain",
                               source_config={"assignment_field_ids": ["state"]}, source_dimensions={"state": "Acabada"},
                               dependencies=dependencies)
    assert result["updated"] == ["Reading"] and not result["created"]
    assert saved[-1]["Workflow"] == "Revisat"
    assert saved[-1]["Creation date"] == original["Creation date"]
    assert saved[-1]["Last modified"] != original["Last modified"]


def test_update_keeps_open_metadata_identity_and_callback_order(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.md"
    path.write_text("Owned fixture", encoding="utf-8")
    key = object()
    value = object()
    old: PageMetadata = {key: value, 7: value, "id": "old-id"}
    incoming: PageMetadata = {"title": "Updated", "id": "new-id"}
    portable: PageMetadata = {11: value}
    page = _Page("page-id", path, old)
    events: list[str] = []

    def parse(content: str, file_path: Path) -> tuple[PageMetadata, str]:
        assert content == "Owned fixture" and file_path == path
        events.append("parse")
        return old, "Original body"

    def merge(metadata: PageMetadata, page_id: str) -> PageMetadata:
        assert metadata is old and page_id == "page-id"
        events.append("merge")
        return metadata

    def prepare(metadata: PageMetadata) -> PageMetadata:
        assert metadata is old and metadata["id"] == "new-id"
        assert metadata[key] is value and metadata[7] is value
        events.append("prepare")
        return portable

    def block(body: str, managed_key: str, managed_body: str) -> str:
        assert (body, managed_key, managed_body) == ("Original body", "key", "Managed body")
        events.append("block")
        return "Replaced body"

    def save(file_path: Path, metadata: PageMetadata, body: str) -> None:
        assert file_path == path and metadata is portable and body == "Replaced body"
        events.append("save")

    dependencies = replace(
        _dependencies(tmp_path),
        parse_frontmatter=parse,
        merge_page_metadata=merge,
        prepare_managed_markdown=prepare,
        replace_note_block=block,
        save_page_md=save,
        register_page_in_index=lambda path: events.append("index"),
    )
    assert writing._update_existing_page(page, incoming, "key", "Managed body", dependencies)
    assert events == ["parse", "merge", "prepare", "block", "save", "index"]
    assert old[key] is value and incoming == {"title": "Updated", "id": "new-id"}


def test_new_note_preserves_property_extensions_and_output_envelope(tmp_path: Path) -> None:
    key = object()
    value = object()
    prop: RegistryData = {"id": "note-type", "name": "Note type", key: value}
    saved: list[PageMetadata] = []

    def note_type(
        kind: str, config: dict[str, object], actual_prop: RegistryData | None = None
    ) -> str:
        assert actual_prop is not None and actual_prop is not prop
        assert actual_prop[key] is value
        return "Reading"

    def base(
        note: dict[str, object], title: str, page_id: str, position: int | None
    ) -> PageMetadata:
        return {key: value, 7: value}

    dependencies = replace(
        _dependencies(tmp_path),
        table_by_id=lambda table_id: {"properties": [prop]},
        note_type_value=lambda kind, config, prop=None: note_type(kind, config, prop),
        base_note_metadata=base,
        save_page_md=lambda path, metadata, body: saved.append(metadata),
    )
    result = writing.apply_plan(
        {"notes": [{"title": "Synthetic", "managed_key": "key"}]},
        "source",
        "Source",
        "brain",
        config={"brain_roles": {"note_type": "note-type"}},
        dependencies=dependencies,
    )
    assert result == {
        "created": ["Synthetic"], "created_ids": ["synthetic-created"], "updated": [],
        "index_changed_ids": ["synthetic-created"], "index_resource_ids": ["synthetic-created"], "index_prior_groups": {},
    }
    assert saved[0][key] is value and saved[0][7] is value
    assert saved[0]["Note type"] == "Reading"


def test_stale_note_retains_open_keys_original_body_and_prepare_before_save(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.md"
    path.write_text("Owned fixture", encoding="utf-8")
    value = object()
    metadata: PageMetadata = {
        "id": "page",
        "llm_wiki_key": "stale-key",
        "llm_wiki_resource_id": "source",
        7: value,
    }
    page = _Page("page", path, metadata)
    events: list[str] = []

    def prepare(actual: PageMetadata) -> PageMetadata:
        assert actual["llm_wiki_stale"] is True and actual[7] is value
        events.append("prepare")
        return actual

    def save(file_path: Path, actual: PageMetadata, body: str) -> None:
        assert file_path == path and actual is metadata and body == "Original body"
        events.append("save")

    dependencies = replace(
        _dependencies(tmp_path),
        get_pages_for_table=lambda table_id: [page],
        parse_frontmatter=lambda content, path: (metadata, "Original body"),
        prepare_managed_markdown=prepare,
        save_page_md=save,
        register_page_in_index=lambda path: events.append("index"),
    )
    assert writing.apply_plan(
        {"notes": []}, "source", "Source", "brain", dependencies=dependencies
    ) == {
        "created": [], "created_ids": [], "updated": [],
        "index_changed_ids": ["page"], "index_resource_ids": ["page"], "index_prior_groups": {},
    }
    assert events == ["prepare", "save", "index"]
    assert metadata[7] is value


def test_failed_prepare_does_not_save_or_register(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.md"
    path.write_text("Owned fixture", encoding="utf-8")
    page = _Page("page", path, {})
    events: list[str] = []
    failure = OSError("synthetic storage failure")

    def prepare(metadata: PageMetadata) -> PageMetadata:
        raise failure

    dependencies = replace(
        _dependencies(tmp_path),
        prepare_managed_markdown=prepare,
        save_page_md=lambda path, metadata, body: events.append("save"),
        register_page_in_index=lambda path: events.append("index"),
    )
    with pytest.raises(OSError) as actual:
        writing._update_existing_page(page, {}, "key", "body", dependencies)
    assert actual.value is failure and events == []
    assert path.read_text(encoding="utf-8") == "Owned fixture"


def test_configured_note_categories_persist_under_real_property_names(tmp_path: Path) -> None:
    from backend.domains.llm_wiki.planning import validate_ai_dimensions

    fields: dict[str, dict[str, object]] = {
        "area-id": {"multiple": True, "by_label": {"research": "[[Research|area-row]]"}},
        "tag-id": {"multiple": True, "by_label": {"evidence": "Evidence", "learning": "Learning"}},
    }
    properties: list[RegistryData] = [
        {"id": "area-id", "name": "Àrea", "type": "relation"},
        {"id": "tag-id", "name": "Etiquetes", "type": "multi_select"},
        {"id": "project-id", "name": "Projecte", "type": "relation"},
    ]
    saved: list[PageMetadata] = []
    dependencies = replace(
        _dependencies(tmp_path),
        table_by_id=lambda table_id: {"properties": properties},
        save_page_md=lambda path, metadata, body: saved.append(metadata),
    )
    notes = [{"title": label, "managed_key": label, "dimensions": validate_ai_dimensions(
        {"area-id": ["Research"], "tag-id": [label]}, fields,
    )} for label in ("Evidence", "Learning")]
    writing.apply_plan(
        {"notes": notes}, "resource", "Resource", "brain",
        config={"brain_roles": {"tags": "tag-id"}, "index_field_ids": ["area-id", "tag-id"]},
        source_dimensions={"project-id": ["[[Project|project-row]]"]},
        dependencies=dependencies,
    )
    assert [metadata["Etiquetes"] for metadata in saved] == [["Evidence"], ["Learning"]]
    assert all(metadata["Àrea"] == ["[[Research|area-row]]"] for metadata in saved)
    assert all(metadata["Projecte"] == ["[[Project|project-row]]"] for metadata in saved)
    assert all("Tags" not in metadata for metadata in saved)


@pytest.mark.parametrize("name", ["Tags", "Etiquetes"])
@pytest.mark.parametrize("mapped, expected", [({}, []), ({"tag-id": ["Known"]}, ["Known"])])
def test_free_form_tags_cannot_override_configured_mapping_or_abstention(
    tmp_path: Path, name: str, mapped: dict[str, object], expected: list[str],
) -> None:
    saved: list[PageMetadata] = []
    dependencies = replace(
        _dependencies(tmp_path),
        table_by_id=lambda table_id: {"properties": [{"id": "tag-id", "name": name, "type": "multi_select"}]},
        save_page_md=lambda path, metadata, body: saved.append(metadata),
    )
    writing.apply_plan(
        {"notes": [{"title": "Idea", "managed_key": "key", "tags": ["Invented"], "dimensions": {"tag-id": []}}]},
        "source", "Source", "brain",
        config={"brain_roles": {"tags": "tag-id"}, "index_field_ids": ["tag-id"]},
        source_dimensions=mapped, dependencies=dependencies,
    )
    assert saved[0][name] == expected
    if name != "Tags":
        assert "Tags" not in saved[0]


class _SingleIterator(Iterator[object]):
    def __init__(self, value: object, events: list[str]) -> None:
        self.value = value
        self.events = events
        self.finished = False

    def __iter__(self) -> Iterator[object]:
        raise AssertionError("Do not call iter on the returned iterator a second time")

    def __next__(self) -> object:
        self.events.append("next")
        if self.finished:
            raise StopIteration
        self.finished = True
        return self.value


class _Properties:
    def __init__(self, value: object, events: list[str]) -> None:
        self.value = value
        self.events = events

    def __iter__(self) -> Iterator[object]:
        self.events.append("iter")
        return _SingleIterator(self.value, self.events)


def test_property_iteration_is_single_and_keeps_opaque_keys_in_native_copy() -> None:
    value = object()
    prop: RegistryData = {"id": "prop", 7: value}
    events: list[str] = []
    result = writing._properties_by_id({"properties": _Properties(prop, events)})
    assert result["prop"] is not prop and result["prop"][7] is value
    assert events == ["iter", "next", "next"]


@pytest.mark.parametrize("value", [7, True, 1.5])
def test_property_container_retains_native_iteration_error(value: object) -> None:
    with pytest.raises(TypeError) as expected:
        eval("[item for item in value]", {"value": value})
    with pytest.raises(type(expected.value)) as actual:
        writing._properties_by_id({"properties": value})
    assert str(actual.value) == str(expected.value)


class _Position:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def __int__(self) -> int:
        self.events.append("int")
        return 7


def test_legacy_position_keeps_native_numeric_protocol(tmp_path: Path) -> None:
    events: list[str] = []
    metadata: PageMetadata = {
        "note_type": "lectura",
        "Font": "[[Source|source]]",
        "Posició": _Position(events),
        11: object(),
    }
    page = _Page("page", tmp_path / "synthetic.md", metadata)
    dependencies = replace(_dependencies(tmp_path), get_pages_for_table=lambda table_id: [page])
    existing = writing._collect_existing_notes("brain", "source", dependencies)
    assert existing.legacy_by_position[7][0] is page
    assert events == ["int"]


@pytest.mark.parametrize("value", ["invalid", [1], {"position": 1}])
def test_invalid_legacy_position_keeps_existing_skip(tmp_path: Path, value: object) -> None:
    metadata: PageMetadata = {"note_type": "lectura", "Font": "[[Source|source]]", "Posició": value}
    page = _Page("page", tmp_path / "synthetic.md", metadata)
    dependencies = replace(_dependencies(tmp_path), get_pages_for_table=lambda table_id: [page])
    assert writing._collect_existing_notes("brain", "source", dependencies).legacy_by_position == {}


def test_explicit_assignments_override_defaults_and_clear_old_values_on_reprocessing(tmp_path: Path) -> None:
    saved: list[PageMetadata] = []
    props = [
        {"id": "done", "name": "Done", "type": "checkbox"},
        {"id": "score", "name": "Score", "type": "number"},
        {"id": "summary", "name": "Summary", "type": "text"},
        {"id": "tags", "name": "Tags", "type": "multi_select"},
    ]
    dependencies = replace(_dependencies(tmp_path), table_by_id=lambda _id: {"properties": props},
                           save_page_md=lambda path, metadata, body: saved.append(dict(metadata)))
    note = {"title": "Note", "managed_key": "key", "dimensions": {"summary": "Idea"}, "tags": ["Unrequested"]}
    writing.apply_plan({"notes": [note]}, "source", "Source", "brain",
                       config={"brain_roles": {"tags": "tags"}},
                       source_config={"assignment_field_ids": ["done", "score", "summary"]},
                       source_dimensions={"done": False, "score": 0}, dependencies=dependencies)
    assert saved[0]["Done"] is False and saved[0]["Score"] == 0 and saved[0]["Summary"] == "Idea"
    assert "Tags" not in saved[0]
    path = tmp_path / "Note.md"
    path.write_text("Old note")
    old = {**saved[0], "Tags": ["Manual tag"]}
    page = _Page(str(old["id"]), path, old)
    dependencies = replace(dependencies, get_pages_for_table=lambda _id: [page],
                           parse_frontmatter=lambda content, path: (dict(old), "Old body"))
    writing.apply_plan({"notes": [{**note, "dimensions": {}}]}, "source", "Source", "brain",
                       config={"brain_roles": {"tags": "tags"}},
                       source_config={"assignment_field_ids": ["summary"]},
                       source_dimensions={"summary": None}, dependencies=dependencies)
    assert saved[1]["Summary"] is None
    assert saved[1]["Tags"] == ["Manual tag"]
    assert saved[1]["Done"] is False and saved[1]["Score"] == 0


@pytest.mark.parametrize('reverse', [False, True])
def test_duplicate_and_missing_registry_notes_cannot_create_another_active_copy(tmp_path: Path, reverse: bool) -> None:
    pages = []
    for name in ['a', 'b', 'orphan']:
        path = tmp_path / f'{name}.md'
        if name != 'orphan':
            path.write_text(f'Personal text for {name}')
        pages.append(_Page(name, path, {'id': name, 'llm_wiki_key': 'key', 'llm_wiki_resource_id': 'source'}))
    by_path = {p.path: p for p in pages}
    saved = {}
    def save(path, metadata, body):
        saved[path.name] = (dict(metadata), body)
    dependencies = replace(_dependencies(tmp_path),
        get_pages_for_table=lambda _: list(reversed(pages)) if reverse else pages,
        parse_frontmatter=lambda content, path: (dict(by_path[path].metadata), content),
        save_page_md=save)
    result = writing.apply_plan({'notes': [{'title': 'Corrected', 'managed_key': 'key', 'body_md': 'Supported idea'}]},
                               'source', 'Source', 'brain', dependencies=dependencies)
    assert result == {
        "created": [], "created_ids": [], "updated": ["Corrected"],
        "index_changed_ids": ["a", "b"], "index_resource_ids": ["a", "b", "orphan"], "index_prior_groups": {},
    }
    assert set(saved) == {'a.md', 'b.md'}
    assert saved['a.md'][0]['llm_wiki_stale'] is False
    assert 'Personal text for a' in saved['a.md'][1] and 'Supported idea' in saved['a.md'][1]
    assert saved['b.md'][0]['llm_wiki_stale'] is True
    assert saved['b.md'][1] == 'Personal text for b'
    assert not (tmp_path / 'orphan.md').exists()


@pytest.mark.parametrize("interruption", [None, "cancel", "disk failure"])
def test_book_write_publishes_index_once_and_reports_durable_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interruption: str | None,
) -> None:
    from threading import Lock
    from types import SimpleNamespace
    from unittest.mock import Mock

    from backend.api import vault_routes
    from backend.domains.vault.links import runtime as page_index
    from backend.services.agent_cancellation import AgentTurnCancelled

    notes = [{"title": f"Note {i}", "managed_key": str(i)} for i in range(4)]
    progress = []
    persisted = []
    indexed = {}
    bump = Mock()
    flush = Mock(side_effect=lambda vault: list(indexed[vault]))
    monkeypatch.setattr(page_index, "_legacy", SimpleNamespace(
        get_active_vault_path=lambda: tmp_path,
        _build_page_cache_entry=lambda path, _: {"content": path.read_text(encoding="utf-8")},
        _page_index_entries=indexed, _page_index_lock=Lock(), _bump_page_index_version=bump,
        _save_page_index_to_disk=flush,
    ))

    def save(path: Path, metadata: PageMetadata, body: str) -> None:
        if interruption == "disk failure" and len(persisted) == 2:
            raise OSError(interruption)
        path.write_text(body, encoding="utf-8")
        persisted.append(str(path))
        assert indexed == {}

    def check_cancelled() -> None:
        if interruption == "cancel" and len(persisted) == 2:
            raise AgentTurnCancelled("agent_run_cancelled")

    dependencies = replace(
        _dependencies(tmp_path), save_page_md=save, register_page_in_index=vault_routes.register_page_in_index,
    )

    def apply() -> None:
        with page_index.batch_page_index_updates():
            writing.apply_plan({"notes": notes}, "source", "Source", "brain",
                               dependencies=dependencies, on_progress=progress.append, check_write=check_cancelled)

    if interruption is None:
        apply()
        assert progress == [78, 82, 86, 89]
    elif interruption == "cancel":
        with pytest.raises(AgentTurnCancelled, match="agent_run_cancelled"):
            apply()
        assert progress == [78, 82]
    else:
        with pytest.raises(OSError, match="disk failure"):
            apply()
        assert progress == [78, 82]
    assert len(persisted) == (2 if interruption else 4)
    assert set(indexed[str(tmp_path)]) == set(persisted)
    bump.assert_called_once_with(str(tmp_path))
    flush.assert_called_once_with(str(tmp_path))


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("failure", ["before replace", "after replace", "cancelled"])
def test_book_write_recovers_real_sidecar_at_markdown_commit_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, existing: bool, failure: str,
) -> None:
    from backend.services import llm_wiki_storage as storage
    from backend.services.agent_cancellation import AgentTurnCancelled
    from backend.utils.safe_io import safe_write_text

    monkeypatch.setattr(storage, "synced_root", lambda: tmp_path / "state")
    monkeypatch.setattr(storage, "_PAGE_STATE_CACHE", {})
    path = tmp_path / "New.md"
    sidecar = storage.page_state_path("synthetic-created")
    old_metadata: PageMetadata = {
        "id": "synthetic-created", "llm_wiki_key": "note", "llm_wiki_resource_id": "source",
        "llm_wiki_origin_label": "Previous label",
    }
    if existing:
        storage.prepare_managed_markdown(old_metadata)
        safe_write_text(path, "Previous Markdown")
    original = sidecar.read_bytes() if existing else None

    def fail_markdown(file_path: Path, metadata: PageMetadata, body: str) -> None:
        assert file_path == path
        assert not any(str(key).startswith("llm_wiki_") for key in metadata)
        assert storage.load_page_state("synthetic-created")["llm_wiki_origin_label"] == "Current label"
        if failure == "after replace":
            safe_write_text(path, body)
        if failure == "cancelled":
            raise AgentTurnCancelled(failure)
        raise OSError(failure)

    dependencies = replace(
        _dependencies(tmp_path),
        save_page_md=fail_markdown,
        get_pages_for_table=lambda _: [_Page("synthetic-created", path, {"id": "synthetic-created"})] if existing else [],
        parse_frontmatter=lambda content, _: ({"id": "synthetic-created"}, content),
        page_metadata=storage.page_metadata,
        merge_page_metadata=storage.merge_page_metadata,
        prepare_managed_markdown=storage.prepare_managed_markdown,
        managed_markdown_write=storage.managed_markdown_write,
    )
    with pytest.raises(AgentTurnCancelled if failure == "cancelled" else OSError, match=failure):
        writing.apply_plan({"notes": [{"title": "New", "managed_key": "note", "origin_label": "Current label",
                                      "body_md": "Current Markdown"}]},
                           "source", "Source", "brain", dependencies=dependencies)

    if failure == "after replace":
        assert "Current Markdown" in path.read_text(encoding="utf-8")
        assert storage.load_page_state("synthetic-created")["llm_wiki_origin_label"] == "Current label"
    elif existing:
        assert path.read_text(encoding="utf-8") == "Previous Markdown"
        assert sidecar.read_bytes() == original
        assert storage.load_page_state("synthetic-created")["llm_wiki_origin_label"] == "Previous label"
    else:
        assert not path.exists() and not sidecar.exists()
        assert storage.load_page_state("synthetic-created") == {}

def test_editorial_selection_persists_table_fields_and_manual_choices(tmp_path: Path) -> None:
    table: RegistryData = {"properties": [
        {"id": "selection", "name": "Tria editorial", "type": "select", "config": {
            "plugin_roles": {"llm-wiki": "editorial_selection"},
            "plugin_option_values": {"principal": "Principal", "support": "Suport", "review": "Pendent"},
        }},
        {"id": "target", "name": "Nota principal", "type": "relation", "config": {
            "plugin_roles": {"llm-wiki": "editorial_primary"},
        }},
    ]}
    stored: dict[str, _Page] = {}
    saved_bodies: dict[str, str] = {}
    identifiers = iter(["root", "evidence"])

    def save(path: Path, meta: PageMetadata, body: str) -> None:
        identifier = str(meta["id"])
        stored[identifier] = _Page(identifier, path, dict(meta))
        saved_bodies[identifier] = body
        path.write_text(body, encoding="utf-8")

    def read(content: str, path: Path) -> tuple[PageMetadata, str]:
        row = next(page for page in stored.values() if page.path == path)
        return dict(row.metadata), content

    dep = replace(_dependencies(tmp_path), table_by_id=lambda _: table, uuid_factory=lambda: next(identifiers),
                  save_page_md=save, parse_frontmatter=read, get_pages_for_table=lambda _: list(stored.values()))
    plan = {"notes": [
        {"managed_key": "p13", "title": "Principal", "body_md": "Text 13", "editorial_selection": "principal"},
        {"managed_key": "p29", "title": "Suport", "body_md": "Text 29", "editorial_selection": "support",
         "editorial_primary_key": "p13"},
    ]}
    writing.apply_plan(plan, "resource", "Book", "brain", source_table_id="sources", dependencies=dep)
    assert stored["root"].metadata["Tria editorial"] == "Principal"
    assert stored["evidence"].metadata["Tria editorial"] == "Suport"
    assert stored["evidence"].metadata["Nota principal"] == ["root"]
    assert "Text 13" in saved_bodies["root"] and "Text 29" in saved_bodies["evidence"]
    stored["evidence"].metadata.update({"selection": "Principal", "target": []})
    for _ in range(2):
        writing.apply_plan(plan, "resource", "Book", "brain", source_table_id="sources", dependencies=dep)
        assert stored["evidence"].metadata["selection"] == "Principal"
        assert stored["evidence"].metadata["target"] == []


def test_editorial_scope_reads_only_linked_active_pages_and_sorts_by_page() -> None:
    from backend.services.llm_wiki_editorial_selection import editorial_rows

    table: RegistryData = {"properties": [
        {"id": "selection", "name": "Tria", "type": "select", "config": {
            "plugin_roles": {"llm-wiki": "editorial_selection"}, "plugin_option_values": {"principal": "Principal"},
        }},
        {"id": "page", "name": "Page", "type": "number", "config": {"plugin_roles": {"llm-wiki": "page"}}},
    ]}
    source: PageMetadata = {"Font": ["[[Book|resource]]"]}
    inputs = [("29", "Later", {**source, "selection": "Principal", "page": 29}),
              ("13", "Earlier", {**source, "selection": "Principal", "page": 13}),
              ("old", "Stale", {**source, "selection": "Principal"}),
              ("foreign", "Different source", {**source, "selection": "Principal"}),
              ("skip", "Unrelated link", {"Font": ["[[Other|unrelated]]"]})]
    loaded: list[str] = []

    def merge(meta: PageMetadata, identifier: str) -> PageMetadata:
        loaded.append(identifier)
        return {**meta, "llm_wiki_managed": True, "llm_wiki_resource_id": "resource",
                "llm_wiki_source_table_id": "foreign" if identifier == "foreign" else "sources",
                "llm_wiki_stale": identifier == "old", "llm_wiki_section_id": "inferred"}

    rows = editorial_rows(inputs, table, "sources", "resource", merge, lambda _: "Chapter / Indexes")
    assert [row["id"] for row in rows] == ["13", "29"]
    assert rows[0]["section"] == "Chapter / Indexes"
    assert "skip" not in loaded


def test_republication_keeps_manual_relation_recoverable_without_native_parent_of_a_retired_note(tmp_path):
    from backend.domains.llm_wiki.editorial_subitems import EDITORIAL_PARENT

    table = {"properties": [
        {"id": "selection", "name": "Selection", "type": "select", "config": {"plugin_roles": {"llm-wiki": "editorial_selection"}}},
        {"id": "relation", "name": "Relation", "type": "relation", "config": {"plugin_roles": {"llm-wiki": "editorial_primary"}}},
    ]}
    stored = {}
    content = {}
    for ident, kind in [("retired", "principal"), ("kept", "support")]:
        path = tmp_path / f"{ident}.md"
        raw = {"id": ident, "table_id": "brain", "title": ident, "llm_wiki_managed": True, "llm_wiki_key": ident,
               "llm_wiki_source_table_id": "sources", "llm_wiki_resource_id": "book", "Selection": kind,
               "llm_wiki_editorial_baseline": {"editorial_selection": "principal", "editorial_primary": []}}
        if ident == "kept":
            raw.update({"Relation": ["retired"], "parent_id": "retired", EDITORIAL_PARENT: "retired"})
        path.write_text(f"Original {ident}\n", encoding="utf-8")
        stored[ident] = _Page(ident, path, raw)

    def save(path, metadata, body):
        ident = str(metadata["id"])
        stored[ident] = _Page(ident, path, dict(metadata))
        content[ident] = body

    def read(raw, path):
        return dict(stored[path.stem].metadata), raw

    dep = replace(_dependencies(tmp_path), get_pages_for_table=lambda _: list(stored.values()),
                  table_by_id=lambda _: table, parse_frontmatter=read, save_page_md=save)
    writing.apply_plan({"notes": [{"title": "kept", "body_md": "Same kept idea", "managed_key": "kept",
                                  "editorial_selection": "principal"}]},
                       "book", "Book", "brain", source_table_id="sources", dependencies=dep)
    assert stored["retired"].metadata["llm_wiki_stale"] is True
    assert content["retired"] == "Original retired\n"
    assert stored["kept"].metadata["Selection"] == "support"
    assert stored["kept"].metadata["Relation"] == ["retired"]  # Recoverable decision, no ordinal reassignment.
    assert not stored["kept"].metadata.get("parent_id")  # Native active view must show it as a root, not hide it.


def test_publishing_notes_and_their_index_never_writes_to_the_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.services import llm_wiki_index_jobs as jobs
    from backend.services import llm_wiki_indices as indexes
    from backend.services import llm_wiki_storage as storage

    source = tmp_path / "Resource.md"
    authored = b"---\nid: resource\ntitle: Source\n---\n\n# Original text\n\nMy own notes.\n"
    source.write_bytes(authored)
    before = source.stat()
    note_pages: list[_Page] = []
    writes: list[Path] = []
    schema: RegistryData = {"id": "brain", "properties": []}

    def save(path: Path, meta: PageMetadata, body: str) -> None:
        assert path != source and meta["id"] != "resource"
        path.write_text(body, encoding="utf-8")
        writes.append(path)
        note_pages.append(_Page(str(meta["id"]), path, dict(meta)))

    deps = replace(
        _dependencies(tmp_path), table_by_id=lambda _: schema, save_page_md=save,
    )
    report = writing.apply_plan(
        {"notes": [{"title": "Reading", "managed_key": "reading-1", "body_md": "A generated reading note."}]},
        "resource", "Source", "brain", source_table_id="sources", dependencies=deps,
    )
    assert report["created_ids"] == ["synthetic-created"]
    assert note_pages[0].metadata["llm_wiki_resource_id"] == "resource"

    monkeypatch.setattr(indexes, "_brain_pages", lambda _: note_pages)
    monkeypatch.setattr(indexes, "_table", lambda _: schema)
    monkeypatch.setattr(indexes, "_read_page", lambda path: ({}, path.read_text(encoding="utf-8")))
    monkeypatch.setattr(indexes, "search_vector", lambda _: [1.0])
    monkeypatch.setattr(storage, "index_page_metadata", lambda page: page.metadata)
    monkeypatch.setattr(storage, "local_root", lambda: tmp_path / "local")
    monkeypatch.setattr(storage, "prepare_managed_markdown", lambda metadata: metadata)
    monkeypatch.setattr(jobs.llm_wiki_search_index, "apply_search_delta", lambda *_a, **_kw: 1)
    monkeypatch.setattr(indexes.llm_wiki_legacy_ports, "resolve_table_folder", lambda _: tmp_path)
    monkeypatch.setattr(indexes.llm_wiki_legacy_ports, "unique_filepath", deps.get_unique_filepath)
    monkeypatch.setattr(indexes.llm_wiki_legacy_ports, "save_page", save)
    monkeypatch.setattr(indexes.llm_wiki_legacy_ports, "register_page", lambda _: None)
    monkeypatch.setattr(indexes, "_index_rendering_dependencies", lambda _default=indexes._index_rendering_dependencies:
                        replace(_default(), published_citations=lambda *_: {}))

    result = jobs.refresh_published_resource("brain", {"ui_locale": "ca"}, "sources", "resource", report)
    assert result["resource_indexes"] == 1
    resource_index = next(page for page in note_pages if page.metadata.get("llm_wiki_role") == "resource-index")
    assert resource_index.path != source and resource_index.id != "resource"
    assert "[[synthetic-created|Reading]]" in resource_index.path.read_text(encoding="utf-8")
    assert len(writes) >= 2
    assert source.read_bytes() == authored
    assert source.stat().st_mtime_ns == before.st_mtime_ns
