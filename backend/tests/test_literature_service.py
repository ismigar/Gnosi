import asyncio
import inspect
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.domains.literature import repositories as literature_repositories
from backend.domains.literature import search as literature_search
from backend.domains.literature import storage as literature_storage
from backend.domains.literature import sync as literature_sync
from backend.services import academic_connectors, literature_import_service, literature_service
from backend.services.literature_models import canonical_work
from backend.services.workspace_service import WorkspaceContext


@pytest.fixture()
def literature_env(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    local_data = tmp_path / "local-data"
    vault.mkdir()
    params = SimpleNamespace(paths={"VAULT": vault, "LOCAL_DATA": local_data})
    monkeypatch.setattr(literature_storage, "load_params", lambda strict_env=False: params)
    monkeypatch.setattr(literature_storage, "get_primary_vault_path", lambda: vault)
    monkeypatch.setattr(literature_repositories, "load_params", lambda strict_env=False: params)
    monkeypatch.setattr(literature_repositories, "_credential_value", lambda _key: "")
    monkeypatch.setattr(literature_search, "_credential_value", lambda _key: "")
    return vault


def test_empty_search_history_does_not_create_a_vault_directory(literature_env):
    assert literature_service.list_searches(literature_env, 5) == []
    assert not (literature_env / ".gnosi" / "literature").exists()


def test_configuration_is_vault_native_and_credentials_are_not_persisted(literature_env):
    saved = literature_service.save_config(literature_env, {
        "contact_email": "research@example.org",
        "source_defaults": {"crossref": False},
        "hidden_sources": ["google-scholar"],
        "credential": "must-not-be-saved",
    })
    assert saved["contact_email"] == "research@example.org"
    raw = (literature_env / ".gnosi" / "literature" / "repositories.json").read_text()
    assert "must-not-be-saved" not in raw
    assert literature_service.index_path(literature_env).is_relative_to(literature_env.parent / "local-data")


def test_catalog_loads_plugin_repositories_from_the_requested_vault(literature_env, monkeypatch):
    captured = []
    monkeypatch.setattr(literature_repositories, "_plugin_repositories", lambda vault_path: captured.append(vault_path) or [])

    literature_service.catalog(literature_env)

    assert captured == [literature_env]


def test_search_route_keeps_the_asgi_event_loop():
    from backend.api import literature_routes

    assert inspect.iscoroutinefunction(literature_routes.create_search)


def test_create_search_offloads_vault_reads_off_event_loop(literature_env, monkeypatch):
    from backend.api import literature_routes
    from backend.domains.literature import search as literature_search
    from backend.domains.literature.schemas import SearchRequest
    from backend.services import academic_connectors
    from backend.utils import metadata_io

    on_loop_during_io: list[tuple[str, bool]] = []
    real_catalog = literature_search.catalog
    real_load_config = literature_search.load_config
    real_read_search = literature_search._read_search
    real_write_search = literature_search._write_search

    def spy_catalog(vault_path):
        on_loop_during_io.append(("catalog", metadata_io._on_event_loop()))
        return real_catalog(vault_path)

    def spy_load_config(vault_path):
        on_loop_during_io.append(("load_config", metadata_io._on_event_loop()))
        return real_load_config(vault_path)

    def spy_read_search(vault_path, search_id):
        on_loop_during_io.append(("read_search", metadata_io._on_event_loop()))
        return real_read_search(vault_path, search_id)

    def spy_write_search(vault_path, search):
        on_loop_during_io.append(("write_search", metadata_io._on_event_loop()))
        return real_write_search(vault_path, search)

    async def fake_search_source(source_id, query, filters, limit, **kwargs):
        return [canonical_work(source_id, "work-1", title="Anxiety management")]

    monkeypatch.setattr(literature_search, "catalog", spy_catalog)
    monkeypatch.setattr(literature_search, "load_config", spy_load_config)
    monkeypatch.setattr(literature_search, "_read_search", spy_read_search)
    monkeypatch.setattr(literature_search, "_write_search", spy_write_search)
    monkeypatch.setattr(academic_connectors, "search_source", fake_search_source)

    async def run():
        context = WorkspaceContext("workspace", "researcher", "viewer", literature_env, ["read"])
        payload = SearchRequest(query="anxiety treatment", source_ids=["crossref"])
        response = await literature_routes.create_search(payload, context)
        task = literature_search._SEARCH_TASKS.get(response.id)
        assert task is not None
        await task
        return response

    created = asyncio.run(run())
    finished = literature_service.get_search(literature_env, created.id)
    assert finished["state"] == "completed"
    assert finished["result_count"] == 1
    assert on_loop_during_io
    assert all(not on_loop for _, on_loop in on_loop_during_io), on_loop_during_io


def test_membership_annotation_works_before_resources_table_is_configured(literature_env, monkeypatch):
    from backend.api import vault_routes

    monkeypatch.setattr(literature_import_service, "get_primary_vault_path", lambda: literature_env)
    monkeypatch.setattr(vault_routes, "get_reference_table_id", lambda: None)
    context = WorkspaceContext("workspace", "researcher", "viewer", literature_env, ["read"])
    work = canonical_work("crossref", "one", title="Open science")

    annotated = literature_import_service.mark_resource_membership([work], context)

    assert annotated[0]["in_resources"] is False
    assert annotated[0]["resource_id"] is None


def test_oai_index_uses_fts_and_applies_date_filters(literature_env):
    first = canonical_work("dialnet-articles", "one", title="Open science education", authors=["Riu, Ada"], year=2024)
    second = canonical_work("dialnet-articles", "two", title="Open science archives", authors=["Riu, Ada"], year=2018)
    with literature_service._connect_index(literature_env) as connection:
        literature_service._upsert_oai_page(connection, "dialnet-articles", {"works": [first, second], "deleted": []})
        connection.commit()
    rows = literature_service.search_oai_index(literature_env, "dialnet-articles", "open science", {"date_from": 2020}, 10)
    assert [row["title"] for row in rows] == ["Open science education"]
    with literature_service._connect_index(literature_env) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "literature_0001"


def test_oai_tombstone_removes_record_and_fts_entry(literature_env):
    work = canonical_work("dialnet-theses", "oai:test:1", title="Research methods", authors=["Riu, Ada"], year=2020)
    with literature_service._connect_index(literature_env) as connection:
        literature_service._upsert_oai_page(connection, "dialnet-theses", {"works": [work], "deleted": []})
        literature_service._upsert_oai_page(connection, "dialnet-theses", {"works": [], "deleted": ["oai:test:1"]})
        connection.commit()
    assert literature_service.search_oai_index(literature_env, "dialnet-theses", "research methods", {}, 10) == []


def test_progressive_search_preserves_results_when_one_source_fails(literature_env, monkeypatch):
    received_queries = {}

    async def fake_search(source_id, source_query, *_args, **_kwargs):
        await asyncio.sleep(0)
        received_queries[source_id] = source_query
        if source_id == "datacite":
            raise academic_connectors.ConnectorError("Quota reached", retry_after=30)
        return [canonical_work(source_id, "one", title="Shared evidence", authors=["Riu, Ada"], year=2024, identifiers={"doi": "10.1000/shared", "isbn13": [], "provider": {}})]

    async def exercise():
        monkeypatch.setattr(academic_connectors, "search_source", fake_search)
        created = literature_service.start_search(
            literature_env, query="shared evidence", filters={}, source_ids=["crossref", "datacite"],
            source_queries={"crossref": '"shared evidence" AND review', "ignored": "secret"},
            ai_audits=[{"operation": "query_strategy", "model": "configured-model", "cost": None}], limit_per_source=5,
        )
        task = literature_service._SEARCH_TASKS[created["id"]]
        await task
        return literature_service.get_search(literature_env, created["id"], limit=20)

    finished = asyncio.run(exercise())
    assert finished["state"] == "completed"
    assert len(finished["results"]) == 1
    assert finished["source_status"]["crossref"]["state"] == "completed"
    assert finished["source_status"]["datacite"]["retry_after"] == 30
    assert finished["counts"]["raw_occurrences"] == 1
    assert finished["counts"]["duplicates_removed"] == 0
    assert finished["exact_queries"]["crossref"]["original_query"] == "shared evidence"
    assert finished["exact_queries"]["crossref"]["effective_query"] == '"shared evidence" AND review'
    assert received_queries == {"crossref": '"shared evidence" AND review', "datacite": "shared evidence"}
    assert "ignored" not in finished["source_queries"]
    assert finished["ai_audits"][0]["operation"] == "query_strategy"
    literature_service.append_search_ai_audit(literature_env, finished["id"], "rerank", {"model": "local", "cost": 0})
    assert literature_service.get_search(literature_env, finished["id"])["ai_audits"][-1] == {"operation": "rerank", "model": "local", "cost": 0}
    assert finished["exact_queries"]["datacite"]["requests"] == []


@pytest.mark.parametrize(("allowed_sources", "provider"), [(None, "semantic-scholar"), ({"openalex"}, "openalex")])
def test_citation_discovery_deduplicates_neighbors_and_preserves_query_audit(
    literature_env, monkeypatch, allowed_sources, provider,
):
    seed = canonical_work("crossref", "seed", title="Seed", identifiers={"doi": "10.1000/seed", "isbn13": [], "provider": {}})
    neighbor = canonical_work("semantic-scholar", "one", title="Neighbor", identifiers={"doi": "10.1000/neighbor", "isbn13": [], "provider": {}})

    async def fake_neighbors(_seeds, _direction, _limit, key):
        assert key == {"semantic-scholar": "semantic_scholar_api_key", "openalex": "openalex_api_key"}[provider]
        return [neighbor, neighbor]

    monkeypatch.setattr(literature_search, "_credential_value", lambda key: key)
    monkeypatch.setattr(academic_connectors, "semantic_scholar_neighbors", fake_neighbors)
    monkeypatch.setattr(academic_connectors, "openalex_neighbors", fake_neighbors)
    result = asyncio.run(literature_service.discover_citation_neighbors(
        literature_env, [seed], direction="both", limit_per_seed=5, allowed_sources=allowed_sources,
    ))
    assert result["provider"] == provider
    assert len(result["works"]) == 1
    assert result["counts"] == {"raw_occurrences": 4, "unique_works": 1, "duplicates_removed": 3, "possible_duplicate_pairs": 0}
    assert result["exact_queries"][provider]["provider_syntax"] == ["backward", "forward"]


def test_repository_history_snapshot_keeps_used_name(literature_env, monkeypatch):
    monkeypatch.setattr(academic_connectors, "validate_public_https_url", lambda value: value)
    custom = literature_service.save_repository(literature_env, {
        "name": "Institutional Archive", "kind": "oai", "base_url": "https://repository.example/oai",
        "metadata_prefix": "oai_dc", "set": "", "sync_mode": "incremental", "tombstones": True,
        "default_enabled": True, "query_parameter": "q", "limit_parameter": "limit", "results_path": "results",
        "pagination": "none", "static_filters": {}, "mapping": {},
    })
    snapshot = next(item for item in literature_service.catalog(literature_env) if item["id"] == custom["id"])
    assert snapshot["name"] == "Institutional Archive"


def test_due_review_updates_are_durable_and_require_a_saved_strategy(literature_env, monkeypatch):
    from backend.services import literature_review_service

    monkeypatch.setattr(literature_review_service, "list_reviews", lambda: [
        {"id": "due", "configuration": {"schedule": {"enabled": True, "interval_days": 7, "strategy": {"query": "open science", "source_ids": ["crossref"]}}}},
        {"id": "disabled", "configuration": {"schedule": {"enabled": False, "strategy": {"query": "ignored"}}}},
        {"id": "missing", "configuration": {"schedule": {"enabled": True, "strategy": {}}}},
    ])
    queued = []
    monkeypatch.setattr(literature_service.durable_job_queue, "enqueue", lambda job_type, payload, **kwargs: queued.append((job_type, payload, kwargs)))
    assert literature_service.enqueue_due_review_updates(literature_env) == 1
    assert queued[0][0] == "academic_review_update"
    assert queued[0][1]["review_id"] == "due"


def test_daily_oai_sync_skips_first_harvest_and_queues_initialized_due_source(literature_env, monkeypatch):
    queued = []
    monkeypatch.setattr(literature_sync, "enqueue_sync", lambda _vault, source_id, full=False: queued.append((source_id, full)))

    assert literature_service.enqueue_due_syncs(literature_env) == 0

    completed = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    with literature_service._connect_index(literature_env) as connection:
        connection.execute(
            """INSERT INTO oai_sync_state(
                source_id,state,received_count,indexed_count,deleted_count,
                cancel_requested,updated_at,completed_at
            ) VALUES(?,?,?,?,?,?,?,?)""",
            ("dialnet-articles", "completed", 1, 1, 0, 0, completed, completed),
        )
        connection.commit()

    assert literature_service.enqueue_due_syncs(literature_env) == 1
    assert queued == [("dialnet-articles", False)]


def test_unpaywall_treats_404_as_not_found_and_returns_copy_on_enrichment(monkeypatch):
    from backend.domains.literature.connectors import dispatcher
    from backend.domains.literature.connectors.transport import ConnectorError

    work = canonical_work(
        "crossref",
        "10.1000/unindexed",
        title="Unindexed DOI work",
        identifiers={"doi": "10.1000/unindexed", "isbn13": [], "provider": {}},
    )

    async def missing_json(_url, **_kwargs):
        raise ConnectorError("The repository returned HTTP 404.", status_code=404)

    monkeypatch.setattr(academic_connectors, "safe_get_json", missing_json)
    unchanged = asyncio.run(dispatcher.enrich_unpaywall(work, "researcher@example.org"))
    assert unchanged is work

    async def found_json(_url, **_kwargs):
        return (
            {
                "is_oa": True,
                "best_oa_location": {
                    "url_for_landing_page": "https://oa.example.org/paper",
                    "url_for_pdf": "https://oa.example.org/paper.pdf",
                    "license": "cc-by",
                },
                "oa_locations": [
                    {
                        "url_for_landing_page": "https://oa.example.org/paper",
                        "url_for_pdf": "https://oa.example.org/paper.pdf",
                        "license": "cc-by",
                    }
                ],
            },
            "https://api.unpaywall.org/v2/10.1000/unindexed",
            {},
        )

    monkeypatch.setattr(academic_connectors, "safe_get_json", found_json)
    enriched = asyncio.run(dispatcher.enrich_unpaywall(work, "researcher@example.org"))
    assert enriched is not work
    assert enriched != work
    assert enriched["open_access"]["is_oa"] is True
    assert "unpaywall" in enriched["provenance"]["open_access"]
    assert "unpaywall" not in work["provenance"].get("open_access", [])
