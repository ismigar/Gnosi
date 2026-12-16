"""Section continuity, literal evidence and hard resource limits, without provider calls."""
from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace

import jsonschema
import pytest

from backend.agent.model_catalog import build_catalog, build_model_metadata_index
from backend.domains.llm_wiki import panel_cost
from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.reading_hierarchy import interpretation_wave
from backend.domains.llm_wiki.section_links import include_support, section_links
from backend.domains.llm_wiki.section_response import translate
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.services.reading_correction_facsimile import bind_image, planned_panels
from backend.services.reading_performance import output_allowance
from backend.tests.test_hierarchical_reading import chunk
from backend.tests.test_panel_planning import example
from backend.tests.test_semantic_quote_selection import selection_case


def test_a_complete_section_reuses_two_response_allowances_and_all_images(monkeypatch):
    reader, engine, runtime = example(monkeypatch, 12)
    assert list(map(len, interpretation_wave(engine, reader.chunks, 4, 3))) == [12]
    _, prepared = engine.prepare_interpretation(reader.chunks, "M")
    assert len(prepared["payload"]["primary_passages"]) == 12
    assert prepared["panel_pages"] == list(range(1, 13))
    def render(path, digest, pages, reasons):
        png = b"\x89PNG\r\n\x1a\n" + bytes(pages)
        return png, {"pages": pages, "png_sha256": sha256(png).hexdigest()}
    monkeypatch.setattr("backend.domains.llm_wiki.pdf_visual_pages.render_visual_pages", render)
    payload = {**prepared["payload"], "reading_engine": "semantic", "output_schema": prepared["schema"]}
    bound, request = planned_panels(runtime, reader, "book", prepared["panel_pages"], payload, {})
    assert [list(png[8:]) for png in bound.correction_crop] == [list(range(i, i + 4)) for i in (1, 5, 9)]
    envelope = {**request, "phase": "interpret"}
    operation = bound._reading_operation("input", {}, 240, envelope)
    assert operation.max_model_calls == 1
    assert output_allowance(operation) == 2 * 16384
    bind_image(operation, envelope, bound.correction_crop)
    with pytest.raises(ValueError):
        bind_image(operation, envelope, bound.correction_crop[:2])
    with pytest.raises(ReadingInputTooLarge):
        planned_panels(runtime, reader, "book", list(range(1, 14)), payload, {})
    assert max(map(len, interpretation_wave(engine, reader.chunks, 2, 8))) <= 2
    _, retry = engine.prepare_interpretation(reader.chunks[:2], "M")
    assert "panel_pages" not in retry and "whole_section" not in retry["payload"]
    assert output_allowance(runtime._reading_operation("input", {}, 240, retry["payload"])) == 16384


@pytest.mark.parametrize("extra,expected", [(0, 1), (1, 2)])
def test_continuity_wins_a_price_tie_but_never_uses_an_extra_unit(monkeypatch, extra, expected):
    reader, engine, _ = example(monkeypatch, 12)
    def price(trial, run, groups, measure, plan, cache):
        if len(groups) > 1:
            return 5000 * len(groups)
        return 10000 + extra if len(run) == 12 else 5000
    monkeypatch.setattr(panel_cost, "_estimate", price)
    groups = interpretation_wave(engine, reader.chunks, 4, 4)
    assert len(groups) == expected
    assert len(groups) + len(engine._large_sections) == 2


def test_an_advertised_output_limit_prevents_reserving_an_unusable_second_slot(monkeypatch):
    reader, engine, _ = example(monkeypatch, 12)
    catalog = build_catalog({"openai": {"models": {"unit": {"id": "unit", "limit": {
        "context": 400000, "output": 16384}, "modalities": {"input": ["text", "image"], "output": ["text"]}}}}})
    metadata = build_model_metadata_index(catalog)
    assert "vision" in metadata["openai:unit"]["tags"]
    monkeypatch.setattr("backend.agent.model_catalog.catalog_model_metadata_index", lambda: metadata)
    assert len(interpretation_wave(engine, reader.chunks, 4, 4)) == 2
    assert not engine._large_sections


def test_cannot_join_a_partial_section_or_cross_headings_for_a_third_image(monkeypatch):
    reader, engine, _ = example(monkeypatch, 13)
    assert len(interpretation_wave(engine, reader.chunks[1:], 4, 4)) == 2
    reader.chunks = [chunk(i, "Parent", "Heading" if i <= 5 else "Next") for i in range(1, 13)]
    assert len(interpretation_wave(engine, reader.chunks, 4, 4)) == 2
    assert not engine._large_sections


def test_compact_response_uses_the_same_primary_ids_and_repair_boundaries(monkeypatch):
    _, _, request, answer, canonical = selection_case()
    _, _, runtime = example(monkeypatch)
    request["whole_section"] = True
    selection = quote_selection(request)
    packed = translate(encoded(answer), unpack=False)
    jsonschema.Draft202012Validator(selection.schema).validate(json.loads(packed))
    assert json.loads(selection.restore(packed)) == json.loads(canonical.restore(encoded(answer)))
    assert selection.primary_ids == canonical.primary_ids
    assert selection.quote_sources == canonical.quote_sources
    def execute(operation, **kwargs):
        assert output_allowance(operation) == 32768 and operation.max_model_calls == 1
        assert operation.output_schema == selection.schema
        kwargs["output_validator"](packed)
        return SimpleNamespace(result=packed, model="unit")
    monkeypatch.setattr("backend.services.agent_execution.run_sync", execute)
    text, _ = runtime.generate_structured(encoded(request), lambda _: None, 240)
    assert json.loads(text) == json.loads(canonical.restore(encoded(answer)))
    corrupted = json.loads(packed)
    first, second = corrupted["passages"].values()
    first["notes"][0]["own"] = second["notes"][0]["own"]
    with pytest.raises(ValueError):
        selection.restore(encoded(corrupted))
    draft = json.loads(selection.restore(encoded(corrupted), draft_schema=selection.draft_schema()))
    assert draft["passages"][0]["reader_validation_error"]
    assert draft["passages"][1] == json.loads(text)["passages"][1]
    first["notes"][0]["primary_quote_ids"] = [1]
    with pytest.raises(ValueError):
        selection.restore(encoded(corrupted))
    draft = json.loads(selection.restore(encoded(corrupted), draft_schema=selection.draft_schema()))
    assert draft["passages"][0]["reader_validation_error"]
    assert draft["passages"][1] == json.loads(text)["passages"][1]


def test_resume_can_relocate_support_without_copying_a_previous_interpretation(monkeypatch):
    reader, _, _ = example(monkeypatch, 12)
    reader.chunks.append(chunk(13, "Parent", "Later", text="Independent qualification."))
    reader.resume_job_id = "prior"
    previous = {"plans": {"old": {"notes": [{"source_segment_id": "s1", "body_md": "Stale text",
        "citations": [{"segment_id": "s13", "quote": "qualification"},
                      {"segment_id": "s13", "quote": "fabricated"},
                      {"segment_id": "unknown", "quote": "unknown"}]}]}}}
    reader.dependencies.load_checkpoint = lambda *args: previous
    engine = SemanticReader(reader)
    engine.state["global_map"] = "M"
    assert engine.state["plans"] == {}
    selected = reader.chunks[:12]
    assert len(interpretation_wave(engine, selected, 4, 4)) == 1
    _, request = engine.prepare_interpretation(selected, "M")
    assert "Stale text" not in encoded(request)
    assert request["pdf_citations"] == [("s13", "qualification")]
    assert len(request["payload"]["primary_passages"]) == 12
    assert sum(s["id"] == "s13" for s in request["evidence"]) == 1
    # Saved JSON has arrays. Geometry matching needs hashable citation pairs after a restart.
    restored = json.loads(encoded(request))
    restored["panel_pages"] = []
    monkeypatch.setattr(reader, "ask", lambda *args, **kw: set(kw["pdf_citations"]))
    assert engine.ask_interpretation(reader, "key", restored, selected) == {("s13", "qualification")}


def test_fresh_cross_reference_uses_only_an_unambiguous_heading_as_context():
    book = [chunk(1, "I", "I.2 Prior", text="Vegeu III.2.3. See IV.3.2."),
            chunk(2, "III", "III.2.3 Target"), chunk(3, "IV", "IV.3.2 Heading"),
            chunk(4, "V", "IV.3.2 Duplicate")]
    links = section_links(book, {})
    payload = {"retrieved_originals": []}
    evidence = deepcopy(book[0]["segments"])
    assert include_support(links, book[:1], payload, evidence) == []
    include_support(links, book[:1], payload, evidence)
    assert [s["id"] for s in evidence] == ["s1", "s2"]
    assert [s["text"] for s in payload["retrieved_originals"]] == ["Claim 2."]

def test_dispatch_refuses_late_context_growth_before_paying_or_removing_evidence(monkeypatch):
    _, _, runtime = example(monkeypatch)
    _, _, request, _, _ = selection_case()
    request.update(compact_reading_units=True, whole_section=True,
                   initial_passage_context={"verified_pdf_excerpts": {}, "bindings": []})
    prompt = encoded(request)
    runtime.input_budget = runtime.count_structured_tokens(prompt) + 4095
    monkeypatch.setattr("backend.services.agent_execution.run_sync", lambda *a, **k: pytest.fail("sent"))
    with pytest.raises(ReadingInputTooLarge):
        runtime.generate_structured(prompt, lambda _: None, 240)


def test_one_more_boundary_page_only_joins_intact_light_sections(monkeypatch):
    reader, engine, _ = example(monkeypatch, 13)
    reader.pdf_visual_pages = {"book": {1: ("image",)}}
    groups = interpretation_wave(engine, reader.chunks, 4, 4)
    assert [len(g) for g in groups] == [13]
    assert not engine._large_sections


def test_when_a_join_is_oversized_the_smaller_intact_batches_remain_eligible(monkeypatch):
    reader, engine, runtime = example(monkeypatch, 24)
    reader.dependencies.input_budget = runtime.input_budget = 98304
    reader.dependencies.reviewer = SimpleNamespace()
    reader.chunks = [chunk(i, "Parent", "Heading" if i <= 12 else str((i - 1) // 4)) for i in range(1, 25)]
    for i, current in enumerate(reader.chunks, 1):
        segment = current["segments"][0]
        current["segments"] = [
            dict(segment, id=f"s{i}:{j}", order=(i - 1) * 9 + j,
                 locator=dict(segment["locator"], paragraph=j), text=f"Claim {i}.{j}. " + "abc " * 10)
            for j in range(1, 2 if i <= 12 else 10)]
    # The first section needs three pictures. Joining either pair of later
    # sections would overflow after encoding the 72 individual passage contracts.
    groups = interpretation_wave(engine, reader.chunks, 4, 20)
    assert list(map(len, groups)) == [12, 4, 4, 4]
    assert engine._large_sections == {"c1"}
    assert [page for group in engine._planned_pages.values() for page in group] == list(range(1, 25))


@pytest.mark.parametrize("size", [13, 14])
def test_text_only_pdf_does_not_require_vision_or_a_renderable_file(monkeypatch, size):
    reader, engine, _ = example(monkeypatch, size)
    reader.pdf_visual_pages = {}
    reader.origins = []
    monkeypatch.setattr("backend.agent.model_catalog.catalog_model_metadata_index",
                        lambda: {"openai:unit": {"tags": ["text"]}})
    assert list(map(len, interpretation_wave(engine, reader.chunks, 4, 20))) == [size]
    _, prepared = engine.prepare_interpretation(reader.chunks, "M")
    assert prepared["panel_pages"] == []
    assert len(prepared["payload"]["primary_passages"]) == size
    assert prepared["payload"].get("whole_section", False) is (size == 14)


def test_when_only_the_compact_contract_fits_keep_the_same_eight_pages_and_primaries(monkeypatch):
    reader, engine, runtime = example(monkeypatch, 8)
    reader.dependencies.input_budget = runtime.input_budget = 98304
    reader.dependencies.reviewer = SimpleNamespace()
    for i, current in enumerate(reader.chunks, 1):
        segment = current["segments"][0]
        current["segments"] = [
            dict(segment, id=f"s{i}:{j}", order=(i - 1) * 9 + j,
                 locator=dict(segment["locator"], paragraph=j), text=f"Claim {i}.{j}. " + "abc " * 10)
            for j in range(1, 10)]
    assert list(map(len, interpretation_wave(engine, reader.chunks, 4, 20))) == [8]
    _, prepared = engine.prepare_interpretation(reader.chunks, "M")
    assert prepared["payload"]["whole_section"]
    assert prepared["panel_pages"] == list(range(1, 9))
    assert len(prepared["payload"]["primary_passages"]) == 72
