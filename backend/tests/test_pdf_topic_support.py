"""Cross-section context must remain optional, literal, affordable and source-bound."""
from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace

import pytest
from pypdf import PdfWriter

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.pdf_review_excerpts import quote_bindings, verified_excerpts
from backend.domains.llm_wiki.pdf_topics import TopicIndex, visual_outline
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.reading_hierarchy import interpretation_wave
from backend.domains.llm_wiki.section_response import translate
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_contracts import interpretation_schema
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.topic_budget import TopicBudget, _fund, _with_support
from backend.services.reading_correction_facsimile import planned_panels
from backend.services.reading_performance import output_allowance
from backend.tests.test_hierarchical_reading import chunk
from backend.tests.test_panel_planning import example
from backend.tests.test_semantic_quote_selection import selection_case


QUALIFICATION = "This exception matters because " + "several independent sources " * 36 + "support it. "


def indexed_book():
    prefix = ("Book", "Part", "Chapter", "Discussion")
    chapters = [chunk(i, *prefix, f"Topic {i}", text=f"Passage {i}.") for i in range(1, 13)]
    chapters[1]["segments"][0]["text"] = "Attribution identifies miscatalogued manuscripts."
    chapters[9]["segments"][0]["text"] = "A distant example of attribution for miscatalogued manuscripts."
    chapters[4]["segments"][0]["text"] = QUALIFICATION + "continuation " * 180
    view = [c["segments"][0] for c in chapters]
    return chapters, TopicIndex(chapters, view, len, 200000)


def test_local_search_preserves_primary_ownership_and_finds_a_distant_example():
    chapters, index = indexed_book()
    selected = chapters[:4]
    before = deepcopy(chapters)
    evidence = [c["segments"][0] for c in selected]
    # The same example is discovered under different interpretation boundaries.
    for group in (selected, selected[:3], chapters[1:4]):
        links = index.supports(group, evidence)
        assert any(s["id"] == "s10" and not q for s, q in links)
    primaries = [source_view(s) for s in evidence]
    prepared = {"payload": {"primary_passages": primaries, "retrieved_originals": []}, "evidence": evidence}
    extended = _with_support(prepared, links)
    assert extended["payload"]["primary_passages"] == primaries
    addition = next(s for s in extended["evidence"] if s["id"] == "s10")
    assert addition["locator"] == chapters[9]["segments"][0]["locator"]
    assert len(addition["locator"]["section_path"]) == 5
    assert all(q for _, q in index.supports(selected, extended["evidence"]))
    assert chapters == before and not prepared["payload"]["retrieved_originals"]


@pytest.mark.parametrize("valid", [False, True])
def test_alternate_boundary_requires_verified_coordinates_and_keeps_original_choices(valid):
    chapters, index = indexed_book()
    primary = [c["segments"][0] for c in chapters[:5]]
    alternate = QUALIFICATION
    data = {"payload": {"primary_passages": list(map(source_view, primary)), "retrieved_originals": []},
            "pdf_citations": [("s1", "Passage")], "evidence": primary}
    result = _with_support(data, index.supports(chapters[:5], primary))
    assert ("s5", alternate) in result["pdf_citations"] and ("s1", "Passage") in result["pdf_citations"]
    def locate(choices):
        return [valid if text == alternate else True for _, text in choices]
    evidence = result["evidence"]
    verified = verified_excerpts(evidence, locate, result["pdf_citations"])
    actual = quote_selection({**result["payload"], "phase": "interpret", "reading_engine": "semantic",
                              "output_schema": interpretation_schema(5, []),
                              "initial_passage_context": {"bindings": quote_bindings(evidence),
                                                          "verified_pdf_excerpts": verified}})
    literals = {actual.quotes[k] for k in actual.primary_ids[-1]}
    assert (alternate in literals) == valid
    assert alternate.rstrip() in literals
    assert "Passage" in {actual.quotes[k] for k in actual.primary_ids[0]}


def test_preview_does_not_create_quote_choices_from_a_truncated_sentence():
    chapters, _ = indexed_book()
    chapters[4]["segments"][0]["text"] = "One long sentence. " + "continuation " * 180
    index = TopicIndex(chapters, [c["segments"][0] for c in chapters], len, 200000)
    assert not any(q for _, q in index.supports(chapters[:4], []))


def test_heading_only_sibling_and_a_split_id_do_not_cross_ownership():
    chapters = [chunk(1, "Part", "Heading", text="Heading"), chunk(2, "Part", "Heading", text="A premise."),
                chunk(3, "Part", "Second", text="A conclusion.")]
    view = [c["segments"][0] for c in chapters]
    view[0]["locator"]["section"] = "Heading"
    assert [(s["id"], q) for s, q in TopicIndex(chapters, view, len, 200000).supports(chapters[-1:], [])] == [("s2", "")]
    view[1]["id"] = view[0]["id"]
    assert not TopicIndex(chapters, view, len, 200000).supports(chapters[-1:], [])


def test_only_new_optional_evidence_can_be_backed_off():
    chapters, index = indexed_book()
    own = [c["segments"][0] for c in chapters[:4]]
    existing = chapters[-1]["segments"][0]
    prepared = {"payload": {"retrieved_originals": [source_view(existing)], "primary_passages": list(map(source_view, own))},
                "evidence": [*own, existing], "panel_pages": [1, 3], "pdf_citations": [("s12", "Passage")]}
    links = index.supports(chapters[:4], prepared["evidence"])
    assert len(links) >= 2
    before = deepcopy(prepared)
    def price(req, reserve):
        if req is prepared:
            return 500
        n = len(req["evidence"]) - len(prepared["evidence"])
        if n > 1:
            raise ReadingInputTooLarge("Boundary")
        return 490 + n * 25
    compact, balance = _fund(prepared, links, price, 0)
    assert compact["evidence"] == prepared["evidence"] and balance == 10
    extra, balance = _fund(prepared, links, price, 15)
    assert len(extra["evidence"]) == len(prepared["evidence"]) + 1 and balance == 0
    assert extra["evidence"][:-1] == prepared["evidence"]
    assert extra["panel_pages"] == prepared["panel_pages"] and extra["pdf_citations"][0] == ("s12", "Passage")
    assert _fund(prepared, links, lambda req, _: 500 + int(req is not prepared), 0) == (prepared, 0)
    assert prepared == before


def test_response_compaction_cannot_change_reader_calls_or_spend_an_output_slot(monkeypatch):
    _, _, runtime = example(monkeypatch)
    _, _, request, answer, canonical = selection_case()
    expanded = {**request, "compact_response": True}
    selection = quote_selection(expanded)
    assert selection.original and selection.primary_ids == canonical.primary_ids
    packed = translate(encoded(answer), unpack=False)
    assert json.loads(selection.restore(packed)) == json.loads(canonical.restore(encoded(answer)))
    assert json.loads(selection.restore(packed, draft_schema=selection.draft_schema())) == json.loads(canonical.restore(encoded(answer)))
    for envelope in [request, expanded]:
        op = runtime._reading_operation(selection.input, selection.schema, 240, envelope)
        assert output_allowance(op) == 16384 and op.max_model_calls == 2


def test_changed_pdf_is_not_searched_and_bookmarks_do_not_replace_numbered_locators(tmp_path):
    path = tmp_path / "source.pdf"
    doc = PdfWriter()
    doc.add_blank_page(width=200, height=200)
    doc.add_outline_item("Actual bookmark", 0)
    doc.write(path)
    digest = sha256(path.read_bytes()).hexdigest()
    segments = chunk(1, "Inferred", "Numbering")["segments"]
    saved = deepcopy(segments)
    assert visual_outline(path, digest, segments)[0]["locator"]["section"] == "Actual bookmark"
    assert segments == saved
    path.write_bytes(b"Different bytes")
    assert visual_outline(path, digest, segments) == []


@pytest.mark.parametrize("limit", [4, 2])
def test_real_extraction_freezes_the_paid_request_once_and_leaves_small_retries_alone(monkeypatch, limit):
    reader, engine, _ = example(monkeypatch, 16)
    reader.chunks = [chunk(i, "Parent", "Heading" if i <= 8 else "Other") for i in range(1, 17)]
    engine.state["batch_size_limit"] = limit
    reader.pdf_margin_layout = (set(), {})
    frozen = []
    calls = []
    def outline(_path, _digest, segments):
        calls.append(True)
        return segments
    monkeypatch.setattr("backend.domains.llm_wiki.topic_budget.visual_outline", outline)
    class Stop(Exception):
        pass
    def capture(requests, chunks):
        frozen.append(deepcopy(requests))
        raise Stop
    monkeypatch.setattr(engine, "extract_wave", capture)
    for _ in range(2):
        with pytest.raises(Stop):
            engine.extract("M")
    assert frozen[0] == frozen[1]
    assert len(calls) == int(limit == 4)
    assert any(p["payload"].get("compact_response") for p in frozen[0].values()) == (limit == 4)
    if limit < 4:
        assert all(len(p["chunks"]) <= limit for p in frozen[0].values())


def test_no_budget_transfer_to_another_pdf(monkeypatch):
    reader, engine, _ = example(monkeypatch, 4)
    budget = TopicBudget()
    budget.origin = "old"
    budget.balance = 41
    _, prepared = engine.prepare_interpretation(reader.chunks, "M")
    assert budget.enrich(engine, reader.chunks, prepared) is prepared
    assert budget.balance == 0


def test_extra_context_cannot_overflow_the_visual_request_before_excerpt_verification(monkeypatch):
    # Many unusable anchors shrink the verified schema. The same batch must
    # also fit before geometry is available, when the images are attached.
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", "")
    reader, engine, runtime = example(monkeypatch, 17)
    reader.dependencies.input_budget = runtime.input_budget = 100000
    reader.dependencies.reviewer = SimpleNamespace()
    reader.dependencies.pdf_quote_excerpts = lambda ev, o, retained: verified_excerpts(
        ev, lambda qs: [not q.strip().startswith("A.") for _, q in qs], retained)
    monkeypatch.setattr("backend.domains.llm_wiki.topic_budget.visual_outline", lambda p, d, s: s)
    def render(path, digest, pages, reasons):
        png = b"\x89PNG\r\n\x1a\n" + bytes(pages)
        return png, {"pages": pages, "png_sha256": sha256(png).hexdigest()}
    monkeypatch.setattr("backend.domains.llm_wiki.pdf_visual_pages.render_visual_pages", render)
    chunks = [chunk(i, "Parent", "Intro" if i <= 5 else "First") for i in range(1, 18)]
    reader.chunks = chunks
    reader.pdf_visual_pages = {"book": {i: ("diagram",) for i in range(1, 18)}}
    heading = chunks[0]["segments"][0]
    heading["text"] = heading["locator"]["section"] = "Intro"
    chunks[1]["segments"][0]["text"] = "B. " * 180
    for c in chunks[2:4]:
        s = c["segments"][0]
        c["segments"] = [dict(s, id=f"p{c['id']}:{j}", text=f"Omega branch {j} here. ",
                              locator=dict(s["locator"], paragraph=j + 1)) for j in range(12)]
    for i, c in enumerate(chunks[5:]):
        s = c["segments"][0]
        c["segments"] = [dict(s, id=f"s{i+6}:{j}", order=i*7+j+6, locator=dict(s["locator"], paragraph=j+1),
                              text="A." if i*7+j >= 35 else f"Entry {i} {j}.") for j in range(7)]
    assert list(map(len, interpretation_wave(engine, chunks, 4, 10))) == [5, 12]
    budget = TopicBudget()
    for part in (chunks[:5], chunks[5:]):
        _, original = engine.prepare_interpretation(part, "M")
        actual = budget.enrich(engine, part, original)
        for req in (original, actual):
            payload = {"reading_engine": "semantic", **req["payload"], "output_schema": req["schema"]}
            bound, request = planned_panels(runtime, reader, "book", req["panel_pages"], payload,
                                             reader.pdf_visual_pages["book"])
            assert request["visual_pages"]["pages"] == req["panel_pages"]
            assert bound.correction_crop
    assert len(actual["panel_pages"]) == 12 and len(actual["payload"]["primary_passages"]) == 84
