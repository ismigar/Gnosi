from backend.domains.literature.citation_map import build_map


def test_map_counts_common_prior_and_derivative_works_with_directed_edges():
    works = {key: {"id": key} for key in ("a", "b", "c", "foundation", "followup")}
    result = build_map(works, {"a", "b", "c"}, {"a"}, {
        ("a", "b"), ("a", "foundation"), ("b", "foundation"),
        ("followup", "a"), ("followup", "b"),
    })
    assert result["prior"] == [{"work": works["foundation"], "count": 2}]
    assert result["derivative"] == [{"work": works["followup"], "count": 2}]
    assert result["citations"] == [{"source": "a", "target": "b"}]
    assert result["similarity"] == [{
        "source": "a", "target": "b", "shared_references": 1, "shared_citers": 1,
    }]


def test_map_reuses_provider_identity_when_one_copy_lacks_doi():
    import asyncio

    from backend.domains.literature.citation_map import fetch_map

    a = {"id": "a-doi", "identifiers": {"doi": "10.1/a", "provider": {"openalex": "W1"}}}
    old_a = {"id": "a-old", "identifiers": {"provider": {"openalex": "https://openalex.org/W1"}}}
    b = {"id": "b", "identifiers": {"provider": {"openalex": "W2"}}}

    async def discover(seeds, direction, *_):
        if direction == "backward":
            return [b] if seeds == [a] else [old_a]
        return []

    _, result = asyncio.run(fetch_map([a], discover, "key", 25))
    assert {item["work"]["id"] for item in result["papers"]} == {"a-doi", "b"}
    assert len(result["citations"]) == 2
