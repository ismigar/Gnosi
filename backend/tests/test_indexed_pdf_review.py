"""Printed section recovery for the unlabelled start of older PDF snapshots."""

from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import json
from types import SimpleNamespace

import pytest

from backend.agent import model_catalog
from backend.domains.llm_wiki import pdf_visual_pages, semantic_review_execution as execution
from backend.domains.llm_wiki.review_planning import dispatch
from backend.domains.llm_wiki.semantic_review import review_material
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.services import reading_budget, reading_review_boundary as pricing
from backend.services.llm_wiki_reading_runtime import ReadingRuntime
from backend.tests.test_review_boundary import accepted, render, run
from backend.tests.test_review_planning import _accept, batch, plan, sample


def _source(key, text, page=2):
    return {"id": key, "text": text, "origin_label": "Book", "locator": {"page": page}}


def book(monkeypatch, *, pages=(2, 2), observations=(16, 16)):
    monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", render)
    monkeypatch.setattr(model_catalog, "catalog_model_metadata_index", lambda: {"openai:gpt-6.2-sol": {"tags": ["vision"]}})
    monkeypatch.setattr(model_catalog, "catalog_model_cost", lambda *a, **k: {"cost_in": 2, "cost_out": 10})
    engine, _, targets, _, layout = sample(pages)
    reader = engine.reader
    reader.title, reader.language, reader.models = "Book", "en", []
    reader.pdf_visual_pages = {"doc": {p: ("image",) for p in pages}}
    reader.pdf_origin_file = lambda _: ("unused.pdf", "digest")
    reader.pdf_body_slices = {}
    reader.dependencies.reviewer = ReadingRuntime("review", "openai", "gpt-6.2-sol", "Check", 200000,
                                                  SimpleNamespace(behavior_resources=True, model_dump=lambda **kw: {"profile": {}}))
    engine.state["step"] = 0
    reader.warnings = []
    reader.phase = lambda *a: None
    reader.job_id = "current"
    plans = {}
    for i, t in enumerate(targets):
        s = t[3]
        s["locator"] = {"page": pages[i], "paragraph": i + 1}
        s["text"] = f"The author calls for precise references to edition {i}."
        note = {"source_segment_id": s["id"], "title": f"How to cite edition {i} accurately",
                "body_md": f"References to edition {i} should identify the exact work.",
                "citations": [{"segment_id": s["id"], "quote": s["text"]}], "dimensions": {}}
        plans[str(i)] = {"notes": [note]}
    reader.chunks[0]["segments"][:0] = [
        _source("toc", "CONTENTS I. Research 2 I.1. Working with editions 2 I.2. Critical views 5", 1),
        _source("opening", "I. Research I.1. Working with editions"),
    ]
    tail = _source("tail", "Other premises", 6)
    tail["locator"]["section_path"] = [{"key": "pdf-typo:heading-1", "title": "Other premises"}]
    reader.chunks[-1]["segments"].append(tail)
    _, entries, targets = review_material(reader, plans)
    for count, entry in zip(observations, entries, strict=True):
        entry["prior_observations"] = ["Verify the original edition."] * count
    return engine, entries, targets, ReviewCheckpointKeys(entries, [t[4] for t in targets]), layout


def test_recover_printed_subsection_without_changing_citations_or_merging_claims(monkeypatch):
    case = book(monkeypatch)
    engine, entries, targets, keys, _ = case
    snapshot = deepcopy((engine.reader.chunks, entries, targets))
    originals = [batch(case, i) for i in range(2)]
    assert [len(b.entries) for b in originals] == [1, 1]
    prior = [pricing.quote(engine.reader, b) for b in originals]
    plan(case)
    joint = batch(case)
    quote = pricing.quote(engine.reader, joint)
    assert joint.parts == (1, 1) and joint.key == keys.key(0, 2)
    assert all(quote.covers(q) and quote.panels == q.panels for q in prior)
    assert quote.amount < sum(q.amount for q in prior)
    assert (engine.reader.chunks, entries, targets) == snapshot
    sent = []
    def answer(reader, b, report):
        sent.append(b.key)
        return accepted(b)

    monkeypatch.setattr(execution, "ask_batch", answer)
    result = run(case)
    assert [n["title"] for _, notes in result for n in notes] == [t[2]["title"] for t in targets]
    engine.state = json.loads(json.dumps(engine.state))
    monkeypatch.setattr(pricing, "quote", lambda *_: pytest.fail("A receipt should not be repriced"))
    assert [b.key for b, _ in run(case)] == [joint.key]
    assert sent == [joint.key]


@pytest.mark.parametrize("reason", ["no_contents", "no_body", "different_title", "intervening_heading",
                                    "typography", "no_snapshot_marker", "duplicate_id", "other_document", "pending"])
def test_never_infer_a_section_from_the_page_number_or_a_weak_match(monkeypatch, reason):
    case = book(monkeypatch)
    engine, _, targets, keys, _ = case
    first, last = engine.reader.chunks
    if reason == "no_contents":
        del first["segments"][0]
    elif reason == "no_body":
        del first["segments"][1]
    elif reason == "different_title":
        first["segments"][1]["text"] = "I.1. Another chapter"
    elif reason == "intervening_heading":
        last["segments"].insert(0, _source("change", "I.2. Critical views"))
    elif reason == "typography":
        first["segments"].insert(1, deepcopy(last["segments"][-1]))
    elif reason == "no_snapshot_marker":
        last["segments"].pop()
    elif reason == "duplicate_id":
        last["segments"].append(deepcopy(targets[0][3]))
    elif reason == "other_document":
        last["origin_id"] = "other"
    else:
        engine.state["pending_review_groups"] = {keys.key(0, 1): {"offset": 0, "size": 1}}
    plan(case)
    assert len(batch(case).entries) == 1


@pytest.mark.parametrize("loss", ["price", "capacity", "quote", "image", "balance", "unknown"])
def test_unproven_economics_or_evidence_restores_original_keys(monkeypatch, loss):
    case = book(monkeypatch)
    engine, _, _, keys, _ = case
    plan(case)
    assert engine.state["review_pool"]["0"]["widths"] == [1, 1]
    actual = pricing.quote

    def simulate(reader, b):
        q = actual(reader, b)
        if not b.parts:
            return q
        if loss == "price":
            return replace(q, amount=Decimal("100"))
        if loss == "capacity":
            raise execution.ReadingInputTooLarge()
        if loss == "quote":
            return replace(q, choices=set())
        if loss == "image":
            return replace(q, panels={(2,): b"other"})
        return q

    monkeypatch.setattr(pricing, "quote", simulate)
    if loss == "balance":
        monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: False)
    if loss == "unknown":
        monkeypatch.setattr(model_catalog, "catalog_model_cost", lambda *a, **k: None)
    assert [batch(case, i).key for i in range(2)] == [keys.key(i, 1) for i in range(2)]
    assert not engine.state["review_pool"]


@pytest.mark.parametrize("initials", ["C. W.", "W. C.", "C. D."])
def test_numbered_reference_and_inline_cross_reference_do_not_open_a_chapter(monkeypatch, initials):
    case = book(monkeypatch)
    text = ("1. See paragraph II.2. for details. Other examples (cf. II.6.1). "
            + "word " * 40 + f"2. {initials} Writer and A. Author. Article, p. 3.")
    case[0].reader.chunks[1]["segments"].insert(0, _source("footnote", text))
    plan(case)
    assert batch(case).parts == (1, 1)


@pytest.mark.parametrize("opening,intervening", [
    ("I. Research I.1. Another chapter", ""),
    ("I. Research: I.1. Another chapter", ""),
    ("I. Research: I.1. — Another chapter", ""),
    ("I. Research — I.1. Another chapter", ""),
    ("", "I.2. Heading damaged by scanning"),
    ("", "End of first argument. I.2. Heading damaged by scanning"),
    ("", "He says «End of first argument.» I.2. Critical views"),
    ("", "He says “End of first argument.” I.2. Damaged"),
    ("", "Text 2. C. W. Writer and A. Author. Article. I.2. Damaged"),
])
def test_unmatched_numbered_heading_interrupts_the_recovered_scope(monkeypatch, opening, intervening):
    case = book(monkeypatch)
    first, last = case[0].reader.chunks
    if opening:
        first["segments"][1]["text"] = opening
    else:
        last["segments"].insert(0, _source("unknown", intervening))
    plan(case)
    assert len(batch(case).entries) == 1


@pytest.mark.parametrize("labels", [
    ["I.2. — Critical views"], ["I.2.- Critical views"], ["I.2. — Another chapter"],
    ["I.2.", "Critical views"], ["I.2"], ["I.1.1.3.2. — Critical views"],
    ["End of first argument. — I.2. Critical views"], ["2. New chapter " + "word " * 40],
])
def test_unresolved_label_stops_pooling_even_without_an_adjacent_title(monkeypatch, labels):
    case = book(monkeypatch)
    first, last = case[0].reader.chunks
    first["segments"][0]["text"] = "CONTENTS I. Research 2 I.1. Working with editions 2 I.2. Critical views 2"
    last["segments"][:0] = [_source(f"label-{i}", text) for i, text in enumerate(labels)]
    plan(case)
    assert len(batch(case).entries) == 1


def _numeric_book(monkeypatch):
    case = book(monkeypatch)
    first, last = case[0].reader.chunks
    first["segments"][0]["text"] = "CONTENTS 1. Research 2 1.1. Working with editions 2 2. Critical views 2"
    first["segments"][1]["text"] = "1. Research 1.1. Working with editions"
    return case


@pytest.mark.parametrize("lead", ["", "End of first argument. ", "End of first argument.\n"])
@pytest.mark.parametrize("title", [
    "2. — Critical views", "2.- Critical views", "2.",
    "2. — Critical views " + "This is the body of text. " * 8 + "3. C. W. Writer, Title.",
    "2. Damaged " + "This is the body of text. " * 8 + "3. C. W. Writer, Title.",
])
def test_numeric_chapter_boundary_is_not_a_footnote(monkeypatch, lead, title):
    case = _numeric_book(monkeypatch)
    last = case[0].reader.chunks[-1]
    # Establish the positive control for this exact numeric outline first.
    original = deepcopy(case[0].state)
    plan(case)
    assert batch(case).parts == (1, 1)
    case[0].state = original
    last["segments"].insert(0, _source("unknown", lead + title))
    plan(case)
    assert len(batch(case).entries) == 1


@pytest.mark.parametrize("text", [
    "See paragraph 1.\n2. Critical views",
    "See previous page 17. 2. Critical views",
    "See note 5.\n\n2. — Critical views",
    "See page 17.\t2. Title damaged by scanning",
    "See page 17.\u00a02.",
    "See note 5. 2.1.3.4.5. Subsection",
    "See section 1.1.\n2. Critical views",
])
def test_review_does_not_consume_a_chapter_number_in_the_preceding_sentence(monkeypatch, text):
    case = _numeric_book(monkeypatch)
    engine, _, _, keys, _ = case
    engine.reader.chunks[-1]["segments"].insert(0, _source("next", text))
    sent = []

    def answer(reader, b, report):
        sent.append(b.key)
        return accepted(b)

    monkeypatch.setattr(execution, "ask_batch", answer)
    run(case)
    assert sorted(sent) == sorted(keys.key(i, 1) for i in range(2))


@pytest.mark.parametrize("fits", [True, False])
def test_resume_keeps_paid_keys_even_if_the_balance_changes_before_acceptance(monkeypatch, fits):
    case = book(monkeypatch)
    engine, _, _, keys, _ = case
    saved, at_send, paid = [], [], {}
    engine.save = lambda: saved.append(json.dumps(engine.state))

    def answer(reader, b, report):
        at_send.append(saved[-1])
        paid[b.key] = accepted(b)
        return paid[b.key]

    monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: fits)
    monkeypatch.setattr(execution, "ask_batch", answer)
    run(case)
    expected = {keys.key(0, 2)} if fits else {keys.key(i, 1) for i in range(2)}
    assert set(paid) == expected
    # Crash after submission, before the coordinator stored any answers.
    engine.state = json.loads(at_send[0])
    monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: not fits)
    monkeypatch.setattr(execution, "ask_batch", lambda reader, b, report: paid[b.key])
    assert {b.key for b, _ in run(case)} == expected


@pytest.mark.parametrize("decline", [True, False])
def test_restore_trimmed_windows_with_their_funding_only_if_needed(monkeypatch, decline):
    from backend.domains.llm_wiki.review_sizing import rewrite_cost
    case = book(monkeypatch, pages=(2, 3, 4, 4, 5, 5, 5, 5), observations=(16, 11, 11, 11, 10, 10, 16, 16))
    engine, entries, targets, _, _ = case
    for target in targets[4:]:
        target[3]["locator"]["section_path"] = [{"key": "pdf-typo:heading-1", "title": "Other premises"}]
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, case[-1]
    plan(case)
    assert engine.state["review_pool"]["0"]["widths"] == [1, 3]
    monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: not decline)
    sent = []

    def queue(engine, batches, deferred, checkpoints):
        for b in batches:
            sent.append(b)
            _accept(case, b)
        return True

    def requests():
        offset = 0
        while offset < len(entries):
            item = batch(case, offset)
            yield item
            offset += len(item.entries)

    monkeypatch.setattr(execution, "run_review_queue", queue)
    assert dispatch(engine, requests(), set(), keys)
    assert sorted(i for b in sent for i in range(b.offset, b.offset + len(b.entries))) == list(range(8))
    if decline:
        assert [b.offset for b in sent] == [0, 4, 1]
        assert sent[-1].payload["_review_output_tokens"] == 960 + sum(map(rewrite_cost, entries[1:4])) > 4096
    else:
        assert [b.offset for b in sent] == [0, 4]
        assert sent[0].payload["_review_output_tokens"] == 8192
    assert "review_shortfalls" not in engine.state
