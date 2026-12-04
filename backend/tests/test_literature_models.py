from backend.services.literature_models import (
    canonical_work,
    clean_text,
    deduplicate_works,
    deterministic_key,
    normalize_arxiv,
    normalize_doi,
    normalize_isbn13,
)


def _work(provider, provider_id, *, title="Evidence synthesis", year=2024, author="Riu, Ada", **identifiers):
    return canonical_work(
        provider,
        provider_id,
        title=title,
        year=year,
        authors=[author],
        identifiers={"isbn13": [], "provider": {}, **identifiers},
        sources=[{"provider": provider, "provider_id": provider_id, "url": f"https://example.org/{provider_id}"}],
    )


def test_identifier_normalization_removes_resolvers_and_versions():
    assert normalize_doi("https://doi.org/10.1000/ABC.123.") == "10.1000/abc.123"
    assert normalize_arxiv("arXiv:2401.01234v3") == "2401.01234"
    assert normalize_isbn13("978-0-306-40615-7") == "9780306406157"


def test_provider_text_decodes_entities_before_removing_markup():
    assert clean_text("&lt;strong&gt;Open&amp;nbsp; science&lt;/strong&gt;") == "Open science"


def test_deterministic_key_uses_required_identifier_priority():
    work = _work("source", "one", doi="10.1000/test", pmid="12345", arxiv="2401.01234")
    assert deterministic_key(work) == "doi:10.1000/test"


def test_deduplication_merges_sources_and_keeps_provider_citation_counts():
    first = _work("crossref", "10.1000/test", doi="10.1000/test")
    first["abstract"] = "Longer abstract from Crossref."
    first["metrics"] = {"citations": {"crossref": 12}}
    second = _work("openaire", "record-2", doi="10.1000/TEST")
    second["metrics"] = {"citations": {"openaire": 9}}

    merged = deduplicate_works([first, second])

    assert len(merged) == 1
    assert {item["provider"] for item in merged[0]["sources"]} == {"crossref", "openaire"}
    assert merged[0]["metrics"]["citations"] == {"crossref": 12, "openaire": 9}


def test_conflicting_values_are_visible_with_field_provenance():
    first = _work("crossref", "10.1000/test", title="Primary title", doi="10.1000/test")
    second = _work("datacite", "10.1000/test", title="Conflicting title", doi="10.1000/test")

    merged = deduplicate_works([first, second])[0]

    assert {entry["provider"] for entry in merged["conflicts"]["title"]} == {"crossref", "datacite"}
    assert merged["provenance"]["title"] == ["crossref", "datacite"]


def test_fuzzy_matches_are_only_warnings_and_are_not_merged():
    first = _work("source-a", "a", title="A systematic review of open science practices", year=None, author="")
    second = _work("source-b", "b", title="A systematic review of open science practice", year=None, author="")

    results = deduplicate_works([first, second])

    assert len(results) == 2
    assert results[0]["possible_duplicates"][0]["result_id"] == results[1]["id"]


def test_reader_news_deduplicates_by_original_url_without_author_or_year():
    work = {
        "type": "newspaper-article", "title": "News",
        "locations": [{"landing_page_url": "https://example.test/news#section"}],
    }
    assert deterministic_key(work) == "url:https://example.test/news"
    assert deterministic_key({**work, "id": "reader:99"}) == deterministic_key(work)


def test_reader_news_maps_to_newspaper_resource_with_source_and_url():
    from backend.services.literature_import_service import work_to_zotero

    result = work_to_zotero({
        "type": "newspaper-article", "title": "News", "abstract": "Body",
        "dates": {"issued": "2026-09-15"},
        "publication": {"container_title": "Daily News"},
        "locations": [{"landing_page_url": "https://example.test/news"}],
    })
    assert result == {
        "itemType": "newspaperArticle", "title": "News", "abstractNote": "Body",
        "date": "2026-09-15", "publicationTitle": "Daily News",
        "url": "https://example.test/news",
    }


def test_bibliographic_metadata_merges_complementary_roles_and_preserves_conflicts():
    from backend.services.literature_models import merge_works
    left = canonical_work("crossref", "x", title="T", bibliography={"Editors": ["A"], "Edició": "2"}, dates={"issued": "2024-06-12"})
    right = canonical_work("openalex", "x", title="T", bibliography={"Traductors": ["B"], "Edició": "3"}, dates={"online": "2024-01"})
    merged = merge_works(left, right)
    assert merged["bibliography"]["Editors"] == ["A"]
    assert merged["bibliography"]["Traductors"] == ["B"]
    assert len(merged["conflicts"]["bibliography.Edició"]) == 2
    assert merged["dates"] == {"issued": "2024-06-12", "online": "2024-01"}


def test_canonical_work_normalizes_scalar_dates_and_publication_fields():
    from backend.domains.literature.schemas import LiteratureSearchResponse

    work = canonical_work(
        "hal",
        "hal-123",
        title="Historia comparada",
        dates={"issued": 2018, "online": ["2018-05-01", "2018-06-01"], "print": None},
        publication={
            "container_title": ["Revista de Historia"],
            "publisher": ["Instituto A", "Instituto B", "Instituto A"],
            "volume": 12,
            "issue": ["3", "4"],
            "pages": ["10-25"],
        },
    )

    assert work["year"] == 2018
    assert work["dates"] == {"issued": "2018", "online": "2018-05-01", "print": ""}
    assert work["publication"] == {
        "container_title": "Revista de Historia",
        "publisher": "Instituto A; Instituto B",
        "volume": "12",
        "issue": "3, 4",
        "pages": "10-25",
    }

    legacy_payload = {
        "id": "a" * 32,
        "state": "completed",
        "results": [
            {
                "id": "work-1",
                "title": "Legacy persisted work",
                "dates": {"issued": 2012, "online": "", "print": None},
                "publication": {
                    "container_title": "Journal",
                    "publisher": ["Universidad X"],
                    "volume": 7,
                    "issue": ["6"],
                    "pages": "1-10",
                },
                "possible_duplicates": [
                    {"result_id": "work-2", "title": "Legacy persisted work", "similarity": 0.98}
                ],
            }
        ],
    }
    validated = LiteratureSearchResponse.model_validate(legacy_payload)
    assert validated.results is not None
    assert validated.results[0].dates is not None
    assert validated.results[0].dates.issued == "2012"
    assert validated.results[0].dates.print is None
    assert validated.results[0].publication is not None
    assert validated.results[0].publication.publisher == "Universidad X"
    assert validated.results[0].publication.volume == "7"
    assert validated.results[0].publication.issue == "6"
