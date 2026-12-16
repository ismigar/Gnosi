"""Offline checks for whole-section PDF interpretations and their price gate."""
import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import panel_cost
from backend.domains.llm_wiki.adaptive_sections import _panels
from backend.domains.llm_wiki.panel_planning import alternatives
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.reading_hierarchy import interpretation_wave
from backend.domains.llm_wiki.semantic_context import chunk_view
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.services.llm_wiki_reading_runtime import ReadingRuntime
from backend.services.reading_correction_facsimile import bind_image, planned_panels
from backend.tests.test_hierarchical_reading import chunk
from backend.tests.test_semantic_reading import setup


def example(monkeypatch, n=8):
    reader, calls, _ = setup(count=1)
    reader.chunks = [chunk(i, "Parent", "Heading", text=f"Distinct claim {i}.") for i in range(1, n + 1)]
    reader.origins = [{"origin_id": "book", "_annotation_pdf_path": "test.pdf", "_annotation_pdf_sha256": "a"}]
    reader.pdf_visual_pages = {"book": {i: ("image",) for i in range(1, n + 1)}}
    runtime = ReadingRuntime("unit", "openai", "unit", "", 200000, SimpleNamespace(behavior_resources=True))
    reader.dependencies.input_budget = 200000
    reader.dependencies.generate_structured = runtime.generate_structured
    reader.dependencies.count_tokens = runtime.count_tokens
    monkeypatch.setattr("backend.agent.model_catalog.catalog_model_metadata_index",
                        lambda: {"openai:unit": {"tags": ["vision"]}})
    engine = SemanticReader(reader)
    engine.state["global_map"] = "M"
    return reader, engine, runtime


def test_price_gate_retains_costlier_layout_as_fallback_only(monkeypatch):
    reader, engine, _ = example(monkeypatch)
    groups = interpretation_wave(engine, reader.chunks, 4, 3)
    assert list(map(len, groups)) == [8]
    assert engine._planned_pages == {"c1": list(range(1, 9))}
    monkeypatch.setattr(panel_cost, "_estimate", lambda e, r, g, m, plan, cache: 100 + int(bool(plan)))
    assert list(map(len, interpretation_wave(engine, reader.chunks, 4, 3))) == [4, 4]
    assert not engine._planned_pages
    assert max(map(len, interpretation_wave(engine, reader.chunks, 2, 4))) <= 2
    assert not engine._planned_pages


def test_gap_cannot_recombine_saved_work(monkeypatch):
    reader, engine, _ = example(monkeypatch, 9)
    remaining = reader.chunks[:4] + reader.chunks[5:]
    assert list(map(len, interpretation_wave(engine, remaining, 4, 3))) == [4, 4]
    assert not engine._planned_pages


@pytest.mark.parametrize("heading", [("Heading",), ("Parent", "Heading")])
def test_full_section_and_compact_references_preserve_exact_primary_and_evidence(monkeypatch, heading):
    reader, engine, _ = example(monkeypatch, 16)
    reader.chunks = [chunk(i, *heading, text=f"Distinct claim {i}.") for i in range(1, 17)]
    groups = interpretation_wave(engine, reader.chunks, 4, 3)
    assert list(map(len, groups)) == [8, 8]
    for start in [0, 8]:
        _, req = engine.prepare_interpretation(reader.chunks[start:start+8], "M")
        assert req["panel_pages"] == list(range(start+1, start+9))
        assert {s["id"] for s in req["evidence"]} == {f"s{i}" for i in range(1, 17)}
        payload = {"phase": "interpret", "reading_engine": "semantic",
                   **req["payload"], "output_schema": req["schema"]}
        packed = quote_selection(payload)
        plain = quote_selection({**payload, "compact_reading_units": False})
        assert packed.quotes == plain.quotes
        assert packed.quote_sources == plain.quote_sources
        assert packed.primary_ids == plain.primary_ids
        assert packed.schema == plain.schema
        actual = json.loads(packed.input)
        assert len(actual["primary_passages"]) == 8
        for row, original in zip(actual["source_quotes"], json.loads(plain.input)["source_quotes"], strict=True):
            assert row[0] == original["source"]
            assert row[1] == original["location"]["page"]
            assert row[4] == original["quotes"]


def test_panel_boundaries_keep_all_prior_exposures(monkeypatch):
    reader, _, _ = example(monkeypatch, 16)
    views = list(map(chunk_view, reader.chunks))
    baseline = [views[i:i+4] for i in range(0, 16, 4)]
    required = _panels(reader.chunks, baseline, reader.pdf_visual_pages)
    options = alternatives(reader.chunks, baseline, reader.pdf_visual_pages, len, 200000, lambda *_: 1)
    assert options
    for groups, pages in options:
        pos = 0
        for group in groups:
            shown = pages[reader.chunks[pos]["id"]]
            assert len(shown) <= 8
            assert {p for k, p in required if pos <= k < pos + len(group)} <= set(shown)
            pos += len(group)
        assert pos == 16


def test_missing_or_changed_panel_blocks_the_request(monkeypatch):
    reader, _, runtime = example(monkeypatch)
    def render(path, digest, pages, reasons):
        png = b"\x89PNG\r\n\x1a\n" + bytes(pages)
        return png, {"pages": pages, "png_sha256": sha256(png).hexdigest()}
    path = "backend.domains.llm_wiki.pdf_visual_pages.render_visual_pages"
    monkeypatch.setattr(path, render)
    pages = list(range(1, 9))
    bound, request = planned_panels(runtime, reader, "book", pages, {"instruction": ""}, {})
    envelope = {**request, "phase": "interpret"}
    operation = SimpleNamespace(data={})
    bind_image(operation, envelope, bound.correction_crop)
    with pytest.raises(ValueError):
        bind_image(operation, envelope, bound.correction_crop[::-1])
    with pytest.raises(ValueError):
        bind_image(operation, envelope, bound.correction_crop[0])
    monkeypatch.setattr(path, lambda *a, **k: None)
    with pytest.raises(ReadingInputTooLarge):
        planned_panels(runtime, reader, "book", pages, {"instruction": ""}, {})

def test_price_breaks_resource_ties(monkeypatch):
    reader, engine, _ = example(monkeypatch, 12)
    reader.chunks = [chunk(i, "Parent", "Heading" if i <= 3 else "Next", text=f"Distinct claim {i}.")
                     for i in range(1, 13)]
    groups = interpretation_wave(engine, reader.chunks, 4, 3)
    assert list(map(len, groups)) == [8, 4]
