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


def test_managed_resource_index_groups_editorial_notes_and_marks_both_levels(monkeypatch):
    entries = []
    sections = [
        SimpleNamespace(id=identifier, metadata={
            "llm_wiki_source_table_id": "source", "llm_wiki_resource_id": "book",
            "llm_wiki_section_path": path, "llm_wiki_section_order": order,
        })
        for identifier, path, order in [("chapter", "Capítol", [1]), ("sub", "Subapartat", [1, 1])]
    ]
    monkeypatch.setattr(llm_wiki_indices.llm_wiki_legacy_ports, "table_pages", lambda _id: sections)
    monkeypatch.setattr(llm_wiki_storage, "index_page_metadata", lambda row: row.metadata)
    monkeypatch.setattr(reading_section_index, "published_citations", lambda table, resource, segments: {
        "child": dict(page=6, snapshot="snap", segment="seg", origin="origin"),
    } if table == "source" and resource == "book" and "child" in segments else {})
    monkeypatch.setattr(llm_wiki_indices, "_upsert_managed_page", lambda *args, **kwargs: entries.append(args) or {})

    def note(identifier, title, state=None, relation=None, **extra):
        return SimpleNamespace(id=identifier, title=title, metadata={
            "llm_wiki_source_table_id": "source", "llm_wiki_resource_id": "book",
            "llm_wiki_section_id": "sub", "llm_wiki_section_ancestor_ids": ["chapter"],
            "llm_wiki_key": identifier, "Estat personalitzat": state, "Relació reanomenada": relation,
            **extra,
        })

    def prop(identifier, name, role, **config):
        return dict(id=identifier, name=name, config={"plugin_roles": {"llm-wiki": role}, **config})

    llm_wiki_indices._upsert_resource_index(
        "brain", "source", "book", [
            note("primary", "Idea principal", "Pilar", llm_wiki_review_status="pending"),
            note("child", "Idea complementària", "Apoyo", ["[[Idea principal|primary]]"], llm_wiki_review_status="pending"),
            note("orphan", "Complement orfe", "Suport", ["missing"]),
            note("unrelated", "Nota manual", parent_id="primary"),
            note("review", "Per revisar", "Pending review"),
            note("support-of-review", "Suport de la idea pendent", "Suport", ["review"]),
            note("stale", "Nota obsoleta", "Pilar", llm_wiki_stale=True),
            note("foreign", "Nota aliena", "Pilar", llm_wiki_resource_id="other"),
            note("child-stale", "Adreçada a nota obsoleta", "Suport", ["stale"]),
            note("child-foreign", "Adreçada a nota aliena", "Suport", ["foreign"]),
        ], {}, {"ui_locale": "ca-ES"}, {
            "selection": prop("selection", "Estat personalitzat", "editorial_selection",
                              plugin_option_values={"principal": "Pilar"}),
            "primary": prop("primary", "Relació reanomenada", "editorial_primary"),
            "section": {"id": "section", "relation_database_id": "sections", "config": {"source_sections": True}},
        },
    )
    _, _, role, key, content, metadata = entries[0]
    assert (role, key) == ("resource-index", "resource:source:book")
    assert metadata["llm_wiki_resource_id"] == "book"
    assert metadata["llm_wiki_source_table_id"] == "source"
    assert content.startswith("## Capítol\n\n### Subapartat\n\n")
    assert "Tria editorial" not in content
    assert "\n   - [[support-of-review|Suport de la idea pendent]]" in content
    lines = content.splitlines()
    parent_line = next(i for i, line in enumerate(lines) if "[[primary|Idea principal]]" in line)
    assert lines[parent_line].endswith(" (pendent de validació)")
    assert lines[parent_line + 1] == (
        "   - [[child|Idea complementària]] · "
        "[p. 6](gnosi-cite:?table=source&res=book&page=6&snapshot=snap&segment=seg&origin=origin) (pendent de validació)"
    )
    assert {line.partition(". ")[2] for line in lines if line[:1].isdigit()} == {
        "[[primary|Idea principal]] (pendent de validació)", "[[orphan|Complement orfe]]",
        "[[unrelated|Nota manual]]", "[[review|Per revisar]] (pendent de validació)",
        "[[child-stale|Adreçada a nota obsoleta]]", "[[child-foreign|Adreçada a nota aliena]]",
    }
