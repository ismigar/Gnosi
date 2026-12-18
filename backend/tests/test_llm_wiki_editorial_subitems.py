from __future__ import annotations

from backend.domains.llm_wiki.editorial_subitems import EDITORIAL_PARENT, enable_subitems_in_registry, project_parent


def test_enabling_only_the_brain_main_view_and_respecting_later_override():
    target = {"id": "brain", "name": "Cervell digital"}
    table = {"id": "other", "name": "Altres"}
    main = {"id": "brain-main", "table_id": "brain", "is_main": True, "enableSubitems": False}
    embedded = {"id": "some-embed", "table_id": "brain", "embedded": True, "enableSubitems": False}
    unrelated = {"id": "outside", "table_id": "other", "is_main": True, "enableSubitems": False}
    reg = {"tables": [target, table], "views": [main, embedded, unrelated]}

    assert enable_subitems_in_registry(reg, "brain")
    assert main["enableSubitems"] is True
    assert embedded["enableSubitems"] is False
    assert unrelated["enableSubitems"] is False
    main["enableSubitems"] = False
    assert not enable_subitems_in_registry(reg, "brain")
    assert main["enableSubitems"] is False
    assert enable_subitems_in_registry(reg, "brain", force=True)
    assert main["enableSubitems"] is True


def test_enable_subitems_finds_the_imported_main_view_when_it_is_embedded():
    local = {"id": "local", "table_id": "brain", "embedded": True, "enableSubitems": False}
    default = {"id": "default", "table_id": "brain", "is_default": True, "enableSubitems": False}
    main = {"id": "imported", "table_id": "brain", "is_main": True,
            "embedded": True, "enableSubitems": False}
    reg = {"tables": [{"id": "brain"}], "views": [local, default, main]}
    assert enable_subitems_in_registry(reg, "brain")
    assert main["enableSubitems"] is True
    assert local["enableSubitems"] is False
    assert default["enableSubitems"] is False


def test_hierarchy_respects_manual_parent_and_only_removes_generated_parent():
    result = {}
    project_parent(result, {}, "primary", "support")
    assert result == {"parent_id": "primary", EDITORIAL_PARENT: "primary"}

    changed = {}
    project_parent(changed, result, "", "support")
    assert changed == {"parent_id": None, EDITORIAL_PARENT: ""}

    manual = {"parent_id": "manual", EDITORIAL_PARENT: "primary"}
    for relation in ("", "new", "support"):
        pending = {}
        project_parent(pending, manual, relation, "support")
        assert pending == {}

    detached = {}
    project_parent(detached, {EDITORIAL_PARENT: "primary"}, "primary", "support")
    assert detached == {}

    matching_manual = {}
    project_parent(matching_manual, {"parent_id": "primary"}, "primary", "support")
    assert matching_manual == {}


def test_migrate_only_exact_reviewed_notes_and_refuse_changed_revision(monkeypatch, tmp_path):
    import asyncio
    import pytest
    from backend.api import vault_routes as vr
    from backend.domains.vault.knowledge import schema_service
    from backend.services import llm_wiki_config, llm_wiki_editorial_retry, llm_wiki_index_jobs, llm_wiki_storage
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_editorial_selection import apply_reviewed_layout
    from backend.services.workspace_service import WorkspaceContext

    context = WorkspaceContext("workspace", "person", "editor", tmp_path)
    registry = {"properties": [
        {"id": "selection", "name": "Selection", "config": {"plugin_roles": {"llm-wiki": "editorial_selection"}}},
        {"id": "relation", "name": "Principal", "config": {"plugin_roles": {"llm-wiki": "editorial_primary"}}},
    ]}
    def worker_only(function):
        def read(*args):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            return function(*args)
        return read

    monkeypatch.setattr(vr, "_table_by_id", worker_only(lambda _: registry))
    monkeypatch.setattr(llm_wiki_config, "load_config", worker_only(lambda: {"brain_table_id": "brain"}))
    monkeypatch.setattr(llm_wiki_storage, "load_manifest", worker_only(lambda *_: {
        "resource_id": "book", "source_table_id": "resources", "last_job_id": "publication",
        "managed_keys": ["main-key", "support-key", "hold-key"],
    }))
    monkeypatch.setattr(llm_wiki_storage, "merge_page_metadata", worker_only(lambda row, key: row))
    monkeypatch.setattr(llm_wiki_editorial_retry, "_unchanged_publication", worker_only(lambda *_: True))
    monkeypatch.setattr(schema_service, "ensure_brain_fields_for_layout", lambda *_: None)
    monkeypatch.setattr(llm_wiki_index_jobs, "refresh_published_resource", lambda *_: {"pending_indexes": 0})
    tag = ["sha256-fixture"]
    duplicate = [False]
    monkeypatch.setattr(vr, "_find_and_read_patch_page", lambda ident, expected, force: (
        tmp_path, {"llm_wiki_resource_id": "book", "llm_wiki_source_table_id": "resources",
                   "llm_wiki_key": (("main" if duplicate[0] else ident) + "-key"), "llm_wiki_managed": True, "table_id": "brain"},
        "note text untouched", None, tag[0],
    ))
    changes = []
    async def patch(ident, etag, metadata, ctx, identity):
        changes.append((ident, etag, metadata))
    monkeypatch.setattr(llm_wiki_editorial_retry, "_patch_editorial_page", patch)
    choices = [
        {"id": "main", "etag": tag[0], "kind": "principal"},
        {"id": "support", "etag": tag[0], "kind": "support", "primary_id": "main"},
        {"id": "hold", "etag": tag[0], "kind": "review"},
    ]

    async def exercise():
        with pytest.raises(LlmWikiActionError):
            await apply_reviewed_layout("book", "resources", choices[:2], context)
        assert not changes
        tag[0] = "sha256-different"
        with pytest.raises(LlmWikiActionError):
            await apply_reviewed_layout("book", "resources", choices, context)
        assert not changes
        tag[0] = "sha256-fixture"
        duplicate[0] = True
        with pytest.raises(LlmWikiActionError):
            await apply_reviewed_layout("book", "resources", choices, context)
        assert not changes
        duplicate[0] = False
        result = await apply_reviewed_layout("book", "resources", choices, context)
        assert result == {"updated": 3, "total": 3, "pending_indexes": 0}
        by_id = {ident: patch for ident, _, patch in changes}
        assert by_id["support"]["parent_id"] == "main"
        assert by_id["support"]["relation"] == ["main"]
        assert by_id["hold"]["selection"] == "review"
        assert changes[-1][0] == "support"  # Establish the main's role before attaching it.
        assert all("content" not in patch for _, _, patch in changes)

    asyncio.run(exercise())
