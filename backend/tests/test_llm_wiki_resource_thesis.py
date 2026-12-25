from pathlib import Path

import pytest

from backend.domains.llm_wiki import resource_thesis as thesis
from backend.domains.vault.knowledge import jobs_routes
from backend.services import llm_wiki

LINES = (
    "El método sirve para elaborar conocimiento, no solo para guardar información.",
    "Cada ficha desarrolla una idea que debe entenderse por separado.",
    "Al conectar las fichas se hacen visibles relaciones nuevas entre las ideas.",
    "Volver a las fichas facilita que esas relaciones orienten un texto propio.",
)
OUTPUT = "Detailed argument map.\n<resource-thesis>\n" + "\n".join(LINES) + "\n</resource-thesis>"


def test_accepts_only_explicit_short_plain_source_thesis():
    assert thesis.extract(OUTPUT) == LINES
    assert thesis.extract("A summary of editorial decisions") == ()
    assert thesis.extract(OUTPUT.replace(LINES[1], "- " + LINES[1])) == ()
    assert thesis.extract(OUTPUT.replace(LINES[1], "[[" + LINES[1] + "]]")) == ()
    assert thesis.extract(OUTPUT.replace(LINES[1] + "\n", "")) == ()
    assert thesis.extract(OUTPUT + "\nSome other text.") == ()
    assert thesis.extract(OUTPUT + OUTPUT) == ()


def test_managed_thesis_preserves_content_and_manual_edits():
    body = '# Notes\n\nAuthor content\n'
    first = thesis.update_body(body, LINES)
    assert first.endswith(body)
    assert thesis.update_body(first, LINES) == first
    second = ("El método no se reduce a guardar información.", *LINES[1:])
    updated = thesis.update_body(first, second)
    assert updated.endswith(body) and updated.count("<!-- gnosi:resource-thesis ") == 1
    assert second[0] in updated and LINES[0] not in updated
    manual = first.replace(LINES[0], "My own thesis, in my words.")
    assert thesis.update_body(manual, second) == manual
    assert thesis.update_body(body, ()) == body


def test_publication_passes_only_the_tagged_thesis_to_the_resource(monkeypatch):
    captured = []
    monkeypatch.setattr(llm_wiki.legacy_ports, "mark_resource_processed", lambda *args, **kwargs: captured.append(kwargs))
    monkeypatch.setattr("backend.services.plugin_events.emit", lambda *_: None)
    llm_wiki._on_ingest_success("source", "sources", {"summary": OUTPUT, "review_completed": True})
    llm_wiki._on_ingest_success("source", "sources", {"summary": OUTPUT, "review_completed": True, "published_with_warnings": True})
    llm_wiki._on_ingest_success("source", "sources", {"summary": "Only the private argument map"})
    assert captured == [{"source_table_id": "sources", "thesis": LINES}, {}, {}]


@pytest.mark.parametrize("concurrent_edit", [False, True])
def test_native_resource_update_refuses_a_changed_page_revision(monkeypatch, tmp_path: Path, concurrent_edit: bool):
    path = tmp_path / "source.md"
    body = "Original authored text.\n"
    path.write_text(body)
    monkeypatch.setattr(jobs_routes._legacy, "find_page_path", lambda _: path)
    monkeypatch.setattr(jobs_routes._legacy, "get_active_vault_path", lambda: tmp_path)
    monkeypatch.setattr(jobs_routes._legacy, "parse_frontmatter", lambda raw, _: (
        {"id": "source", "table_id": "sources"}, raw))
    def ensure(_):
        if concurrent_edit:
            path.write_text("Concurrent text.\n")
    monkeypatch.setattr(jobs_routes, "ensure_llm_wiki_column", ensure)
    monkeypatch.setattr(jobs_routes._legacy, "_table_by_id", lambda _: {})
    monkeypatch.setattr(jobs_routes._legacy, "save_page_md", lambda _, __, text: path.write_text(text))
    monkeypatch.setattr(jobs_routes._legacy, "register_page_in_index", lambda _: None)
    saved = jobs_routes.mark_resource_processed("source", "2026-12-18", source_table_id="sources", thesis=LINES)
    assert saved is not concurrent_edit
    assert path.read_text() == ("Concurrent text.\n" if concurrent_edit else thesis.update_body(body, LINES))


def test_prefers_existing_metadata_abstract_and_extracts_source_abstract(monkeypatch, tmp_path: Path):
    existing_abstract = (
        "This paper evaluates how externalized note networks support long-term retention and synthesis "
        "in academic writing across three controlled cohorts of graduate researchers."
    )
    assert thesis.extract_from_metadata({"Abstract": existing_abstract}) == (existing_abstract,)
    source_origins: list[dict[str, object]] = [{
        "segments": [{
            "text": (
                "We examine whether structured note-taking improves conceptual transfer in higher education. "
                "Using longitudinal evidence from 120 students, we show that elaborative permanent notes "
                "outperform linear highlighting on delayed synthesis tasks."
            ),
            "locator": {"page": 1, "section_path": [{"key": "abs", "title": "Abstract"}]},
        }]
    }]
    extracted_source = thesis.extract_from_source(source_origins)
    assert len(extracted_source) == 1 and "structured note-taking" in extracted_source[0]

    # mark_resource_processed copies metadata Abstract before falling back to generated thesis
    path = tmp_path / "source.md"
    path.write_text("# Notes\n")
    monkeypatch.setattr(jobs_routes._legacy, "find_page_path", lambda _: path)
    monkeypatch.setattr(jobs_routes._legacy, "get_active_vault_path", lambda: tmp_path)
    monkeypatch.setattr(jobs_routes._legacy, "parse_frontmatter", lambda raw, _: (
        {"id": "source", "table_id": "sources", "Abstract": existing_abstract}, raw))
    monkeypatch.setattr(jobs_routes, "ensure_llm_wiki_column", lambda _: False)
    monkeypatch.setattr(jobs_routes._legacy, "_table_by_id", lambda _: {})
    monkeypatch.setattr(jobs_routes._legacy, "save_page_md", lambda _, __, text: path.write_text(text))
    monkeypatch.setattr(jobs_routes._legacy, "register_page_in_index", lambda _: None)
    assert jobs_routes.mark_resource_processed("source", "2026-12-25", source_table_id="sources", thesis=LINES) is True
    rendered = path.read_text()
    assert existing_abstract in rendered and LINES[0] not in rendered
    assert "  \n" not in rendered.split("<!-- /gnosi:resource-thesis -->")[0]

