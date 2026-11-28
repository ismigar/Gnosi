import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.domains.literature import deep_review
from backend.domains.literature.open_full_text import parse_article
from backend.services import literature_ai_service
from backend.services.literature_models import canonical_work


def test_open_body_checks_identity_and_reuse_license():
    xml = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
      <front><article-meta><article-id pub-id-type="pmc">123</article-id>
      <permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
      </article-meta></front>
      <body><sec><title>Methods</title><p>We analyzed <italic>42</italic> subjects.</p></sec></body>
    </article>"""
    result = parse_article(xml, "PMC123")
    assert result["text"] == "Methods\n\nWe analyzed 42 subjects."
    with pytest.raises(HTTPException, match="does not match"):
        parse_article(xml, "PMC999")
    with pytest.raises(HTTPException, match="licence"):
        parse_article(xml.replace(b"/by/", b"/by-nc/"), "PMC123")

    misleading = xml.replace(
        b'<license xlink:href="https://creativecommons.org/licenses/by/4.0/"/>',
        b'<license><license-p>All rights reserved <ext-link xlink:href="https://creativecommons.org/licenses/by/4.0/">Example</ext-link></license-p></license>',
    )
    with pytest.raises(HTTPException, match="licence"):
        parse_article(misleading, "PMC123")

    journal_license = xml.replace(b'/by/', b'/by-nc/').replace(
        b'<front>',
        b'<front><journal-meta><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></journal-meta>',
    )
    with pytest.raises(HTTPException, match="licence"):
        parse_article(journal_license, "PMC123")


def test_model_can_extract_a_custom_column_only_from_a_pinned_quotation():
    field = "custom_" + "a" * 32
    works = [{"id": "a", "abstract": "No sample stated.", "verified_full_text": True, "full_text": "We enrolled 42 participants."}]
    data = {"cells": [
        {"id": "a", "field": field, "value": "42", "excerpt": "We enrolled 42 participants."},
        {"id": "a", "field": "outcome", "value": "Effective", "excerpt": "It was effective."},
    ]}
    cells = literature_ai_service._grounded_findings("extract", data, works, {field: "Enrollment"})["cells"]
    assert len(cells) == 1
    assert cells[0]["source_kind"] == "open_text"


@pytest.mark.parametrize("graph", ["excluded", "available", "failed", "seed-retracted"])
def test_deep_report_merges_searches_and_excludes_retractions_before_analysis(monkeypatch, graph):
    good = canonical_work("crossref", "good", title="Included", abstract="An abstract.")
    old = canonical_work("crossref", "old", title="Retracted", abstract="Old abstract.", identifiers={"doi": "10.1234/old"})
    retracted = {**old, "is_retracted": True}
    neighbor = canonical_work("openalex", "related", title="Related", abstract="A related abstract.")
    captured = []
    expansions = []

    def operation(operation, payload):
        if operation == "query_strategy":
            return {"result": {"boolean_query": "question AND population"}}
        if operation == "rerank":
            ids = [work["id"] for work in payload["works"]]
            assert ids in ([good["id"]], [good["id"], neighbor["id"]], [neighbor["id"]])
            return {"result": {"ranking": [{"id": identifier} for identifier in ids]}}
        captured.append(payload)
        return {"result": {"claims": []}, "audit": {}}

    async def discover(vault, seeds, *, limit_per_seed, allowed_sources, retain_seed_matches, allow_partial):
        expansions.append(seeds)
        assert allowed_sources == {"openalex"}
        assert limit_per_seed == 5
        assert retain_seed_matches and allow_partial
        if graph == "failed":
            raise HTTPException(502, "temporarily unavailable")
        related = [neighbor, old]
        if graph == "seed-retracted":
            related.append({**good, "is_retracted": True})
        return {"works": related, "exact_queries": {"openalex": {"original_query": "citations"}}, "partial": False}

    monkeypatch.setattr(deep_review.literature_service, "catalog", lambda *_: [
        {"id": source, "available": True, "automated": True, "enabled": True}
        for source in ("crossref", "openalex", "semantic-scholar")
    ])
    monkeypatch.setattr(deep_review.literature_service, "discover_citation_neighbors", discover)
    monkeypatch.setattr(deep_review.literature_ai_service, "run_operation", operation)
    monkeypatch.setattr(deep_review.literature_service, "start_search", lambda vault, **kwargs: {"id": kwargs["query"]})
    monkeypatch.setattr(deep_review, "_read_search", lambda vault, search_id, **kwargs: {
        "id": search_id,
        "state": "completed",
        "results": [good, old] if search_id == "question" else [retracted],
    })
    report = asyncio.run(deep_review.build_report(
        {"question": "question", "criteria": {}},
        ["crossref"] if graph == "excluded" else ["crossref", "openalex"], {},
        SimpleNamespace(vault_path="test", user_id="author"),
    ))
    expected = [good["id"], neighbor["id"]] if graph == "available" else [good["id"]]
    if graph == "seed-retracted":
        expected = [neighbor["id"]]
    assert [work["id"] for work in report["works"]] == expected
    assert bool(expansions) is (graph != "excluded")
    assert bool(report["citation_queries"]) is (graph in {"available", "seed-retracted"})
    assert report["partial"] is (graph == "failed")
    assert captured and len(report["search_ids"]) == 2


def test_client_metadata_cannot_certify_an_article_body(monkeypatch):
    from backend.api import literature_routes

    candidate = {
        "work": {"id": "study", "abstract": "Abstract", "full_text": "fabricated", "verified_full_text": True},
        "open_full_text": None,
    }
    monkeypatch.setattr(literature_routes.literature_review_service, "list_candidates", lambda *_: [candidate])
    found = literature_routes._review_selected_works("review", [{"id": "study"}], None, include_full_text=True)
    assert found == [{"id": "study", "abstract": "Abstract"}]
    candidate["open_full_text"] = {"text": "Licensed body"}
    found = literature_routes._review_selected_works("review", [{"id": "study"}], None, include_full_text=True)
    assert found[0]["full_text"] == "Licensed body"
    assert found[0]["verified_full_text"] is True



def test_deep_review_will_not_broaden_an_explicit_source_selection(monkeypatch):
    monkeypatch.setattr(deep_review.literature_service, "catalog", lambda *_: [
        {"id": "crossref", "available": True, "automated": True}
    ])
    with pytest.raises(HTTPException, match="selected academic source"):
        asyncio.run(deep_review.build_report(
            {"question": "question"}, ["unavailable"], {}, SimpleNamespace(vault_path="test"),
        ))
