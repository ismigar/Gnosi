from types import SimpleNamespace

from backend.domains.llm_wiki.reading_section_index import Reading, Section, render_sections
from backend.services import llm_wiki_indices, llm_wiki_storage, reading_section_index


def test_reading_index_sorts_numeric_pages_and_distinguishes_sections_with_same_title():
    sections = {
        "one": Section("one", "Carta primera", (1,)),
        "two": Section("two", "Carta segona", (2,)),
        "sub": Section("sub", "Conclusions", (1, 1)),
        "sub2": Section("sub2", "Conclusions", (2, 1)),
        "split": Section("split", "segona", (2, 0)),
    }
    def reading(title, ids, position, page):
        return Reading(f"[[{title}]]", ids, position, dict(page=page, snapshot="snap", segment="seg", origin="o"))
    content = render_sections([
        reading("Ten", ("one", "sub"), 1, 10),
        reading("Two B", ("one", "sub"), 4, 2),
        reading("Two A", ("one", "sub"), 3, 2),
        reading("Next", ("two", "sub2"), 5, 11),
        reading("Broken header", ("two", "split"), 6, 12),
        Reading("[[No heading]]", (), 8),
    ], sections, "resources", "book", "ca")
    assert content is not None
    assert content.index("Two A") < content.index("Two B") < content.index("Ten")
    assert [line.split(" · ")[0] for line in content.splitlines() if "[[" in line] == [
        "1. [[Two A]]", "2. [[Two B]]", "3. [[Ten]]", "1. [[Broken header]]",
        "1. [[Next]]", "1. [[No heading]]",
    ]
    assert content.count("### Conclusions") == 2
    assert "### segona" not in content
    assert content.index("## Carta primera") < content.index("## Carta segona") < content.index("## Sense apartat")
    assert "gnosi-cite:?table=resources&res=book&page=2&snapshot=snap&segment=seg&origin=o" in content


def test_resource_index_uses_persisted_relationship_and_published_locator(monkeypatch):
    entries = []
    section_prop = {"id": "section", "relation_database_id": "sections", "config": {"source_sections": True}}
    monkeypatch.setattr(llm_wiki_indices.llm_wiki_legacy_ports, "table_pages", lambda _id: [
        SimpleNamespace(id="parent", metadata={
            "llm_wiki_source_table_id": "source", "llm_wiki_resource_id": "book",
            "llm_wiki_section_path": "Carta primera", "llm_wiki_section_order": [1],
        }),
    ])
    monkeypatch.setattr(llm_wiki_storage, "index_page_metadata", lambda row: row.metadata)
    monkeypatch.setattr(reading_section_index, "published_citations", lambda table, resource, segments: {
        "note-key": dict(page=6, snapshot="snap", segment="seg", origin="origin"),
    } if (table, resource, segments) == ("source", "book", {"note-key": "seg"}) else {})
    monkeypatch.setattr(llm_wiki_indices, "_upsert_managed_page",
                        lambda *args, **kwargs: entries.append(args) or {})
    llm_wiki_indices._upsert_resource_index(
        "brain", "source", "book", [
            SimpleNamespace(id="n", title="Nota", metadata={
                "llm_wiki_section_id": "parent", "llm_wiki_key": "note-key",
                "llm_wiki_segment_id": "seg", "Posició": 1,
            }),
        ], {}, {"ui_locale": "ca"}, {"plain": {"id": "plain"}, "section": section_prop},
    )
    assert entries[0][4] == ("## Carta primera\n\n1. [[n|Nota]] · "
                             "[p. 6](gnosi-cite:?table=source&res=book&page=6&snapshot=snap&segment=seg&origin=origin)")


def test_published_citation_prefers_primary_pdf_and_scopes_snapshot(monkeypatch):
    monkeypatch.setattr(reading_section_index, "_published_checkpoint", lambda *_: (
        {"origins": [{"snapshot_id": "s", "kind": "pdf"}]},
        {"plan": {"notes": [{"managed_key": "n", "source_segment_id": "main", "citations": [
            {"snapshot_id": "s", "locator": {"page": 5}, "segment_id": "other", "origin_id": "o"},
            {"snapshot_id": "s", "locator": {"page": 7}, "segment_id": "main", "origin_id": "o"},
        ]}]}},
    ))
    assert reading_section_index.published_citations("t", "r", {"n": "main"}) == {
        "n": dict(page=7, snapshot="s", segment="main", origin="o"),
    }

def test_unstructured_pdf_keeps_the_page_and_unstructured_other_media_remains_flat():
    entry = Reading("[[note]]", (), 1, {"page": 8})
    assert render_sections([entry], {}, "sources", "book", "ca") == "## Sense apartat\n\n1. [[note]] · p. 8"
    assert render_sections([Reading("[[legacy]]", (), 1)], {}, "sources", "book", "ca") is None


def test_published_citations_handles_missing_checkpoint_and_null_collections(monkeypatch):
    from backend.services import llm_wiki_storage, reading_section_index

    monkeypatch.setattr(llm_wiki_storage, "load_manifest", lambda _t, _r: {"resource_id": "book", "source_table_id": "sources", "origins": None})
    monkeypatch.setattr(llm_wiki_storage, "load_checkpoint", lambda _j, _k: None)
    assert reading_section_index.published_citations("sources", "book", {"note:1": "seg-1"}) == {}

    monkeypatch.setattr(
        llm_wiki_storage,
        "load_manifest",
        lambda _t, _r: {"resource_id": "book", "source_table_id": "sources", "last_job_id": "job-1", "origins": [{"kind": "pdf", "snapshot_id": "snap-1", "content_hash": "h"}]},
    )
    monkeypatch.setattr(llm_wiki_storage, "load_checkpoint", lambda _j, _k: {"plan": {"notes": None}})
    monkeypatch.setattr(llm_wiki_storage, "load_source_snapshot", lambda _t, _r, _s: {"content_hash": "h", "segments": None})
    assert reading_section_index.published_citations("sources", "book", {"note:1": "seg-1"}) == {}
