"""Embedded filters preserve the complete table contract for other consumers."""
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from backend.domains.vault.api import pages_queries
from backend.domains.vault.schemas.pages import PageInfo


def page(identifier, **metadata):
    return PageInfo(id=identifier, title=identifier, last_modified="2026-01-01", size=1, metadata=metadata)


@pytest.fixture
def client(monkeypatch):
    pages = [
        page("Àlpha", **{"📖 Font": ["book", "extra"]}),
        page("Beta", Font="other"),
        page("Gamma"),
        page("Template", is_template=True),
    ]

    def enrich(table_id, rows):
        assert table_id == "notes"
        rows[1].metadata["Status"] = "Active"

    deps = SimpleNamespace(get_pages_for_table=lambda table_id: pages, enrich_table_pages=enrich)
    monkeypatch.setattr(pages_queries, "_deps", lambda: deps)
    router = APIRouter()
    pages_queries.register_catalog_routes(router)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as session:
        yield session


URL = "/pages/by-table/notes"
BOOK = {"field": "Font", "operator": "equals", "value": "book"}
ACTIVE = {"field": "Status", "operator": "equals", "value": "active"}


def test_narrow_replace_and_remove_filter_without_mutating_the_table(client):
    def select(clauses):
        response = client.post(URL + "/candidates", json={"clauses": clauses})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        return [row["id"] for row in data["pages"]]

    assert select([[BOOK]]) == ["Àlpha", "Template"]
    assert select([[ACTIVE]]) == ["Beta", "Template"]
    assert select([[BOOK, ACTIVE]]) == ["Àlpha", "Beta", "Template"]
    assert select([[BOOK], [ACTIVE]]) == ["Template"]
    assert select([[dict(BOOK, field="title", operator="contains", value="alpha")]]) == ["Àlpha", "Template"]
    assert select([[dict(BOOK, operator="is_empty", value="")]]) == ["Gamma", "Template"]
    assert [row["id"] for row in client.get(URL).json()] == ["Àlpha", "Beta", "Gamma", "Template"]


@pytest.mark.parametrize("clauses", [[], [[]], [[BOOK] * 9], [[BOOK]] * 9,
                                     [[dict(BOOK, operator="eval")]], [[dict(BOOK, value="a" * 513)]]])
def test_query_is_bounded_and_typed(client, clauses):
    assert client.post(URL + "/candidates", json={"clauses": clauses}).status_code == 422


def test_standalone_filter_runs_after_visibility_and_keeps_templates_and_counts(client, monkeypatch):
    deps = pages_queries._deps()
    monkeypatch.setattr(deps, 'visible_table_pages', lambda table, rows: rows[:2], raising=False)
    url = URL + '/snapshot'
    def select(clauses):
        response = client.post(url, json={'clauses': clauses})
        assert response.status_code == 200
        data = response.json()
        assert (data['raw_count'], data['visible_count']) == (4, 2)
        assert [p['id'] for p in data['templates']] == ['Template']
        return [p['id'] for p in data['pages']]
    assert select([[ACTIVE]]) == ['Beta']
    assert select([[dict(BOOK, field='📖 Font')]]) == ['Àlpha']
    assert select([[BOOK]]) == []
    assert select([[dict(BOOK, field='title', value='Gamma')]]) == []
    assert select([]) == [p['id'] for p in client.get(url).json()['pages']]
    assert client.post(url, json={'clauses': [[BOOK]] * 9}).status_code == 422
