import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.domains.literature import bookshop
from backend.domains.vault.citations import bookshop_api as api
from backend.services.workspace_service import WorkspaceContext, get_workspace_context
from backend.tests.test_citation_io_response_contract import _dependencies


def test_catalogues_keep_free_price_and_handle_partial_failures(monkeypatch):
    async def get(url, **options):
        assert not options["allow_redirects"]
        if "googleapis" in url:
            raise TimeoutError
        if "itunes" in url:
            data = {"results": [{"trackName": "Book", "artistName": "A", "trackId": 123, "currency": "EUR", "price": 0}]}
        else:
            assert options["params"]["isbn"] == "9780140328721"
            data = {"docs": [{"title": "Book", "key": "/works/OL1W"}]}
        return json.dumps(data).encode(), url, {}

    monkeypatch.setattr(bookshop.academic_connectors, "safe_get_bytes", get)
    result = asyncio.run(bookshop.search("978-0-14-032872-1", ["Apple Books", "Google Books", "Open Library"]))
    assert result.unavailable == ["Google Books"]
    assert [offer.price for offer in result.offers] == [0, None]
    assert result.offers[1].isbn == "9780140328721"
    assert bookshop.parse("Google Books", {"id": "test", "volumeInfo": {"title": "T"}, "saleInfo": {
        "isEbook": True, "country": "ES", "saleability": "FOR_SALE",
        "retailPrice": {"amount": 4.99, "currencyCode": "EUR"}}}).price == 4.99


def test_acquisition_resolves_existing_book_and_rechecks_table(tmp_path):
    pages = []

    async def create(req, tasks):
        pages.append(SimpleNamespace(id="one", resolved_table_id="refs", metadata=req.metadata))
        return {"id": "one"}

    deps = replace(_dependencies(tmp_path), page_snapshot=lambda: list(pages),
                   load_registry=lambda: {"tables": [{"id": "refs", "properties": []}]},
                   resolve_create_page=lambda: create)
    router = APIRouter()
    api.register(router, deps, lambda: "refs", asyncio.Lock())
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("ws", "user", "editor", tmp_path)
    edition = dict(title="Núvol", author="A Writer", isbn="0306406152", vendor="Amazon", format="Kindle", code="", year="2020")
    with TestClient(app) as client:
        def save(data, table="refs"):
            return client.post("/bookshop/acquisitions", json={"table_id": table, "edition": data})

        assert save(edition, "old").status_code == 409
        assert save(edition).json()["id"] == "one"
        assert save({**edition, "title": "Other title", "isbn": "9780306406157"}).json()["id"] == "one"
        assert save({**edition, "title": "Nuvol", "author": "Writer, A", "isbn": ""}).json()["id"] == "one"
        assert client.get("/bookshop/shelf").json()["books"][0]["editions"] == [edition]
        assert len(pages) == 1
        assert save({**edition, "author": "", "isbn": ""}).status_code == 409
        record = api.ShelfBook.model_validate(save(edition).json())
        assert not api.identify(api.Edition(**{**edition, "author": "A Different", "isbn": ""}), [record])
        with pytest.raises(HTTPException):
            api.identify(api.Edition(**edition), [record, record])


def test_apple_import_matches_secondary_edition_and_binds_only_exact_store_id(monkeypatch, tmp_path):
    from backend.domains.vault.api import pages_queries
    from backend.domains.vault.citations import apple_books_api as apple
    from backend.domains.vault.pages import preview_routes
    from fastapi import BackgroundTasks

    data = {"Title": "A", "ISBN": "9780306406157", "bookshop_editions": [
        {"title": "B", "isbn": "9780140328721", "vendor": "Apple Books", "code": "12345"}]}
    matches = apple.Matches()
    matches.add(data, "one")
    assert matches.has(apple.library.Book("new", "new.epub", "A", "local", isbn="9780140328721"))
    assert not matches.link_target("12346")
    assert matches.link_target("12345") == "one"
    matches.add(data, "other")
    assert not matches.link_target("12345")
    calls = []

    async def get_page(page_id):
        return dict(id=page_id, resolved_table_id="refs", metadata=data, etag="before")

    async def patch_page(page_id, request, tasks, context):
        calls.append((page_id, request.expected_etag, request.metadata))

    monkeypatch.setattr(pages_queries, "get_page", get_page)
    monkeypatch.setattr(preview_routes, "patch_page", patch_page)
    asset = apple.reading.Asset("local-key", "", "", "B", "", "12345", None, None)
    args = ("one", "refs", asset, BackgroundTasks(), WorkspaceContext("ws", "user", "editor", tmp_path))
    asyncio.run(apple._link_purchase(*args))
    assert calls == [("one", "before", {"apple_books_source": "Apple Books · local-key",
                                       "apple_books_asset": "local-key", "apple_books_store": "12345"})]
    data["apple_books_reading"] = {"asset": "another", "annotations": [{"note": "prior"}]}
    with pytest.raises(ValueError):
        asyncio.run(apple._link_purchase(*args))
    assert len(calls) == 1


def test_prepared_identity_checks_revision_sidecar_and_index(tmp_path, monkeypatch):
    import os
    from threading import Event

    from backend.domains.vault.pages import index_service
    from backend.services.page_sidecar import apply_sidecar_to, sidecar_path_for

    root = tmp_path.resolve()
    path = root / "a.md"
    side = sidecar_path_for(root, "a")
    side.parent.mkdir(parents=True)
    metadata = {"id": "a", "Title": "A", "ISBN": "9780306406157", "table_id": "refs"}
    path.write_text(json.dumps(metadata))
    page = SimpleNamespace(id="a", title="A", path=str(path), resolved_table_id="refs", metadata=metadata)
    reads = []

    def parse(text, path):
        reads.append(path)
        return apply_sidecar_to(json.loads(text), path), ""

    monkeypatch.setattr(index_service, "get_available_page_entries", lambda root: [vars(page)])
    deps = replace(_dependencies(root), page_snapshot=lambda: [page], find_page=lambda key: path,
                   parse_frontmatter=parse, load_registry=lambda: {"tables": [{"id": "refs", "properties": []}]})
    api.shelf(deps, "refs", fresh=True, stop=Event())
    assert reads == [path]
    assert api.shelf(deps, "refs", fresh=True).books[0].isbn == "9780306406157"
    assert reads == [path]
    page.metadata = {**metadata, "ISBN": ""}
    assert api.shelf(deps, "refs", fresh=True).books[0].isbn == "9780306406157"
    assert len(reads) == 2
    page.metadata = metadata
    side.write_text('{"is_template":true}')
    assert api.shelf(deps, "refs", fresh=True).books == []
    side.unlink()
    replacement = root / "new"
    stamp = path.stat()
    replacement.write_text(json.dumps({**metadata, "ISBN": "9780140328721"}))
    os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    replacement.replace(path)
    assert api.shelf(deps, "refs", fresh=True).books[0].isbn == "9780140328721"


def test_restart_reuses_verified_projection_and_skips_unavailable_sources(tmp_path, monkeypatch):
    from threading import Event

    from backend.api import vault_routes
    from backend.domains.vault.pages import index_service, runtime
    from backend.services import reference_table_config as config
    from backend.utils import metadata_io

    root = tmp_path.resolve()
    (root / ".gnosi").mkdir()
    pages = []
    calls = []
    for key in ["local", "remote"]:
        data = {"id": key, "table_id": "refs", "Title": key}
        path = root / (key + ".md")
        path.write_text(json.dumps(data))
        pages.append(SimpleNamespace(id=key, path=str(path), title=key, metadata=data, resolved_table_id="refs"))

    def parse(text, path):
        calls.append(path.stem)
        return json.loads(text), ""

    deps = replace(_dependencies(root), page_snapshot=lambda: pages, find_page=lambda key: root / (key + ".md"),
                   parse_frontmatter=parse, load_registry=lambda: {"tables": [{"id": "refs"}]})
    monkeypatch.setattr(config, "load_json", lambda *args: {"target_table": "refs"})
    monkeypatch.setattr(vault_routes, "_REFERENCES_IO_DEPENDENCIES", deps)
    monkeypatch.setattr(index_service, "get_available_page_entries", lambda root: [vars(p) for p in pages])
    monkeypatch.setattr(runtime, "get_page_index_cache_path", lambda key: root / "index.json")
    monkeypatch.setattr(metadata_io, "is_cloud_placeholder", lambda path, info: path.stem == "remote")
    api.prepare_identities(root, Event())
    assert calls == ["local"]
    cache = root / "index.book-identities-v1.txt"
    assert len(cache.read_text().strip()) == 64
    monkeypatch.setattr(api.proofs, "_verified", api.proofs.OrderedDict())
    api.prepare_identities(root, Event())
    assert calls == ["local"]
    assert not metadata_io.local_reads_only.get()
    monkeypatch.setattr(metadata_io, "is_cloud_placeholder", lambda *args: False)
    assert len(api.shelf(deps, "refs", fresh=True).books) == 2
    assert calls == ["local", "remote"]


def test_shelf_prepares_editor_before_submit_but_rechecks_changed_source(tmp_path, monkeypatch):
    from backend.domains.vault.pages import index_service
    from backend.utils import metadata_io

    root = tmp_path.resolve() / "vault"
    (root / ".gnosi").mkdir(parents=True)
    path = root / "item.md"
    raw = {"id": "item", "table_id": "resources", "Title": "Old"}
    path.write_text(json.dumps(raw))
    page = SimpleNamespace(id="item", title="Old", path=str(path), metadata=raw, resolved_table_id="resources")
    outside = tmp_path / "outside.md"
    outside.write_text("Citation Key: outside")
    link = root / "link.md"
    link.symlink_to(outside)
    entries = [vars(page), dict(vars(page), path=str(link), id="link"), dict(vars(page), path=None)]
    for suffix in ("pdf", "epub"):
        attachment = root / ("attachment." + suffix)
        attachment.write_text("attachment")
        entries.append(dict(vars(page), path=str(attachment), id=suffix))
    monkeypatch.setattr(index_service, "get_available_page_entries", lambda _: entries)
    calls = []

    def parse(text, _path):
        calls.append(("read", metadata_io.local_reads_only.get()))
        return json.loads(text), ""

    def ensure(key):
        calls.append((key, metadata_io.local_reads_only.get()))
        return {}

    deps = replace(_dependencies(root), page_snapshot=lambda: [page], find_page=lambda _: path,
                   parse_frontmatter=parse, resolve_ensure_index=lambda: ensure)
    router = APIRouter()
    api.register(router, deps, lambda: "resources", asyncio.Lock())
    app = FastAPI()
    app.include_router(router)
    role = "viewer"
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("ws", "user", role, root)
    with TestClient(app) as client:
        assert client.get("/bookshop/shelf").status_code == 200
        assert calls == []
        role = "editor"
        assert client.get("/bookshop/shelf").status_code == 200
        assert calls == [("read", True)]
        assert api.shelf(deps, "resources", fresh=True).books[0].title == "Old"
        assert calls == [("read", True)]
        path.write_text(json.dumps(dict(raw, Title="Other", ISBN="9780140328721")))
        edition = dict(title="Other", author="", isbn="9780140328721", vendor="Other", format="PDF", code="", year="")
        result = client.post("/bookshop/acquisitions", json={"table_id": "resources", "edition": edition})
        assert result.json()["id"] == "item"
        assert calls[-1] == ("read", False)


def test_preparation_fails_open_and_releases_vault(tmp_path, monkeypatch):
    from backend.utils import metadata_io

    calls = []

    def fail(deps, table, **kw):
        calls.append(deps.active_vault_path())
        raise OSError("unavailable")

    monkeypatch.setattr(api, "shelf", fail)
    deps = _dependencies(tmp_path)
    for vault in (tmp_path / "other", tmp_path, tmp_path):
        api._prepare_acquisition(deps, "resources", vault)
        assert not metadata_io.local_reads_only.get()
    assert calls == [tmp_path] * 2


def test_cloud_preparation_is_bounded_and_only_reads_small_in_vault_notes(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from backend.utils import metadata_io as io

    root = tmp_path.resolve() / "vault"
    root.mkdir()
    outside = root.parent / "other.md"
    outside.write_text("external")
    link = root / "link.md"
    link.symlink_to(outside)
    large = root / "large.md"
    large.write_bytes(b"x" * 131073)
    pdf = root / "attachment.pdf"
    pdf.write_bytes(b"pdf")
    local = root / "local.md"
    local.touch()
    notes = [root / f"{i}.md" for i in range(35)]
    for note in notes:
        note.touch()
    calls = []

    def request(path, info, *, background):
        calls.append((path, background))
        return object()

    monkeypatch.setattr(io.sys, "platform", "darwin")
    monkeypatch.setattr(io, "is_native_vault_file", lambda *args: True)
    monkeypatch.setattr(io, "is_cloud_placeholder", lambda path, info: path != local)
    monkeypatch.setattr(io.snapshots.reads, "request", request)
    monkeypatch.setattr(io.snapshots, "claim_snapshot", lambda *args, **kwargs: nullcontext())
    token = io.local_reads_only.set(True)
    try:
        io.warm_cloud_notes(notes, root)
        assert not calls
    finally:
        io.local_reads_only.reset(token)
    io.warm_cloud_notes([outside, link, large, pdf, local, *notes], root)
    assert calls == [(path, True) for path in notes[:32]]


def test_queued_identity_read_rejects_reassigned_path(tmp_path):
    path = tmp_path / "note.md"
    path.write_text("old")
    page = SimpleNamespace(id="moving", title="A", path=str(path), metadata={}, resolved_table_id="resources")
    locations = iter((path, tmp_path / "other.md"))
    deps = replace(_dependencies(tmp_path), page_snapshot=lambda: [page], find_page=lambda _: next(locations))
    with pytest.raises(HTTPException) as exc:
        api.shelf(deps, "resources", fresh=True)
    assert exc.value.status_code == 409


def test_native_duplicate_batch_rechecks_file_and_sidecar_and_rejects_replaced_parent(tmp_path, monkeypatch):
    import os
    from backend.services.page_sidecar import sidecar_path_for
    from backend.utils import metadata_io as io

    if os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW"):
        pytest.skip("Directory-relative native checks require POSIX")
    root = tmp_path.resolve() / "vault"
    folder = root / "refs"
    folder.mkdir(parents=True)
    path = folder / "test.md"
    path.write_text("first")
    side = sidecar_path_for(root, "item")
    side.parent.mkdir(parents=True)
    monkeypatch.setattr(io, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(io, "cloud_path", lambda _: True)
    monkeypatch.setattr(io, "is_native_vault_file", lambda *args: True)
    monkeypatch.setattr(io, "is_cloud_placeholder", lambda *args: False)
    args = (root, path, "item", b"schema", "identity")
    expected = api.proofs.fingerprint(*args)
    assert expected
    with io.NativeStampBatch(root) as batch:
        assert api.proofs.fingerprint(*args, batch) == expected
        side.write_text('{"is_template":true}')
        changed = api.proofs.fingerprint(*args, batch)
        assert changed and changed != expected
        assert changed == api.proofs.fingerprint(*args)
        path.write_text("another version")
        assert api.proofs.fingerprint(*args, batch) != changed
        assert batch.current()
        folder.rename(root / "old")
        folder.symlink_to(root / "old", target_is_directory=True)
        assert not batch.current()
    with io.NativeStampBatch(root) as fresh:
        assert fresh.stamp(path) is None
        assert fresh.stamp(root.parent / "external.md") is None
        assert fresh.stamp(root / ".." / "external.md") is None


def test_editor_prepares_online_sidecars_within_the_same_budget(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from backend.services.page_sidecar import sidecar_path_for
    from backend.utils import metadata_io as io

    root = tmp_path.resolve() / "vault"
    sidecar_path_for(root, "first").parent.mkdir(parents=True)
    ids = {root / f"{n}.md": str(n) for n in range(42)}
    for path, key in ids.items():
        path.write_text("note")
        sidecar_path_for(root, key).write_text("{}")
    sidecar_path_for(root, "0").write_bytes(b"x" * 131073)
    link = sidecar_path_for(root, "1")
    link.unlink()
    outside = tmp_path / "external"
    outside.touch()
    link.symlink_to(outside)
    ids[root / "2.md"] = "../external"
    calls = []

    def request(path, info, *, background):
        assert background
        calls.append(path)

    monkeypatch.setattr(io, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(io, "is_native_vault_file", lambda *args: True)
    monkeypatch.setattr(io, "is_cloud_placeholder", lambda path, info: path.suffix == ".json" or path.name == "3.md")
    monkeypatch.setattr(io.snapshots.reads, "request", request)
    monkeypatch.setattr(io.snapshots, "claim_snapshot", lambda *args, **kwargs: nullcontext())
    io.warm_cloud_notes(list(ids), root, page_ids=ids)
    assert calls == [root / "3.md", *(sidecar_path_for(root, str(n)) for n in range(3, 34))]


def test_identity_index_revalidates_evicted_note_and_sidecar_across_restarts(tmp_path, monkeypatch):
    import os
    from backend.services.page_sidecar import sidecar_path_for
    from backend.utils import metadata_io as io

    if os.name != "posix":
        pytest.skip("Directory-relative Darwin provider")
    root = tmp_path.resolve() / "vault"
    side = sidecar_path_for(root, "item")
    side.parent.mkdir(parents=True)
    path = root / "item.md"
    raw = {"id": "item", "table_id": "resources", "Title": "Old"}
    path.write_text(json.dumps(raw))
    page = SimpleNamespace(id="item", title="Old", path=str(path), metadata=raw, resolved_table_id="resources")
    deps = replace(_dependencies(root), page_snapshot=lambda: [page], find_page=lambda _: path)
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path / "private"))
    monkeypatch.setattr(io.sys, "platform", "darwin")
    # Simulate File Provider only in the vault. The private identity cache stays local.
    monkeypatch.setattr(io, "cloud_path", lambda p: p.is_relative_to(root))
    monkeypatch.setattr(io, "is_native_vault_file", lambda p, *args: p.is_relative_to(root))
    generations = {path.name: 8, side.name: 4}
    monkeypatch.setattr(io, "_darwin_generation", lambda fd, name: generations.get(name))
    evicted = set()
    monkeypatch.setattr(io, "is_cloud_placeholder", lambda p, info: p in evicted)
    calls = []

    def read(*args):
        calls.append(path)
        return dict(raw, Title="New" if generations[path.name] == 9 else "Old")

    monkeypatch.setattr(api, "_read_reference_path", read)

    def title():
        monkeypatch.setattr(api.proofs, "_verified", api.proofs.OrderedDict())
        return api.shelf(deps, "resources", fresh=True).books[0].title

    assert title() == "Old"
    # Same process, allocated note, unchanged stat and a stale v1 entry.
    from hashlib import sha256
    book = api.shelf(deps, "resources").books[0]
    props = deps.load_registry()["tables"][0].get("properties")
    schema = sha256(repr(("resources", props)).encode()).digest()
    old = api.proofs.fingerprint(root, path, "item", schema, repr(("Old", book.model_dump_json())))
    assert old
    api.proofs.remember(old)
    generations[path.name] = 9
    assert api.shelf(deps, "resources", fresh=True).books[0].title == "New"
    assert len(calls) == 2
    calls.clear()
    generations[path.name] = 8
    evicted.add(path)
    assert title() == "Old" and len(calls) == 0
    side.write_text("{}")
    evicted.add(side)
    assert title() == "Old" and len(calls) == 1
    assert title() == "Old" and len(calls) == 1
    generations[side.name] += 1
    assert title() == "Old" and len(calls) == 2
    generations[path.name] = 9
    assert title() == "New" and len(calls) == 3
    generations[path.name] = 0
    assert title() == "Old" and len(calls) == 4
    assert title() == "Old" and len(calls) == 5


def test_shelf_does_not_download_unresolved_notes_before_an_acquisition(tmp_path, monkeypatch):
    from backend.domains.vault.pages import index_service
    from backend.utils import metadata_io as io

    root = tmp_path.resolve() / "vault"
    (root / ".gnosi").mkdir(parents=True)
    path = root / "cold.md"
    entry = dict(id="cold", path=str(path), title="Cold", metadata={"id": "cold", "table_id": "resources"})
    monkeypatch.setattr(index_service, "get_available_page_entries", lambda _: [entry])
    monkeypatch.setattr(api.proofs, "fingerprint", lambda *args: None)
    monkeypatch.setattr(io, "warm_cloud_notes", lambda *a, **kw: pytest.fail("speculative download"))
    monkeypatch.setattr(api, "_read_reference_path", lambda *a: pytest.fail("opened a placeholder"))
    api._prepare_acquisition(_dependencies(root), "resources", root)
    assert not io.local_reads_only.get()


def test_onedrive_excludes_only_unchanged_unrelated_placeholders(tmp_path, monkeypatch):
    import os
    from backend.services.page_sidecar import sidecar_path_for
    from backend.utils import metadata_io as io

    if os.name != "posix":
        pytest.skip("Directory-relative Darwin provider")
    root = tmp_path.resolve() / "Library/CloudStorage/OneDrive-Test/vault"
    side = sidecar_path_for(root, "item")
    side.parent.mkdir(parents=True)
    side.write_text("{}")
    path = root / "item.md"
    raw = {"id": "item", "table_id": "resources", "Title": "Old", "Authors": "Writer",
           "ISBN": "9780140328721", "bookshop_editions": [
               dict(title="Translation", author="Writer", isbn="", vendor="Other", format="PDF", code="id1", year="")]}
    path.write_text(json.dumps(raw))
    page = SimpleNamespace(id="item", title="Old", path=str(path), metadata=raw, resolved_table_id="resources")
    deps = replace(_dependencies(root), page_snapshot=lambda: [page], find_page=lambda _: path)
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path / "private"))
    monkeypatch.setattr(io.sys, "platform", "darwin")
    # Simulate File Provider only in the vault. The private identity cache stays local.
    monkeypatch.setattr(io, "cloud_path", lambda p: p.is_relative_to(root))
    monkeypatch.setattr(io, "is_native_vault_file", lambda p, *args: p.is_relative_to(root))
    generations = {path.name: 8, side.name: 4}
    monkeypatch.setattr(io, "_darwin_generation", lambda fd, name: generations.get(name))
    cold = set()
    monkeypatch.setattr(api.proofs, "is_cloud_placeholder", lambda p, info: p in cold)
    calls = []

    def read(*args):
        calls.append(path)
        return raw.copy()

    monkeypatch.setattr(api, "_read_reference_path", read)

    def verify(title="Different", isbn="", code=""):
        calls.clear()
        edition = api.Edition(title=title, author="Writer", isbn=isbn, vendor="Other", format="PDF", code=code, year="")
        api.shelf(deps, "resources", fresh=True, edition=edition)
        return len(calls)

    assert verify() == 1
    # Retain only the original v2 proof to exercise migration after eviction.
    index = api.proofs.IdentityIndex(root)
    assert len(index.known) == 4
    from hashlib import sha256
    book = api.shelf(deps, "resources").books[0]
    props = deps.load_registry()["tables"][0].get("properties")
    schema = sha256(repr(("resources", props)).encode()).digest()
    with io.NativeStampBatch(root) as batch:
        evidence = api.proofs.content_evidence(root, path, "item", schema, repr(("Old", book.model_dump_json())), batch)
    assert evidence and evidence.exact in index.known
    api.proofs.save(index.path, {evidence.exact})
    cold.update([path, side])
    generations[path.name] += 1
    generations[side.name] += 1
    assert verify() == 0
    generations[path.name] += 10
    assert verify() == 0
    assert verify(title="OLD") == verify(title="Translation") == verify(code="id1") == verify(isbn="9780140328721") == 1
    cold.remove(path)
    generations[path.name] += 1
    assert verify() == 1
    cold.add(path)
    stamp = path.stat()
    other = root / "replacement"
    other.write_bytes(path.read_bytes())
    os.utime(other, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    other.replace(path)
    assert verify() == 1
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1000000000))
    assert verify() == 1
    path.write_text("changed size")
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1000000000))
    assert verify() == 1
    side.write_text('{"is_template": false}')
    assert verify() == 1
    generations[path.name] = 0
    assert verify() == 1


def test_shelf_only_opens_local_stubs_but_acquisition_verifies_cold_stubs(tmp_path, monkeypatch):
    from backend.utils import metadata_io as io

    root = tmp_path.resolve() / "vault"
    (root / ".gnosi").mkdir(parents=True)
    path = root / "cold.md"
    path.write_text(json.dumps({"id": "cold", "Title": "Current", "table_id": "resources"}))
    page = SimpleNamespace(id="cold", path=str(path), title="Cached", metadata={"id": "cold", "title": "Cached"},
                           resolved_table_id="resources")
    deps = replace(_dependencies(root), page_snapshot=lambda: [page], find_page=lambda _: path,
                   parse_frontmatter=lambda text, _: (json.loads(text), ""))
    monkeypatch.setattr(io, "is_cloud_placeholder", lambda p, info: p == path)
    monkeypatch.setattr(io, "is_native_vault_file", lambda *args: False)
    router = APIRouter()
    api.register(router, deps, lambda: "resources", asyncio.Lock())
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("ws", "user", "viewer", root)
    with TestClient(app) as client:
        assert client.get("/bookshop/shelf").json()["books"][0]["title"] == "Cached"
    assert not io.local_reads_only.get()
    assert api.shelf(deps, "resources", fresh=True).books[0].title == "Current"
    monkeypatch.setattr(io, "is_cloud_placeholder", lambda *args: False)
    assert api.shelf(deps, "resources").books[0].title == "Current"


def test_bookshop_only_contacts_explicit_catalogues(monkeypatch, tmp_path):
    from backend.api.literature_routes import router

    seen = []

    async def get(url, **options):
        seen.append(url)
        return b'{"docs":[]}', url, {}

    monkeypatch.setattr(bookshop.academic_connectors, "safe_get_bytes", get)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("ws", "user", "viewer", tmp_path)
    with TestClient(app) as client:
        for path in ("/api/vault/literature/bookshop", "/api/vault/literature/bookshop/search"):
            assert client.post(path, json={"query": "Book"}).json() == {"offers": [], "unavailable": []}
            assert client.post(path, json={"query": "Book", "sources": ["https://example.org"]}).status_code == 422
        assert seen == []
        response = client.post(path, json={"query": "Book", "sources": ["Open Library", "Open Library"]})
        assert response.status_code == 200
        assert seen == ["https://openlibrary.org/search.json"]
