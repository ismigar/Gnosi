"""Section continuity, evidence, pricing and replay through the visual review queue."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import json

import pytest

from backend.domains.llm_wiki import review_boundary, review_sections, semantic_review_execution as execution
from backend.domains.llm_wiki.review_planning import _savings
from backend.domains.llm_wiki.review_pool import review_payload
from backend.domains.llm_wiki.review_section_context import guides, outline, reviewed_sections
from backend.domains.llm_wiki.review_section_plan import Section, cuts, propose, sections, windows
from backend.domains.llm_wiki.review_synthesis import synthesize
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.services import reading_budget, reading_review_boundary as pricing
from backend.tests.test_indexed_pdf_review import book
from backend.tests.test_review_boundary import accepted, run
from backend.tests.test_review_planning import batch, plan


def manuscript(monkeypatch):
    pages = tuple(i // 2 + 2 for i in range(17))
    engine, entries, targets, _, layout = book(monkeypatch, pages=pages, observations=(12,) * len(pages))
    for i, t in enumerate(targets):
        section = min(2, i // 3)
        path = [{"key": str(j), "title": f"Part {j}"} for j in range(4)]
        path.append({"key": f"leaf-{section}", "title": "Citations"})
        t[3]["locator"]["section_path"] = path
        entries[i]["primary"]["locator"] = t[3]["locator"]
    return engine, entries, targets, ReviewCheckpointKeys(entries, [t[4] for t in targets]), layout


def initial(case):
    engine, entries, targets, keys, layout = case
    return review_boundary.plan_reviews(engine, entries, targets, "Overview", "Notes", set(), keys, layout)


def test_one_section_per_meaning_not_per_page_and_every_physical_quote_survives(monkeypatch):
    case = manuscript(monkeypatch)
    engine, entries, targets, keys, layout = case
    snapshot = deepcopy((entries, targets, engine.reader.chunks))
    units = sections(engine.reader, targets, layout)
    assert [(s.start, s.end, len(s.titles)) for s in units] == [(0, 3, 5), (3, 6, 5), (6, 17, 5)]
    prior = deepcopy(engine.state)
    plan(case)
    before = windows(engine.state, len(entries))
    assert before == [(0, 2), (2, 4), (4, 6), (6, 12), (12, 17)]
    prices = [pricing.quote(engine.reader, batch(case, a)) for a, _ in before]
    engine.state = prior
    initial(case)
    after = windows(engine.state, len(entries))
    assert after == [(0, 6), (6, 12), (12, 17)]
    assert cuts(after, units) == {6: 1} and len(cuts(before, units)) == 3
    assert (entries, targets, engine.reader.chunks) == snapshot
    assert all(layout[i - 1] != layout[i] for i, _ in after if i)
    quotes = [pricing.quote(engine.reader, batch(case, a)) for a, _ in after]
    assert sum(q.amount for q in quotes) <= sum(q.amount for q in prices)
    assert all(quotes[0].covers(p) and p.panels.items() <= quotes[0].panels.items() for p in prices[:3])
    assert quotes[1].covers(prices[3]) and quotes[2].covers(prices[4])
    assert batch(case).key == keys.key(0, 6)
    assert not batch(case).section_guide
    assert batch(case, 6).section_guide[0]["order"] == [*range(1, 7), *(t[2]["title"] for t in targets[12:])]
    assert batch(case, 12).section_guide[0]["order"] == [*(t[2]["title"] for t in targets[6:12]), *range(1, 6)]
    assert _savings(engine.state) == 0


def test_a_page_crosses_an_outline_change_without_dividing_a_whole_neighbour():
    entries = [{"note": {"title": str(i)}} for i in range(18)]
    layout = {i: ("doc", i // 2) for i in range(18)}
    units = [Section(0, 6, ("First",)), Section(6, 11, ("Second",)), Section(11, 18, ("Third",))]
    old = [(0, 4), (4, 8), (8, 10), (10, 18)]
    selected = propose(entries, layout, units, old, set())
    assert cuts(selected, units) == {6: 1}
    assert len(selected) == 3 and selected[0] == (0, 6)
    assert all(layout[i - 1] != layout[i] for i, _ in selected if i)
    assert old[0] in propose(entries, layout, units, old, {old[0]})


def test_cross_batch_cues_require_exact_evidence_and_never_erase_a_title(monkeypatch):
    _, _, targets, _, _ = manuscript(monkeypatch)
    targets[3][2]["citations"].append(targets[0][2]["citations"][0])
    targets[3][4].append(targets[0][3])
    targets[4][2]["citations"].append({"segment_id": targets[0][3]["id"], "quote": "Invented"})
    targets[4][4].append(targets[0][3])
    unit = outline(Section(0, 5, ("Efron",)), targets)
    first, last = (guides([unit], span)[0] for span in ((0, 2), (2, 5)))
    assert first["shared_quotes"] == last["shared_quotes"] == [[1, 4]]
    assert first["order"][3] == targets[3][2]["title"]
    assert last["order"][0] == targets[0][2]["title"]
    assert not guides([unit], (0, 5))


@pytest.mark.parametrize("reason", ["price", "credit", "context", "missing", "unknown", "image", "balance"])
def test_decline_before_installing_any_half_or_spending(monkeypatch, reason):
    case = manuscript(monkeypatch)
    engine, entries, targets, keys, layout = case
    plan(case)
    if reason == "credit":
        engine.state["review_shortfalls"] = {"6": {"key": "other", "extra": 1000000}}
    if reason == "balance":
        monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: False)
    real = pricing.quote

    def price(reader, b):
        q = real(reader, b)
        if b.section_guide:
            if reason == "context":
                return replace(q, amount=Decimal(99))
            if reason == "image":
                return replace(q, panels={(1,): b"changed"})
        if b.redistribution:
            if reason == "price":
                return replace(q, amount=Decimal(99))
            if reason == "missing":
                return replace(q, own={i: set() for i in q.own})
            if reason == "unknown":
                raise reading_budget.ReadingBudgetError("reading_budget_unknown_price_or_output_limit")
        return q

    monkeypatch.setattr(pricing, "quote", price)
    previous = deepcopy(engine.state)
    review_sections.regroup(engine, entries, targets, "Overview", "Notes", set(), keys, layout)
    assert engine.state == previous


def test_round_trip_preserves_prompt_and_every_individual_decision(monkeypatch):
    case = manuscript(monkeypatch)
    engine, _, targets, _, _ = case
    initial(case)
    engine.state = json.loads(json.dumps(engine.state))
    requests = {}

    def send(reader, b, report):
        assert b.key not in requests
        requests[b.key] = review_payload(reader, b)[1]
        return accepted(b)

    monkeypatch.setattr(execution, "ask_batch", send)
    first = run(case)
    assert len(requests) == 3
    assert [n["title"] for _, notes in first for n in notes] == [t[2]["title"] for t in targets]
    for b, _ in first[1:]:
        assert requests[b.key]["section_guide"] == b.section_guide
    engine.state = json.loads(json.dumps(engine.state))
    monkeypatch.setattr(pricing, "quote", lambda *_: pytest.fail("No repricing after acceptance"))
    assert [b.key for b, _ in run(case)] == [b.key for b, _ in first]


def test_final_coherence_uses_accepted_titles_and_keeps_findings_and_receipt(monkeypatch):
    case = manuscript(monkeypatch)
    engine, _, targets, _, _ = case
    initial(case)
    worker = engine.reader
    reviewed = [(c, {"notes": [t[2]]}) for c, t in zip(worker.chunks, targets, strict=True)]
    reviewed[6][1]["notes"] = []
    reviewed[7][1]["notes"][0] = {**targets[7][2], "title": "The scope determines citation detail"}
    checks = reviewed_sections(engine.state["review_sections"], reviewed, [targets[i][3] for i in (0, 6, 9)])
    assert len(checks) == 1 and len(checks[0]["titles"]) == 10
    assert checks[0]["titles"][0] == "The scope determines citation detail" and checks[0]["findings"] == [2, 3]
    assert not reviewed_sections(engine.state["review_sections"], reviewed[:-1], [])
    sent = []
    findings = [{"assessment": f"Grounded assessment {i}", "corrections": []} for i in range(3)]

    def ask(key, phase, payload, validate, schema, **options):
        assert phase == "source-synthesis" and payload["findings"] == findings
        sent.append(payload)
        return {"summary": "Citations must match the role of the source."}

    worker.ask = ask
    for _ in range(2):
        synthesize(engine, worker, engine.deps.reviewer, "Overview", "Notes", findings, sections=checks)
    assert len(sent) == 1 and sent[0]["section_review"] == checks
    checks[0]["titles"][0] = "A revised criterion"
    engine.state["review_section_budget"] = "0"
    synthesize(engine, worker, engine.deps.reviewer, "Overview", "Notes", findings, sections=checks)
    assert len(sent) == 2 and "section_review" not in sent[-1]


def test_incomplete_response_does_not_create_new_unpriced_ranges(monkeypatch):
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
    from backend.domains.llm_wiki.review_planning import recover_wave
    case = manuscript(monkeypatch)
    engine = case[0]
    initial(case)
    before = deepcopy(engine.state)
    failed = batch(case)
    with pytest.raises(IncompleteReadingBatch):
        recover_wave(engine, [(failed, IncompleteReadingBatch())], completed=1)
    assert engine.state == before and batch(case).key == failed.key


def test_resume_before_synthesis_receipt_does_not_switch_to_a_different_prompt(monkeypatch):
    engine = manuscript(monkeypatch)[0]
    engine.state["review_section_budget"] = "0.05"
    prompts = []

    def interrupted(key, phase, payload, validate, schema, **options):
        prompts.append(payload)
        if len(prompts) == 1:
            raise OSError("Interrupted after worker checkpoint")
        return {"summary": "Scope matters."}

    engine.reader.ask = interrupted
    checks = [{"path": ["Thesis"], "titles": ["Scope determines detail"], "findings": [1]}]

    def finish():
        return synthesize(engine, engine.reader, engine.deps.reviewer, "Map", "Notes",
                          [{"assessment": "OK", "corrections": []}], sections=checks)
    with pytest.raises(OSError):
        finish()
    engine.state = json.loads(json.dumps(engine.state))
    monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: False)
    assert finish() == "Scope matters."
    assert prompts[0]["section_review"] == checks and prompts[1] == prompts[0]


def test_geometry_cache_is_scoped_to_one_comparison_and_exact_retained_quotes(monkeypatch):
    engine = manuscript(monkeypatch)[0]
    plan_state = {"review_pool": {}}
    engine.state.update(plan_state)
    calls = []

    def find(sources, origins, retained):
        calls.append(retained)
        return {}

    engine.deps.pdf_quote_excerpts = find
    first = review_sections._probe(engine)
    second = review_sections._probe(engine)
    for probe in (first, first, second):
        probe.deps.pdf_quote_excerpts([{"id": 1}], [], [("1", "Same text")])
    second.deps.pdf_quote_excerpts([{"id": 1}], [], [])
    assert calls == [[("1", "Same text")], [("1", "Same text")], []]
    assert engine.reader.dependencies.pdf_quote_excerpts is find


def _labelled(monkeypatch, labels, per_page, prefix):
    pages = tuple(i // per_page + 2 for i in range(len(labels)))
    engine, entries, targets, _, layout = book(monkeypatch, pages=pages, observations=(12,) * len(labels))
    for label, entry, t in zip(labels, entries, targets, strict=True):
        node = {"key": f"{prefix}{label}", "title": f"Part {label}"}
        t[3]["locator"].update(section_path=[node], section=node["title"])
        entry["primary"]["locator"] = t[3]["locator"]
    return engine, entries, targets, ReviewCheckpointKeys(entries, [t[4] for t in targets]), layout


def test_printed_parent_does_not_hide_visual_subsections(monkeypatch):
    case = _labelled(monkeypatch, [1] * 4 + [2] * 8 + [3] * 4, 4, "pdf-typo:heading-")
    engine, _, targets, _, layout = case
    units = sections(engine.reader, targets, layout)
    assert [(s.start, s.end, s.titles[-1]) for s in units] == [(0, 4, "Part 1"), (4, 12, "Part 2"), (12, 16, "Part 3")]
    sent = []
    def accept(reader, b, report):
        sent.append((b.offset, len(b.entries)))
        return accepted(b)

    monkeypatch.setattr(execution, "ask_batch", accept)
    run(case)
    assert sorted(sent) == [(0, 4), (4, 8), (12, 4)]


@pytest.mark.parametrize("eligible", [True, False])
def test_unmerged_original_windows_are_a_valid_start_but_receipts_are_not(monkeypatch, eligible):
    case = _labelled(monkeypatch, [0] * 3 + [1] * 3, 2, "section-")
    engine, _, _, keys, _ = case
    previous = [batch(case, i) for i in (0, 2, 4)]
    assert [len(b.entries) for b in previous] == [2, 2, 2]
    prices = [pricing.quote(engine.reader, b) for b in previous]
    if not eligible:
        engine.state["reviewed_groups"][keys.key(0, 2)] = accepted(previous[0])[0]
        engine.state["reviewed_ranges"] = {"0": 2}
    initial(case)
    if not eligible:
        assert "review_pool" not in engine.state
        assert batch(case).key == previous[0].key
        return
    assert windows(engine.state, 6) == [(0, 6)]
    joint = pricing.quote(engine.reader, batch(case))
    assert joint.amount < sum(q.amount for q in prices)
    assert all(joint.covers(q) for q in prices)


def test_late_audit_addition_belongs_to_the_physical_section_even_without_initial_draft(monkeypatch):
    case = manuscript(monkeypatch)
    engine, _, targets, _, _ = case
    extra = {**targets[8][3], "id": "new", "text": "Each quotation must reproduce the consulted edition faithfully."}
    engine.reader.chunks[8]["segments"].append(extra)
    initial(case)
    reviewed = [(c, {"notes": [t[2]]}) for c, t in zip(engine.reader.chunks, targets, strict=True)]
    note = {**targets[8][2], "source_segment_id": "new", "title": "Quote the edition actually consulted",
            "citations": [{"segment_id": "new", "quote": extra["text"]}]}
    reviewed[8][1]["notes"].append(note)
    check, = reviewed_sections(engine.state["review_sections"], reviewed, [targets[1][3], extra, targets[11][3]])
    assert check["titles"] == [t[2]["title"] for t in targets[6:9]] + [note["title"]] + [t[2]["title"] for t in targets[9:]]
    assert check["findings"] == [2, 3]
