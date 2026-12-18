"""Verify source-continuation contracts without an external model."""

from __future__ import annotations

import json

import pytest

from backend.domains.llm_wiki.citation_continuity import slice_continuities, supports_linked_citation_finding
from backend.domains.llm_wiki.pdf_page_context import page_context, page_edges
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_contracts import review_schema
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key


def source(identifier, page, text, document="Field guide"):
    return {"id": identifier, "locator": {"page": page, "paragraph": 1}, "text": text, "origin_label": document}


def test_cross_page_proof_preserves_two_exact_locations_without_synthetic_quote():
    left = source("before", 7, "The volunteers were asked whether they had observed a")
    right = source("after", 8, "reflective marker crossing the path. Responses were recorded.")
    sources = [left, right]
    chunk = {"origin_id": "guide", "origin_label": left["origin_label"], "kind": "pdf", "segments": sources}
    ctx = page_context(page_edges([chunk]), [left], [left])
    assert ctx.additions == [right]
    req = ctx.prompt({"phase": "verify", "reading_engine": "semantic",
        "notes": [{"primary": source_view(left), "support": [], "note": {"quotes": []}}],
        "retrieved_originals": [], "output_schema": review_schema(1, [], require_resolution=True, allow_requests=True)})
    selection = quote_selection(req)
    payload = json.loads(selection.input)
    entry, = payload["notes"]
    assert entry["linked_citation_sources"] == [2]
    first = selection.primary_ids[0][0]
    second = next(n for n, quote in selection.quotes.items() if quote == "reflective marker crossing the path.")
    assert second in selection.primary_ids[0]
    assert second not in selection.own_primary_ids[0]
    result = {"assessment": "Both pages support the question.", "unresolved_issues": [],
              "warnings": [], "evidence_requests": [], "changes": {"note_1": {
               "title": "The volunteer observation", "body_md": "The question concerned the marker.",
               "properties": {}, "primary_quote_ids": [first, second], "context_quote_ids": []}}}
    replacement = json.loads(selection.restore(json.dumps(result)))["changes"][0]["replacement"]
    assert replacement["quotes"] == [left["text"], "reflective marker crossing the path."]
    result["changes"]["note_1"]["primary_quote_ids"] = [second]
    with pytest.raises(ValueError, match="own original"):
        selection.restore(json.dumps(result))


@pytest.mark.parametrize("valid_pair, valid_prefix, claim, expected", [
    (True, True, "note_1: the primary quotation is incomplete at the page break", True),
    (False, True, "note_1: the primary quotation is incomplete at the page break", False),
    (True, False, "note_1: the primary quotation is incomplete at the page break", False),
    (True, True, "note_1: wrong author; the primary quotation is incomplete", False),
    (True, True, "note_1: the population is not reported", False),
])
def test_existing_linked_evidence_can_only_close_its_own_boundary_finding(valid_pair, valid_prefix, claim, expected):
    a = source("a", 9, "The question referred to a")
    b = source("b", 10, "survey marker left on the path. All records were anonymized.")
    citations = [{"segment_id": "a", "quote": a["text"]}, {"segment_id": "b",
                "quote": "survey marker left on the path." if valid_prefix else "All records were anonymized."}]
    pairs = ((segment_source_key(a), segment_source_key(b)),) if valid_pair else ()
    assert supports_linked_citation_finding({"citations": citations}, a, claim, a["text"], [a, b], pairs) is expected


def test_mechanical_offsets_work_without_pdf_and_never_join_distinct_originals():
    a = {"id": "p", "origin_label": "Markdown resource", "text": "The result held provided",
         "locator": {"paragraph": 2, "char_start": 0, "char_end": 24}}
    b = {"id": "p", "origin_label": "Markdown resource", "text": "samples were independent.",
         "locator": {"paragraph": 2, "char_start": 24, "char_end": 49}}
    assert slice_continuities([a, b]) == {(segment_source_key(a), segment_source_key(b))}
    assert not slice_continuities([a, {**b, "id": "another paragraph"}])
    assert not slice_continuities([a, {**b, "origin_label": "Another resource"}])
    assert not slice_continuities([a, {**b, "locator": {**b["locator"], "char_start": 25}}])


def test_joint_resolution_accepts_exact_adjacent_slices_without_pdf_and_keeps_offsets():
    from backend.domains.llm_wiki.audit_findings import validate_resolution_proofs
    from backend.domains.llm_wiki.planning import _validated_citations
    from backend.domains.llm_wiki.semantic_contracts import bind_note

    a_text, b_text = "The result held provided ", "samples were independent."
    raw = {"id": "p", "origin_label": "Markdown resource", "text": a_text + b_text,
           "locator": {"paragraph": 2}, "origin_id": "doc", "snapshot_id": None, "source_url": None}
    a = {**raw, "text": a_text, "locator": {"paragraph": 2, "char_start": 0, "char_end": len(a_text)}}
    b = {**raw, "text": b_text, "locator": {"paragraph": 2, "char_start": len(a_text), "char_end": len(a_text + b_text)}}
    value = {"title": "The condition for the result", "body_md": "The condition was sample independence.",
             "quotes": [a_text.strip(), b_text], "quote_source_keys": [segment_source_key(a), segment_source_key(b)]}
    selected = bind_note(value, a, [a, b], [])
    old = {**selected, "citations": [{"segment_id": "p", "quote": a_text.strip()}]}
    finding = "note_1: the primary quotation is incomplete where the original was split."
    proof = {"note": 1, "evidence_quote": b_text, "reason": "The exact adjacent continuation is now cited."}
    validate_resolution_proofs({"resolution_proofs": {"issue_1": proof}},
                               {"issue_1": {"finding": finding, "notes": [1]}},
                               [selected], [a], [old], [a, b])
    citations = _validated_citations(selected, {"p": raw}, {"p"}, str)
    assert [citation["locator"] for citation in citations] == [a["locator"], b["locator"]]
    forged = dict(selected, citations=[{**selected["citations"][0], "source_locator": b["locator"]}])
    assert not _validated_citations(forged, {"p": raw}, {"p"}, str)


def test_layout_batches_do_not_mix_documents_or_drop_later_pages():
    from backend.domains.llm_wiki.semantic_review_execution import layout_range_end

    assert layout_range_end(0, 7, {i: ("a", i + 1) for i in range(7)}) == 4
    assert layout_range_end(0, 3, {0: ("a", 9), 1: ("a", 9), 2: ("b", 9)}) == 2
    assert layout_range_end(0, 3, {1: ("a", 9)}) == 1
    assert layout_range_end(0, 3, {}) == 3


def test_new_source_limitations_do_not_break_binding_to_the_legacy_request():
    from backend.domains.llm_wiki.audit_findings import add_resolution_proofs
    from backend.domains.llm_wiki.semantic_attribution import legacy_verify_request

    schema = review_schema(1, [], require_resolution=True, allow_requests=True)
    payload = {"instruction": "Keep source context.", "source_continuity_pairs": [[1, 2]]}
    add_resolution_proofs(payload, schema, {"note_1: insufficient source details": [1]}, note_count=1)
    payload["output_schema"] = schema
    restored = legacy_verify_request(payload)
    assert "source_limitations" not in restored["output_schema"]["properties"]
    assert "source_continuity_pairs" not in restored
    assert "structured source_report" not in restored["instruction"]
    assert "source_limitations" in schema["properties"]


def _physical_edges(sources):
    chunk = {"origin_id": "doc", "origin_label": "Field guide", "kind": "pdf", "segments": sources}
    return page_edges([chunk], margins=set())


def test_follow_a_logical_sentence_through_three_pages_without_flattening_source_offsets():
    a = source("a", 5, "Adoptar el método puede ayudar a")
    b = source("b", 6, "poner en relación ideas que parecían")
    c = source("c", 7, "separadas y descubrir otras nuevas.")
    d = source("d", 8, "Un método diferente no depende de esta práctica.")
    ctx = page_context(_physical_edges([a, b, c, d]), [a], [a])
    assert ctx.additions == [b, c]
    assert ctx.pairs == [(1, 2), (2, 3)]
    prompt = ctx.prompt({})
    assert "not separate ideas" in prompt["instruction"]
    assert "in your own words" in prompt["instruction"]
    assert [r["location"]["page"] for r in prompt["retrieved_originals"]] == [6, 7]


@pytest.mark.parametrize("barrier", ["heading", "chapter", "footnote", "column", "missing-page"])
def test_do_not_bind_a_mere_page_neighbour_as_a_continuation(barrier):
    a = source("a", 5, "El planteamiento del método consiste en")
    b = source("b", 6, "consultar los ejemplos anteriores.")
    if barrier == "heading":
        b["locator"]["is_heading"] = True
    elif barrier == "footnote":
        b["locator"]["role"] = "footnote"
    elif barrier == "chapter":
        a["locator"]["section_path"] = [{"key": "chapter-a"}]
        b["locator"]["section_path"] = [{"key": "chapter-b"}]
    elif barrier == "column":
        a["locator"]["column"] = 2
        b["locator"]["column"] = 1
    else:
        b["locator"]["page"] = 7
    ctx = page_context(_physical_edges([a, b]), [a], [a])
    assert not ctx.bindings


def test_repair_can_paraphrase_broken_grammar_without_repeating_two_literal_quotes():
    from backend.domains.llm_wiki.audit_findings import valid_draft_repair
    from backend.domains.llm_wiki.passage_repair import _validate_evidence_preservation

    # As in Ramos, the break leaves a mismatch between article and following noun.
    a = source("a", 5, "La actividad favorece la reflexión y la")
    b = source("b", 6, "descubrimiento de nuevas ideas.")
    sources = [a, b]
    ctx = page_context(_physical_edges(sources), [a], [a])
    cites = [{"segment_id": s["id"], "quote": s["text"], "source_locator": s["locator"]} for s in sources]
    old = {"title": "La actividad", "body_md": f'«{a["text"]}» / «{b["text"]}»', "citations": cites}
    new = {**old, "body_md": "La actividad fomenta la reflexión y ayuda a descubrir ideas nuevas."}

    _validate_evidence_preservation(False, [new], [old], [], sources, page_pairs=ctx.bindings)
    assert valid_draft_repair(new, sources, ctx.bindings)

    joined = {**new, "body_md": f'«{a["text"]} {b["text"]}»'}
    assert not valid_draft_repair(joined, sources, ctx.bindings)
    with pytest.raises(ValueError, match="previous source evidence"):
        _validate_evidence_preservation(False, [new], [old], [], sources)
    for wrong in (cites[:1], [cites[0], {**cites[1], "source_locator": a["locator"]}]):
        with pytest.raises(ValueError, match="previous source evidence"):
            _validate_evidence_preservation(False, [{**new, "citations": wrong}], [old], [], sources,
                                            page_pairs=ctx.bindings)
    with pytest.raises(ValueError, match="previous source evidence"):
        _validate_evidence_preservation(False,
                                        [{**new, "citations": cites[:1]}, {**new, "citations": cites[1:]}],
                                        [None, None], [old], sources, page_pairs=ctx.bindings)
