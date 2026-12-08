from contextlib import nullcontext

import pytest

from backend.domains.llm_wiki.source_structure import bind_note_structure


def _source(origin_id, segment_id, page, kind="pdf"):
    return {"origin_id": origin_id, "kind": kind,
            "segments": [{"id": segment_id, "text": "The original text.", "locator": {"page": page}}]}


def _citation(origin_id, segment_id, page, quote="The original text."):
    return {"origin_id": origin_id, "segment_id": segment_id, "quote": quote, "locator": {"page": page}}


def test_pdf_page_prefers_the_primary_citation_and_other_locators_do_not_count():
    sources = [_source("pdf", "left", 11), _source("pdf", "right", 12),
               _source("web", "online", 1, "html")]
    notes = [
        {"source_segment_id": "right", "citations": [_citation("pdf", "left", 11), _citation("pdf", "right", 12)]},
        {"source_segment_id": "right", "citations": [_citation("pdf", "right", 13), _citation("pdf", "left", 11)]},
        {"source_segment_id": "right", "source_pdf_page": 999, "citations": [
            _citation("pdf", "right", 12, "invented"), _citation("web", "online", 1),
            _citation("pdf", "left", True), _citation("pdf", "left", 0)]},
    ]
    bind_note_structure(notes, sources)
    assert [note.get("source_pdf_page") for note in notes] == [12, 11, None]


@pytest.mark.parametrize("registered_type", ["number", "text"])
def test_page_role_binds_existing_numeric_field_or_keeps_conflicting_text_property(monkeypatch, registered_type):
    from backend.api import vault_routes as facade
    from backend.domains.llm_wiki.field_assignments import is_assignable
    from backend.domains.vault.knowledge import schema_service
    from backend.services.plugin_fields import bindings

    existing = {"id": "old-page", "name": "Pàgina", "type": registered_type}
    position = {"id": "order", "name": "Posició", "type": "number",
                "config": {"plugin_roles": {"llm-wiki": "position"}}}
    table = {"id": "brain", "properties": [existing, position]}
    registry = {"tables": [table], "views": []}
    saves = []
    monkeypatch.setattr(facade, "registry_mutation", nullcontext)
    monkeypatch.setattr(facade, "load_registry", lambda: registry)
    monkeypatch.setattr(facade, "_table_by_id", lambda _id: table)
    monkeypatch.setattr(facade, "save_registry", lambda value: saves.append(value))
    schema_service.ensure_brain_page_schema("brain", "ca")
    schema_service.ensure_brain_page_schema("brain", "ca")
    assert len(saves) == 1
    roles = schema_service._infer_brain_roles(table)
    page = next(prop for prop in table["properties"] if prop["id"] == roles["page"])
    assert roles["position"] == "order"
    assert page["type"] == "number"
    assert bindings(page).get("llm-wiki") == "page"
    assert not is_assignable(page)
    if registered_type == "number":
        assert page is existing
    else:
        assert page["name"] != existing["name"]
        assert bindings(existing) == {}
