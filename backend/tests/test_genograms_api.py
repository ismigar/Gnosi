"""Disposable Vault coverage of the real tables and canonical page mutations."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(isolated_validation_runtime, monkeypatch):
    from backend.api import vault_routes as vault
    from backend.services.context_vars import active_vault_path
    from backend.server import app
    root = isolated_validation_runtime / "vault"
    token = active_vault_path.set(root)
    monkeypatch.setattr(vault, "_load_plugins_state", lambda: {"schema_version": 2, "enabled_builtin": ["genograms"]})
    try:
        with TestClient(app, raise_server_exceptions=False) as api:
            yield api
    finally:
        active_vault_path.reset(token)


def test_setup_idempotent_and_canonical_mutations(client):
    first = client.post('/api/vault/genograms/prepare', json={'locale': 'ca'})
    assert first.status_code == 200, first.text
    setup = first.json()
    assert client.post('/api/vault/genograms/prepare', json={'locale': 'ca'}).json() == setup
    graph = client.post('/api/vault/genograms/graph', json={'table_id': setup['people_table_id']})
    assert graph.status_code == 200, graph.text
    fields = graph.json()['relations_fields']
    def person(title):
        result = client.post('/api/vault/pages', json={'title': title, 'content': '', 'metadata': {'table_id': setup['people_table_id']}})
        assert result.status_code == 200, result.text
        return result.json()['id']
    a, b = person('Mercè'), person('Mercè')
    assert a != b
    relation = client.post('/api/vault/pages', json={'title': 'Parent', 'content': '', 'metadata': {'table_id': setup['relations_table_id'], fields['kind']: 'parent', fields['source']: a, fields['target']: b}})
    assert relation.status_code == 200, relation.text
    rid = relation.json()['id']
    graph = client.post('/api/vault/genograms/graph', json={'table_id': setup['people_table_id'], 'view_id': setup['view_id'], 'config': {'root_id': b}})
    assert graph.status_code == 200, graph.text
    assert set(graph.json()['visible_ids']) == {a, b}
    assert not graph.json()['issues']
    cycle = client.post('/api/vault/pages', json={'title': 'Cycle', 'content': '', 'metadata': {'table_id': setup['relations_table_id'], fields['kind']: 'parent', fields['source']: b, fields['target']: a}})
    assert cycle.status_code == 422, cycle.text
    assert client.delete(f'/api/vault/pages/{a}').status_code == 409
    bad = client.patch(f'/api/vault/pages/{rid}', json={'metadata': {fields['target']: a}})
    assert bad.status_code == 422, bad.text
    assert client.delete(f'/api/vault/pages/{rid}').status_code == 200
    assert client.delete(f'/api/vault/pages/{a}').status_code == 200


def test_disabled_plugin_preserves_tables(client, monkeypatch):
    from backend.api import vault_routes as vault
    setup = client.post('/api/vault/genograms/prepare', json={}).json()
    monkeypatch.setattr(vault, '_load_plugins_state', lambda: {'schema_version': 2, 'enabled_builtin': []})
    assert client.post('/api/vault/genograms/graph', json={'table_id': setup['people_table_id']}).status_code == 409
    tables = client.get('/api/vault/tables').json()
    assert setup['people_table_id'] in {table['id'] for table in tables}


def test_status_tracks_existing_tables_and_deletion_without_recreating(client):
    assert client.get('/api/vault/genograms/status').json() == {'ready': False}
    assert client.get('/api/vault/tables').json() == []
    prepared = client.post('/api/vault/genograms/prepare', json={'locale': 'fr'}).json()
    assert client.get('/api/vault/genograms/status').json() == {'ready': True}
    # Names are user-editable; readiness follows table identity.
    renamed = client.put(f'/api/vault/tables/{prepared["people_table_id"]}', json={'name': 'Famille'})
    assert renamed.status_code == 200, renamed.text
    assert client.get('/api/vault/genograms/status').json() == {'ready': True}
    deleted = client.delete(f'/api/vault/tables/{prepared["relations_table_id"]}')
    assert deleted.status_code == 200, deleted.text
    assert client.get('/api/vault/genograms/status').json() == {'ready': False}
    assert prepared['relations_table_id'] not in {table['id'] for table in client.get('/api/vault/tables').json()}
    client.post('/api/vault/genograms/prepare', json={'locale': 'fr'})
    assert client.get('/api/vault/genograms/status').json() == {'ready': True}


def test_setup_and_status_follow_the_selected_vault(client, isolated_validation_runtime):
    vault_ids = []
    for name in ('first', 'second'):
        result = client.post('/api/vaults', json={
            'name': name, 'path': str(isolated_validation_runtime / name),
        })
        assert result.status_code == 200, result.text
        vault_ids.append(result.json()['id'])
    first, second = [{'X-Vault-ID': vault_id} for vault_id in vault_ids]
    prepared = client.post('/api/vault/genograms/prepare', headers=second, json={'locale': 'ca'})
    assert prepared.status_code == 200, prepared.text
    assert client.get('/api/vault/genograms/status', headers=first).json() == {'ready': False}
    assert client.get('/api/vault/genograms/status', headers=second).json() == {'ready': True}
    assert client.get('/api/vault/tables', headers=first).json() == []


def test_settings_can_prepare_a_disabled_target_without_enabling_its_graph(client, monkeypatch):
    from backend.api import vault_routes as vault
    monkeypatch.setattr(vault, '_load_plugins_state', lambda: {'schema_version': 2, 'enabled_builtin': []})
    assert client.get('/api/vault/genograms/status').json() == {'ready': False}
    prepared = client.post('/api/vault/genograms/prepare', json={'locale': 'ca'})
    assert prepared.status_code == 200, prepared.text
    assert client.get('/api/vault/genograms/status').json() == {'ready': True}
    assert client.post('/api/vault/genograms/graph', json={'table_id': prepared.json()['people_table_id']}).status_code == 409


def test_renamed_fields_conversion_etags_and_saved_view_filter(client):
    from backend.domains.genograms.schema import field_id
    setup = client.post('/api/vault/genograms/prepare', json={'locale': 'ca'}).json()
    table = setup['people_table_id']
    graph = client.post('/api/vault/genograms/graph', json={'table_id': table}).json()
    fields = graph['people_fields']
    row = client.post('/api/vault/pages', json={'title': 'Gestació', 'metadata': {'table_id': table, fields['kind']: 'pregnancy'}, 'content': ''}).json()
    pid = row['id']
    old = client.post('/api/vault/genograms/graph', json={'table_id': table}).json()['people'][0]
    renamed = client.patch(f'/api/vault/tables/{table}/properties/{field_id("people", "birth_date")}', json={'name': 'Data personal'})
    assert renamed.status_code == 200, renamed.text
    changed = client.patch(f'/api/vault/pages/{pid}', json={'title': 'Mercè', 'metadata': {fields['kind']: 'person', 'Data personal': '2000'}, 'expected_etag': old['etag']})
    assert changed.status_code == 200, changed.text
    stale = client.patch(f'/api/vault/pages/{pid}', json={'title': 'Overwrite', 'expected_etag': old['etag']})
    assert stale.status_code == 409, stale.text
    updated = client.post('/api/vault/genograms/graph', json={'table_id': table}).json()['people'][0]
    assert updated['id'] == pid and updated['kind'] == 'person' and updated['birth_date'] == '2000'
    # Table selects use localized option labels even though the visual API uses codes.
    assert client.patch(f'/api/vault/pages/{pid}', json={'metadata': {fields['symbol']: 'Cercle'}}).status_code == 200
    current = client.post('/api/vault/genograms/graph', json={'table_id': table}).json()['people'][0]
    assert current['symbol'] == 'circle'
    view = {'id': setup['view_id'], 'table_id': table, 'name': 'Filtered', 'type': 'genogram', 'genogram': {'root_id': pid, 'positions': {pid: {'x': 23, 'y': 45}}}, 'filters': [{'field': 'title', 'operator': 'equals', 'value': 'Absent'}]}
    saved = client.post('/api/vault/views', json=view)
    assert saved.status_code == 200, saved.text
    filtered = client.post('/api/vault/genograms/graph', json={'table_id': table, 'view_id': setup['view_id']}).json()
    assert filtered['visible_ids'] == []
    assert filtered['config']['positions'][pid] == {'x': 23, 'y': 45}


def test_external_cycle_is_reported_without_rewriting_files(client):
    from backend.api import vault_routes as vault
    from backend.services.context_vars import active_vault_path
    from pathlib import Path
    import yaml
    setup = client.post('/api/vault/genograms/prepare', json={}).json()
    graph = client.post('/api/vault/genograms/graph', json={'table_id': setup['people_table_id']}).json()
    fields = graph['relations_fields']
    a, b = [client.post('/api/vault/pages', json={'title': title, 'metadata': {'table_id': setup['people_table_id']}, 'content': ''}).json()['id'] for title in ('A', 'B')]
    rows = []
    for source, target in ((a, b), (b, a)):
        # Create drafts through the API, then simulate a direct filesystem edit.
        rows.append(client.post('/api/vault/pages', json={'title': source, 'metadata': {'table_id': setup['relations_table_id']}, 'content': ''}).json()['id'])
    root = active_vault_path.get()
    originals = {}
    for rid, (source, target) in zip(rows, ((a, b), (b, a)), strict=True):
        paths = [p for p in Path(root).rglob('*.md') if f'id: {rid}' in p.read_text()]
        assert len(paths) == 1
        path = paths[0]
        meta, body = vault.parse_frontmatter(path.read_text(), path)
        meta.update({fields['kind']: 'parent', fields['source']: source, fields['target']: target})
        raw = '---\n' + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + '---\n' + body
        path.write_text(raw)
        originals[path] = raw
    result = client.post('/api/vault/genograms/graph', json={'table_id': setup['people_table_id'], 'config': {'root_id': a}})
    assert result.status_code == 200, result.text
    assert 'parent_cycle' in {issue['code'] for issue in result.json()['issues']}
    assert all(path.read_text() == raw for path, raw in originals.items())


def test_page_saves_ignore_timestamp_drift_but_protect_content_and_sidecar(client, isolated_validation_runtime):
    import os

    from backend.services.page_sidecar import sidecar_path_for, write_sidecar

    root = isolated_validation_runtime / "vault"
    created = client.post("/api/vault/pages", json={
        "title": "Original title", "content": "first body", "metadata": {"cover_manual": True},
    })
    assert created.status_code == 200, created.text
    page_id = created.json()["id"]
    url = f"/api/vault/pages/{page_id}"
    etag = client.get(url).json()["etag"]
    path = next(root.rglob("Original title.md"))
    stamp = path.stat()
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 100_000))
    assert path.stat().st_mtime_ns != stamp.st_mtime_ns

    renamed = client.patch(url, json={"title": "New title", "expected_etag": etag})
    assert renamed.status_code == 200, renamed.text
    etag = renamed.json()["etag"]
    assert client.get(url).json()["etag"] == etag

    path = next(root.rglob("New title.md"))
    stamp = path.stat()
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 100_000))
    saved = client.put(url, json={
        "title": "New title", "content": "first body", "metadata": {"cover_manual": True},
        "expected_etag": etag,
    })
    assert saved.status_code == 200, saved.text
    etag = saved.json()["etag"]
    assert client.get(url).json()["etag"] == etag

    stamp = path.stat()
    original = path.read_bytes()
    changed = original.replace(b"first body", b"other body")
    assert len(changed) == len(original) and changed != original
    path.write_bytes(changed)
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    stale = client.patch(url, json={"title": "Stale title", "expected_etag": etag})
    assert stale.status_code == 409, stale.text
    assert path.read_bytes() == changed

    etag = client.get(url).json()["etag"]
    assert sidecar_path_for(root, page_id).is_file()
    write_sidecar(root, page_id, {"cover_manual": False})
    stale = client.patch(url, json={"title": "Stale title", "expected_etag": etag})
    assert stale.status_code == 409, stale.text
    assert client.get(url).json()["metadata"]["cover_manual"] is False


def test_save_revision_matches_persisted_flags_when_sidecar_write_fails(client, monkeypatch):
    from backend.services import page_sidecar

    created = client.post("/api/vault/pages", json={
        "title": "Original title", "content": "body", "metadata": {"review_manual": True},
    })
    assert created.status_code == 200, created.text
    url = f'/api/vault/pages/{created.json()["id"]}'
    before = client.get(url).json()

    def fail_write(*_args, **_kwargs):
        raise OSError("Synthetic sidecar write failure")

    monkeypatch.setattr(page_sidecar, "safe_write_json", fail_write)
    saved = client.patch(url, json={
        "title": "Updated title", "metadata": {"another_manual": True},
        "expected_etag": before["etag"],
    })
    assert saved.status_code == 200, saved.text
    current = client.get(url).json()
    assert current["title"] == "Updated title"
    assert current["metadata"]["review_manual"] is True
    assert "another_manual" not in current["metadata"]
    assert saved.json()["etag"] == current["etag"]
