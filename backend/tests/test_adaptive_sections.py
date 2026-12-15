"""Offline behavior of the adaptive interpretation planner."""
from copy import deepcopy
import json

import pytest

from backend.domains.llm_wiki.adaptive_sections import funded_context
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.pdf_hierarchy import recover_pdf_hierarchy
from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch, ReadingInputTooLarge
from backend.domains.llm_wiki.review_selection import selected_passages
from backend.domains.llm_wiki.semantic_context import extraction_groups
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.tests.test_hierarchical_reading import chunk
from backend.tests.test_semantic_reading import response, setup


def structured(reader):
    for i, c in enumerate(reader.chunks):
        c["segments"][0]["locator"] = chunk(i + 1, "Part", "Method")["segments"][0]["locator"]


def test_single_delivery_beyond_four_with_no_bypass_of_independent_review():
    reader, calls, checkpoints = setup(count=7)
    structured(reader)
    result, _ = reader.run()
    assert len(result["coverage"]) == 7
    assert [len(c["primary_passages"]) for c in calls if c["phase"] == "interpret"] == [7]
    assert any(c["phase"] == "verify" for c in calls)
    state = checkpoints["new", "semantic-state"]
    key = "semantic-extract-" + fingerprint([c["id"] for c in reader.chunks])[:20]
    assert key in state["observations"]
    state["observations"][key]["review_passages"] = ["specialist-flag"]
    assert "specialist-flag" in selected_passages(reader.chunks, state)


@pytest.mark.parametrize("error", [IncompleteReadingBatch, ReadingInputTooLarge])
def test_large_batch_exhaustion_exits_automatic_mode_and_still_covers_every_passage(error):
    sizes = []

    def answer(request):
        if request["phase"] == "interpret":
            sizes.append(len(request["primary_passages"]))
            if len(sizes) == 1:
                raise error()
        return response(request)

    reader, _, checkpoints = setup(count=9, generate=answer)
    structured(reader)
    result, _ = reader.run()
    assert sizes[0] == 9 and max(sizes[1:]) <= 3
    assert len(result["coverage"]) == sum(sizes[1:]) == 9
    assert checkpoints["new", "semantic-state"]["batch_size_limit"] == 3


def test_context_credit_and_actual_numbered_evidence_are_reversible():
    reader, _, _ = setup(count=1)
    reader.dependencies.input_budget = 200000
    items = [chunk(i, "Parent", "Heading", text=f"Distinct statement {i}. " + "Evidence. " * 28)
             for i in range(1, 17)]
    for c in items:
        c["segments"][0]["locator"]["section"] = "Heading"
    reader.chunks = items
    engine = SemanticReader(reader)
    engine._context_batches = {"c1"}
    _, prepared = engine.prepare_interpretation(items[:8], "M")
    original = deepcopy(prepared)
    wire = quote_selection({"phase": "interpret", "reading_engine": "semantic",
                            **prepared["payload"], "output_schema": prepared["schema"]})
    data = json.loads(wire.input)
    assert prepared == original
    assert len(data["primary_passages"]) == 8
    assert len(data["source_quotes"]) == 16
    for entry in data["source_quotes"]:
        location = entry["location"]
        assert data["section_paths"][location["section_path_ref"]][-1]["title"] == "Heading"
        assert "".join(wire.quotes[i] for i, text in entry["quotes"] if wire.quotes[i] == text) == (
            items[location["page"] - 1]["segments"][0]["text"])
    engine.state["batch_size_limit"] = 2
    _, reduced = engine.prepare_interpretation(items[:2], "M")
    assert len(reduced["evidence"]) < len(items)
    assert not funded_context(items, items[:1], [[{}]], len, 200000)


def test_density_manual_reduction_and_page_limits():
    items = [chunk(i, "A", "B") for i in range(1, 17)]
    def sizes(limit):
        return [len(group) for group in extraction_groups(items, items, len, 200000, limit)]
    assert max(sizes(4)) <= 12
    assert max(sizes(2)) <= 2
    for c in items:
        c["segments"] *= 20
    assert max(sizes(4)) <= 4


def test_index_adjective_can_vary_for_a_corroborated_sibling():
    texts = ["Contents VI. Editing 1 VI.1. Text 2 VI.1.6. Punctuation 3 VI.1.7. Algunos consejos desordenados 4",
             "VI. Editing VI.1. Text", "VI.1.6. Punctuation A test.",
             "VI.1.7. Algunos consejos dispersos No abuséis de las mayúsculas."]
    segments = [{"text": t, "locator": {"page": i}} for i, t in enumerate(texts, 1)]
    recover_pdf_hierarchy(segments, {}, {})
    assert segments[-1]["locator"]["section"] == "VI.1.7. Algunos consejos dispersos"


def test_visual_pages_preserved_and_already_retrieved_evidence_not_charged_twice():
    from backend.domains.llm_wiki.reading_hierarchy import interpretation_wave

    reader, _, _ = setup(count=1)
    reader.dependencies.input_budget = 200000
    reader.dependencies.count_tokens = len
    reader.chunks = [chunk(i, "Parent", "Heading", text=f"Distinct statement {i}. " + "Evidence. " * 30)
                     for i in range(1, 17)]
    engine = SemanticReader(reader)
    waves = interpretation_wave(engine, reader.chunks, 4, 3)
    assert list(map(len, waves)) == [8, 8]
    for i in [0, 8]:
        _, prepared = engine.prepare_interpretation(reader.chunks[i:i + 8], "M")
        assert {s["id"] for s in prepared["evidence"]} == {f"s{k}" for k in range(1, 17)}
    reader.chunks = reader.chunks[:7]
    reader.pdf_visual_pages = {"book": {i: ("image",) for i in range(1, 8)}}
    waves = interpretation_wave(engine, reader.chunks, 4, 3)
    assert max(map(len, waves)) <= 4
    assert sum(map(len, waves)) == 7


def test_expensive_section_does_not_veto_independent_complete_sections():
    from backend.domains.llm_wiki.adaptive_sections import _allocate

    left = ("book", "part", "a")
    right = ("book", "part", "b")
    other = ("book", "part", "c")
    costs = [(3, "a", {left}), (8, "b", {right}), (1, "ab", {left, right}),
             (2, "c1", {other}), (3, "c2", {other})]
    assert _allocate(costs, 11) == {"c1", "c2"}
    assert _allocate(costs, 4) == set()
    assert len(_allocate(costs, 17)) == 5


def test_visual_constraint_allows_moving_a_different_break():
    from backend.domains.llm_wiki.adaptive_sections import adaptive_batches, _panels
    from backend.domains.llm_wiki.semantic_context import chunk_view

    items = [chunk(i, "Parent", "Heading" if i <= 5 else "Next") for i in range(1, 9)]
    views = list(map(chunk_view, items))
    baseline = [views[:4], views[4:]]
    visual = {"book": {i: ("image",) for i in (1, 2, 3, 5, 6, 7, 8)}}
    planned = adaptive_batches(items, views, len, 40000, baseline, visual)
    assert list(map(len, planned)) == [5, 3]
    assert _panels(items, planned, visual) == _panels(items, baseline, visual)


def test_implicit_units_continue_under_parent_and_leave_evidence_unchanged():
    reader, _, _ = setup(count=1)
    reader.dependencies.input_budget = 200000
    items = [chunk(i, "Book", "Sources", text=t) for i, t in enumerate([
        "Las revistas — La fecha es necesaria.", "Un detalle.",
        "Citas de diarios — La fecha importa.", "Originales y traducciones — En rigor hay dos casos.",
        "El ejemplo de las ediciones lo aclara."], 1)]
    items.append(chunk(6, "Book", "Index", text="Otro ejemplo — El índice respeta los títulos."))
    reader.chunks = items
    before = deepcopy(items)
    engine = SemanticReader(reader)
    _, request = engine.prepare_interpretation(items[1:], "M")
    assert request["payload"]["implicit_subsection"] == [
        [1, 1, "Las revistas"], [2, 2, "Citas de diarios"], [3, 4, "Originales y traducciones"]]
    assert items == before


def test_keep_visual_pages_on_one_panel_if_split_would_require_another_image():
    from backend.domains.llm_wiki.reading_hierarchy import section_batches
    from backend.domains.llm_wiki.semantic_context import chunk_view

    items = [chunk(i, "Parent", "Heading" if i <= 5 else "Next", text="A" * 6000 + ".")
             for i in range(1, 9)]
    views = list(map(chunk_view, items))
    visual = {"book": {i: ("image",) for i in (5, 6)}}
    assert list(map(len, section_batches(items, views, len, 40000, 4, visual))) == [4, 4]
