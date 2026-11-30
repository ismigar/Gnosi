import asyncio

import pytest
from fastapi import HTTPException

from backend.domains.literature import search
from backend.domains.literature.connectors.crossref import _crossref_work
from backend.domains.literature.connectors.graphs import _openalex_work
from backend.domains.literature.connectors.normalization import filter_works
from backend.domains.literature.study_metadata import is_retracted
from backend.services import academic_connectors
from backend.services.literature_models import canonical_work, deduplicate_works


def test_crossref_marks_the_original_work_and_preserves_notice_provenance():
    original = _crossref_work({
        "DOI": "10.1000/abc",
        "title": ["Original study"],
        "updated-by": [
            {"type": "correction", "source": "publisher"},
            {"type": "retraction", "source": "retraction-watch"},
            {"type": "retraction", "source": "publisher"},
        ],
    })
    notice = _crossref_work({
        "DOI": "10.1000/notice",
        "title": ["Retraction notice"],
        "relation": {"is-retraction-of": [{"id": "10.1000/abc"}]},
        "update-to": [{"type": "retraction", "DOI": "10.1000/abc"}],
    })

    assert is_retracted(original)
    assert original["retraction_sources"] == ["crossref:retraction-watch", "crossref:publisher"]
    assert notice["is_retracted"] is None


def test_openalex_reconstructs_abstract_and_preserves_retraction_and_oa_evidence():
    work = _openalex_work({
        "id": "https://openalex.org/W123",
        "display_name": "A report",
        "abstract_inverted_index": {"a": [2], "A": [0], "report.": [3], "is": [1]},
        "is_retracted": False,
        "pull_notice_works": [{"link_type": "retraction"}],
        "study_designs": [
            {"id": "https://openalex.org/study-designs/meta-analysis"},
            {"display_name": "Systematic Review"},
        ],
        "primary_location": {"landing_page_url": "https://journal.example/a", "is_oa": False},
        "best_oa_location": {"pdf_url": "https://university.example/a.pdf", "license": "cc-by"},
        "open_access": {"is_oa": True},
    })

    assert work["abstract"] == "A is a report."
    assert work["study_designs"] == ["meta-analysis", "systematic-review"]
    assert work["is_retracted"] is True
    assert work["locations"][0]["is_oa"] is False
    assert work["open_access"]["best_location"]["pdf_url"] == "https://university.example/a.pdf"


def test_europe_pmc_maps_documented_study_metadata(monkeypatch):
    async def fetch(*_, **__):
        return {
            "resultList": {"result": [{
                "id": "1234",
                "title": "Study",
                "source": "MED",
                "pubTypeList": {"pubType": ["Journal Article", "Randomized Controlled Trial"]},
                "meshHeadingList": {"meshHeading": [
                    {"descriptorName": "Humans"},
                    {"descriptorName": "Health"},
                ]},
                "isOpenAccess": "Y",
                "fullTextUrlList": {"fullTextUrl": [{
                    "availabilityCode": "OA", "documentStyle": "pdf", "url": "https://example.org/study.pdf",
                }]},
            }]}
        }, "https://www.ebi.ac.uk/", {}

    monkeypatch.setattr(academic_connectors, "safe_get_json", fetch)
    [work] = asyncio.run(academic_connectors.search_europe_pmc("study", {}, 10))
    assert work["study_designs"] == ["randomized-controlled-trial"]
    assert work["study_populations"] == ["humans"]
    assert work["open_access"]["best_location"]["pdf_url"] == "https://example.org/study.pdf"


def test_scholarly_filters_require_known_positive_metadata():
    work = canonical_work(
        "consensus", "test", title="Study", sample_size=75, study_duration_days=8,
        journal_quartile=1, study_countries=["ES"], study_populations=["humans"],
        study_designs=["randomized-controlled-trial"],
        publication={"container_title": "Journal of Science", "publisher": "Example University"},
    )
    unknown = canonical_work("crossref", "other", title="Unknown")
    filters = {
        "min_sample_size": 50,
        "max_study_duration_days": 10,
        "journal_quartile": 1,
        "study_country": "es",
        "study_population": "humans",
        "study_design": "randomized-controlled-trial",
        "journal": "journal of science",
        "publisher": "university",
        "exclude_retracted": True,
    }

    assert filter_works([unknown, work], filters) == [work]
    assert filter_works([work], {**filters, "min_sample_size": 100}) == []
    assert filter_works([unknown], {"exclude_retracted": True}) == [unknown]


def test_retraction_filter_checks_merged_study_and_hides_direct_result(monkeypatch):
    identifiers = {"doi": "10.1000/study"}
    known = canonical_work(
        "crossref", "study", title="Study", identifiers=identifiers,
        is_retracted=True, retraction_sources=["crossref:publisher"],
    )
    unmarked = canonical_work(
        "openalex", "study", title="Study", identifiers=identifiers, is_retracted=False,
        study_designs=["systematic-review"],
    )

    for source_order in ([known, unmarked], [unmarked, known]):
        [merged] = deduplicate_works(source_order)
        assert is_retracted(merged)
        assert merged["study_designs"] == ["systematic-review"]
        assert merged["provenance"]["is_retracted"] == ["crossref"]

    found = {"filters": {"exclude_retracted": True}, "results": [merged]}
    monkeypatch.setattr(search, "_read_search", lambda *_: found)
    assert search.get_search("synthetic", "search")["result_count"] == 0
    with pytest.raises(HTTPException) as error:
        search.get_search_result("synthetic", "search", merged["id"])
    assert error.value.status_code == 404


def test_source_merging_filters_out_retractions_without_discarding_provider_occurrences(tmp_path, monkeypatch):
    state = {
        "filters": {"exclude_retracted": True, "study_design": "systematic-review"},
        "query": "Synthetic review",
        "limit_per_source": 10,
        "source_status": {},
        "results": [],
    }
    identifiers = {"doi": "10.1000/review"}

    async def find(source_id, _query, filters, *_args, **_kwargs):
        assert "exclude_retracted" not in filters
        assert "study_design" not in filters
        return [canonical_work(
            source_id, "review", title="Synthetic review", identifiers=identifiers,
            study_designs=["systematic-review"] if source_id == "openalex" else [],
            is_retracted=True if source_id == "crossref" else None,
        )]

    async def exercise():
        for source_id in ["openalex", "crossref"]:
            await search._execute_source(
                tmp_path, "synthetic", source_id,
                {"id": source_id, "kind": "api", "available": True}, None, "",
            )
            if source_id == "openalex":
                assert len(search.visible_search_works(state)) == 1

    monkeypatch.setattr(search, "_read_search", lambda *_: state)
    monkeypatch.setattr(search, "_write_search", lambda *_: None)
    monkeypatch.setattr(search, "_credential_value", lambda _: "")
    monkeypatch.setattr(academic_connectors, "search_source", find)
    asyncio.run(exercise())

    assert search.visible_search_works(state) == []
    assert state["counts"]["returned_works"] == 0
    assert state["counts"]["duplicates_removed"] == 1
    assert is_retracted(state["results"][0])
