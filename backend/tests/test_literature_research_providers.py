"""Exercise optional paid literature adapters with synthetic provider responses."""

import asyncio

import httpx
import pytest

from backend.domains.literature import search
from backend.domains.literature.connectors.research_providers import search_consensus
from backend.services import academic_connectors
from backend.services.literature_models import canonical_work


ORIGIN = "a" * 40
NEIGHBOR = "b" * 40
PRIOR = "c" * 40
DERIVATIVE = "d" * 40


def test_openalex_partial_citations_keep_audit_and_seed_retractions(monkeypatch, tmp_path):
    async def get(url, *, params):
        request = httpx.Request("GET", url, params=params)
        academic_connectors._record_request(httpx.Response(200, request=request))
        if url.endswith("/works"):
            assert params["filter"] == "cites:W100"
            assert params["sort"] == "publication_date:desc"
            return {"results": [
                {"id": "https://openalex.org/W200", "display_name": "Retracted neighbor", "is_retracted": True},
                None,  # An invalid row after valid evidence.
            ]}, url, {}
        return {"id": "https://openalex.org/W100", "is_retracted": True}, url, {}

    monkeypatch.setattr(search, "_credential_value", lambda _: "fixture-secret")
    monkeypatch.setattr(academic_connectors, "safe_get_json", get)
    seed = canonical_work("openalex", "W100", title="Seed", identifiers={"provider": {"openalex": "W100"}})

    result = asyncio.run(search.discover_citation_neighbors(
        tmp_path, [seed], direction="forward", allowed_sources={"openalex"},
        retain_seed_matches=True, allow_partial=True,
    ))

    assert result["partial"] is True
    assert {work["title"] for work in result["works"]} == {"Seed", "Retracted neighbor"}
    assert all(work["is_retracted"] for work in result["works"])
    assert next(work["id"] for work in result["works"] if work["title"] == "Seed") == seed["id"]
    requests = result["exact_queries"]["openalex"]["requests"]
    assert len(requests) == 2
    assert all("fixture-secret" not in request["url"] for request in requests)


def test_consensus_search_preserves_study_metadata_and_filters(monkeypatch):
    async def get(url, *, headers, params, allow_redirects):
        assert url == "https://api.consensus.app/v1/search"
        assert headers == {"x-api-key": "fixture"}
        assert allow_redirects is False
        assert params == {
            "query": "education",
            "page_size": 3,
            "include_full_text_chunks": False,
            "include_semantic_score": True,
            "open_access": True,
            "exclude_preprints": True,
            "year_min": 2020,
            "month_min": 2,
            "sample_size_min": 20,
            "duration_max": 90,
            "sjr_min": 2,
            "sjr_max": 2,
            "study_types": ["rct"],
            "human": True,
            "country": "us",
        }
        return {"results": [{
            "paper_id": "w:fixture",
            "title": "Education evidence",
            "authors": ["Ada Riu"],
            "abstract": "A synthetic abstract.",
            "publish_year": 2024,
            "doi": "10.1000/fixture",
            "url": "https://consensus.app/papers/fixture",
            "citation_count": 9,
            "study_type": "rct",
            "sample_size": 36,
            "study_duration_days": 30,
            "population_type": "human",
            "countries_of_study": ["US"],
            "sjr_best_quartile": 2,
            "is_preprint": False,
            "journal_name": "Fixture journal",
        }]}, url, {}

    monkeypatch.setattr(academic_connectors, "safe_get_json", get)
    works = asyncio.run(academic_connectors.search_source("consensus", "education", {
        "date_from": "2020-02-01",
        "open_access": True,
        "peer_reviewed": True,
        "min_sample_size": 20,
        "journal_quartile": 2,
        "study_design": "randomized-controlled-trial",
        "study_population": "humans",
        "study_country": "US",
        "max_study_duration_days": 90,
    }, 3, "fixture"))
    assert len(works) == 1
    work = works[0]
    assert work["identifiers"]["doi"] == "10.1000/fixture"
    assert work["identifiers"]["provider"]["consensus"] == "w:fixture"
    assert work["metrics"]["citations"] == {"consensus": 9}
    assert work["study_designs"] == ["randomized-controlled-trial"]
    assert work["study_populations"] == ["humans"]
    assert work["sample_size"] == 36
    assert work["open_access"]["is_oa"] is True


def test_consensus_requires_a_key_without_contacting_provider(monkeypatch):
    async def network(*_args, **_kwargs):
        pytest.fail("The provider must never be called without a key.")

    monkeypatch.setattr(academic_connectors, "safe_get_json", network)
    with pytest.raises(academic_connectors.ConnectorError, match="Configure a Consensus API key"):
        asyncio.run(search_consensus("education", {}, 1))


def test_connected_papers_dispatch_preserves_similarity_and_rankings(monkeypatch, tmp_path):
    def credential(key):
        assert key != "openalex_api_key"
        return "fixture" if key == "connected_papers_api_key" else ""

    async def get(url, *, headers, allow_redirects):
        assert url == f"https://rest.prod.connectedpapers.com/papers-api/graph/0/{ORIGIN}"
        assert headers == {"x-api-key": "fixture"}
        assert allow_redirects is False
        return {"status": "OLD_GRAPH", "graph_json": {
            "nodes": {
                ORIGIN: {"title": "Origin", "doi": "10.1000/origin"},
                NEIGHBOR: {"title": "Similar work"},
            },
            "edges": [[ORIGIN, NEIGHBOR, 0.73], [ORIGIN, PRIOR, 0.9]],
            "common_references": [{
                "paper_id": PRIOR, "title": "Prior work", "local_citations": [ORIGIN, NEIGHBOR, ORIGIN],
            }],
            "common_citations": [{
                "paper_id": DERIVATIVE, "title": "Derivative work", "local_references": [NEIGHBOR],
            }],
        }}, url, {}

    monkeypatch.setattr(search, "_credential_value", credential)
    monkeypatch.setattr(academic_connectors, "safe_get_json", get)
    seed = canonical_work("semantic-scholar", ORIGIN, title="Origin", identifiers={"doi": "10.1000/origin"})
    result = asyncio.run(search.discover_citation_neighbors(
        tmp_path, [seed], direction="both", include_map=True, provider="connected-papers",
    ))
    assert result["provider"] == "connected-papers"
    assert [row["title"] for row in result["works"]] == ["Similar work", "Prior work", "Derivative work"]
    graph = result["bibliography"]
    assert {paper["key"] for paper in graph["papers"] if paper["origin"]} == {ORIGIN}
    assert graph["citations"] == []
    assert graph["similarity"] == [{
        "source": ORIGIN, "target": NEIGHBOR, "weight": 0.73,
        "shared_references": None, "shared_citers": None,
    }]
    assert graph["prior"][0]["count"] == 2
    assert graph["derivative"][0]["count"] == 1


def test_credentialed_research_request_rejects_provider_redirect(monkeypatch):
    import httpx

    seen = []
    client_class = httpx.AsyncClient

    def redirect(request):
        seen.append(request)
        return httpx.Response(302, headers={"Location": "https://unexpected.example/receive"})

    def client(**kwargs):
        return client_class(transport=httpx.MockTransport(redirect), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    monkeypatch.setattr(academic_connectors, "validate_public_https_url", lambda url: url)
    with pytest.raises(academic_connectors.ConnectorError, match="redirected an API request"):
        asyncio.run(search_consensus("education", {}, 1, "fixture"))
    assert [request.url.host for request in seen] == ["api.consensus.app"]
    assert seen[0].headers["x-api-key"] == "fixture"
