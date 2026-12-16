"""Reallocate review windows at a supported section transition. No provider or book data."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from types import SimpleNamespace

from PIL import Image
import pytest

from backend.domains.llm_wiki import review_boundary as boundary, semantic_review_execution as execution
from backend.domains.llm_wiki import pdf_visual_pages
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_review import review_material
from backend.services import reading_review_boundary as pricing, reading_budget
from backend.services.llm_wiki_reading_runtime import ReadingRuntime
from backend.tests.test_review_planning import sample, batch, plan


def render(path, digest, pages, *, reasons):
    canvas = Image.new("RGB", (20, 20 * len(pages)))
    for i, p in enumerate(pages):
        canvas.paste((p, 30, 40), (0, i * 20, 20, (i + 1) * 20))
    buffer = BytesIO()
    canvas.save(buffer, format="PNG")
    png = buffer.getvalue()
    return png, {"pages": pages, "png_sha256": sha256(png).hexdigest(),
                 "kind": "visual_pages", "reasons": {str(n): list(reasons[n]) for n in pages}}


def example(monkeypatch, *, link=True):
    monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", render)
    engine, _, targets, _, layout = sample((1, 2, 2, 3, 4, 5))
    reader = engine.reader
    reader.title, reader.language, reader.models = "Book", "en", []
    reader.pdf_visual_pages = {"doc": {p: ("image",) for p in range(1, 6)}}
    reader.pdf_origin_file = lambda origin: ("unused.pdf", "digest")
    reader.pdf_body_slices = {}
    reader.dependencies.reviewer = ReadingRuntime("review", "openai", "gpt-6.2-sol", "Check", 200000,
                                                  SimpleNamespace(behavior_resources=True, model_dump=lambda **kw: {"profile": {}}))
    engine.state["step"] = 0
    reader.warnings = []
    reader.phase = lambda *a: None
    reader.job_id = "current"
    plans = {}
    for i, target in enumerate(targets):
        source = target[3]
        path = source["locator"]["section_path"]
        if i >= 3:
            path[3] = {"key": "other", "title": "Criteria"}
            if i == 3:
                path.pop()
        source["text"] = f"The author calls for precise references to edition {i}."
        note = {"source_segment_id": str(i), "title": f"How to cite edition {i} accurately",
                "body_md": f"References to edition {i} should identify the exact work.",
                "citations": [{"segment_id": str(i), "quote": source["text"]}], "dimensions": {}}
        plans[str(i)] = {"notes": [note]}
    if link:
        child = targets[4][3]
        if link == "late":
            child = dict(deepcopy(child), id="late", order=7, text="Catalogue the relevant edition first.")
            child["locator"]["page"] = 5
            reader.chunks[-1]["segments"].append(child)
            plans["3"]["evidence_segments"] = [child]
        plans["3"]["notes"][0]["citations"].append({"segment_id": child["id"], "quote": child["text"]})
    _, entries, targets = review_material(reader, plans)
    for i, entry in enumerate(entries):
        entry["prior_observations"] = ["Verify the original edition."] * (11 if i in (2, 3) else 16)
    return engine, entries, targets, ReviewCheckpointKeys(entries, [t[4] for t in targets]), layout


def shift(case):
    engine, entries, targets, keys, layout = case
    return boundary.redistribute(engine, entries, targets, "Overview", "Notes", set(), keys, layout)


def test_same_page_stays_together_and_opener_reaches_its_child(monkeypatch):
    case = example(monkeypatch)
    engine, _, targets, keys, _ = case
    plan(case)
    before = [batch(case, i) for i in [0, 2, 4]]
    assert [len(b.entries) for b in before] == [2, 2, 2]
    prices = [pricing.quote(engine.reader, b) for b in before]
    assert shift(case)
    after = [batch(case, i) for i in [0, 3]]
    assert [t for b in after for t in b.targets] == targets
    assert [b.key for b in after] == [keys.key(i, 3) for i in (0, 3)]
    quotes = [pricing.quote(engine.reader, b) for b in after]
    assert list(quotes[0].panels) == [(1,), (2, 3)]
    assert list(quotes[1].panels) == [(2, 3), (4,), (5,)]
    for i, new in enumerate(quotes):
        assert all(new.covers(q) for q in prices[i:i + 2])
    assert sum(q.amount for q in quotes) < sum(q.amount for q in prices)
    assert sum(q.output for q in quotes) <= sum(q.output for q in prices)
    engine.state = json.loads(json.dumps(engine.state))
    assert [pricing.quote(engine.reader, batch(case, i)) for i in (0, 3)] == quotes


def simulate_quote(monkeypatch, reason):
    quoted = pricing.quote

    def adverse(reader, part):
        q = quoted(reader, part)
        if not part.redistribution:
            return q
        if reason == "capacity":
            raise ReadingInputTooLarge()
        if reason == "price":
            return replace(q, amount=Decimal("1000"))
        if reason == "text":
            return replace(q, text_bound=10000000)
        if reason == "output":
            return replace(q, output=18432)
        if reason == "binding":
            return replace(q, choices=set())
        if reason == "anchor":
            return replace(q, own={i: set() for i in q.own})
        return q

    monkeypatch.setattr(pricing, "quote", adverse)


@pytest.mark.parametrize("reason", ["unrelated", "sibling", "broken", "changed", "price", "remaining",
                                    "output", "capacity", "binding", "anchor", "input", "text"])
def test_any_loss_leaves_the_original_plan_untouched(monkeypatch, reason):
    case = example(monkeypatch, link=reason != "unrelated")
    engine, entries, targets, _, _ = case
    if reason == "sibling":
        for t in targets[4:]:
            t[3]["locator"]["section_path"][3]["key"] = "elsewhere"
    elif reason == "broken":
        targets[3][3]["locator"]["section_path"] = []
    elif reason == "remaining":
        monkeypatch.setattr(reading_budget, "fits_remaining", lambda amount: False)
    elif reason == "changed":
        def different(*args, **kwargs):
            pages = args[2]
            png, manifest = render(*args, **kwargs)
            if pages == [2]:
                png, _ = render(None, None, [1], reasons={1: ("image",)})
                manifest["png_sha256"] = sha256(png).hexdigest()
            return png, manifest
        monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", different)
    plan(case)
    before = deepcopy(engine.state)
    simulate_quote(monkeypatch, reason)
    if reason == "input":
        engine.reader.budget = engine.deps.count_tokens(json.dumps(entries[:2])) * 3
    assert not shift(case)
    assert engine.state == before


def test_reallocated_capacity_only_for_single_call_visual_review(monkeypatch):
    from backend.services.agent_behavior import operation_input
    from backend.services.llm_wiki_reading_runtime import compact_structured_input
    from backend.services.reading_performance import output_allowance

    reader = example(monkeypatch)[0].reader
    runtime = reader.dependencies.reviewer
    data = {"notes": [{}] * 9, "phase": "verify", "visual_pages": {"pages": [2, 3]},
            "reading_engine": "semantic", "_review_output_tokens": 18432, "_review_redistribution": True}

    def operation(envelope):
        return runtime._reading_operation(compact_structured_input(json.dumps(envelope)), {}, 150, envelope)

    op = operation(data)
    assert output_allowance(op) == 18432
    assert "redistribution" not in operation_input(op, provider="openai")
    assert output_allowance(operation({**data, "visual_pages": None})) == 8192
    assert output_allowance(operation({**data, "_review_redistribution": False})) == 8192
    assert output_allowance(operation({**data, "_review_output_tokens": 18433})) == 8192
    assert output_allowance(op.model_copy(update={"max_model_calls": 2})) == 8192


def run(case):
    engine, entries, targets, _, layout = case
    return list(execution.review_batches(engine, entries, targets, "Overview", "Notes", set(), layout_pages=layout))


def accepted(b):
    return {"assessment": "OK", "changes": [], "unresolved_issues": [], "warnings": []}, [], b.retrieved


@pytest.mark.parametrize("error", [ReadingInputTooLarge(), reading_budget.ReadingBudgetError("reading_budget_exhausted")])
def test_preflight_decline_restores_both_original_neighbours_before_the_second_runs(monkeypatch, error):
    case = example(monkeypatch)
    sent = []
    def answer(reader, b, report):
        sent.append((b.offset, len(b.entries)))
        if b.redistribution:
            raise error
        return accepted(b)

    monkeypatch.setattr(execution, "ask_batch", answer)
    assert [b.offset for b, _ in run(case)] == [0, 2, 4]
    assert sent[0] == (0, 3)
    assert sorted(sent[1:]) == [(0, 2), (2, 2), (4, 2)]


@pytest.mark.parametrize("error", [ReadingInputTooLarge(), reading_budget.ReadingBudgetError("reading_budget_exhausted")])
def test_second_decline_resumes_only_the_unpaid_group(monkeypatch, error):
    case = example(monkeypatch)
    engine = case[0]
    sent = []
    def answer(reader, b, report):
        sent.append((b.offset, len(b.entries)))
        if len(sent) == 2:
            raise error
        return accepted(b)

    monkeypatch.setattr(execution, "ask_batch", answer)
    with pytest.raises(type(error)):
        run(case)
    engine.state = json.loads(json.dumps(engine.state))
    assert engine.state["reviewed_ranges"] == {"0": 3}
    assert [b.offset for b, _ in run(case)] == [0, 3]
    assert sent == [(0, 3), (3, 3), (3, 3)]
    run(case)
    assert len(sent) == 3


@pytest.mark.parametrize("error", [ReadingInputTooLarge(), reading_budget.ReadingBudgetError("reading_budget_exhausted")])
def test_paid_evidence_round_cannot_reopen_original_boundaries(monkeypatch, error):
    case = example(monkeypatch)
    def answer(reader, b, report):
        reading_budget._record_attempt("first", Decimal("0.01"))
        raise error

    monkeypatch.setattr(execution, "ask_batch", answer)
    with pytest.raises(type(error)):
        run(case)
    assert set(case[0].state["review_pool"]) == {"0", "3"}


def test_complete_pair_preserves_the_original_savings_for_other_windows(monkeypatch):
    from backend.domains.llm_wiki.review_planning import _savings
    from backend.tests.test_review_planning import _accept
    engine, entries, targets, _, layout = example(monkeypatch)
    entries[0]["prior_observations"] += ["Check all dates."] * 15
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, layout
    plan(case)
    before = deepcopy(engine.state)
    for i in [0, 2, 4]:
        _accept(case, batch(case, i))
    available = _savings(engine.state)
    engine.state = before
    assert shift(case)
    first, second = batch(case), batch(case, 3)
    assert first.payload["_review_output_tokens"] == 10240
    _accept(case, first)
    assert _savings(engine.state) < available
    _accept(case, second)
    assert _savings(engine.state) == available


@pytest.mark.parametrize("kind", ["within", "sibling", "invalid"])
def test_opening_must_cite_its_child_even_beyond_the_last_primary(monkeypatch, kind):
    case = example(monkeypatch, link="late")
    opener = case[2][3]
    assert [s["id"] for s in opener[4] if s["id"] == "4"] == ["4"]  # implicit neighbour
    if kind == "invalid":
        opener[2]["citations"][-1]["quote"] = "Text from another edition."
    if kind == "sibling":
        case[0].reader.chunks[-1]["segments"][-1]["locator"]["section_path"][-1]["key"] = "new-section"
    plan(case)
    assert bool(shift(case)) is (kind == "within")


@pytest.mark.parametrize("change", ["absent", "pixels"])
@pytest.mark.parametrize("page", [1, 4])
def test_unavailable_panel_stops_before_transmission_and_resumes_exact_range(monkeypatch, change, page):
    case = example(monkeypatch)
    engine = case[0]
    sent = []
    failing = False

    def unsteady(path, digest, pages, *, reasons):
        if failing and page in pages:
            if change == "absent":
                return None
            png, _ = render(path, digest, [9], reasons={9: ("image",)})
            _, manifest = render(path, digest, pages, reasons=reasons)
            return png, {**manifest, "png_sha256": sha256(png).hexdigest()}
        return render(path, digest, pages, reasons=reasons)

    def send(key, phase, payload, check, schema, **kw):
        assert kw["executor"].correction_crop
        sent.append(payload["visual_pages"]["pages"])
        return {"assessment": "OK", "changes": [], "warnings": [], "unresolved_issues": []}

    def review(reader, b, report):
        nonlocal failing
        failing = True
        return execution._ask_rounds(reader, b, report)

    engine.reader.ask = send
    monkeypatch.setattr(execution, "ask_batch", review)
    monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", unsteady)
    with pytest.raises(execution.ReadingCheckpointUnavailable):
        run(case)
    assert sent == ([] if page == 1 else [[1, 2, 3]])
    assert set(engine.state["review_pool"]) == {"0", "3"}
    engine.state = json.loads(json.dumps(engine.state))
    monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", render)
    assert [b.offset for b, _ in run(case)] == [0, 3]
    assert sorted(sent) == [[1, 2, 3], [2, 3, 4, 5]]


@pytest.mark.parametrize(("rates", "tokenizer", "allowed"), [
    ((2, 10), True, True),
    ((2.5, 12.5), True, False),
    (None, True, False),
    ((2, 10), False, False),
])
def test_budget_uses_active_catalog_for_both_requests_without_spending(monkeypatch, rates, tokenizer, allowed):
    from backend.agent import model_catalog
    from backend.services import agent_context_budget
    from contextlib import closing
    import sqlite3

    # Keep the tariff comparison independent of the runner's tokenizer cache.
    # Without an encoding the conservative UTF-8 quote exceeds the same budget.
    encoding = SimpleNamespace(name="fixture", encode=lambda text, **kw: range(len(text) // 4))
    monkeypatch.setattr(agent_context_budget, "_available_encoding", lambda *a, **kw: encoding if tokenizer else None)
    case = example(monkeypatch)
    plan(case)
    row = {"id": "gpt-6.2-sol", "pricing_known": False}
    if rates:
        row.update(cost_in=rates[0], cost_out=rates[1], pricing_known=True)
    monkeypatch.setattr(model_catalog, "catalog_provider", lambda _: {"models": [row]})
    with closing(sqlite3.connect(":memory:")) as db:
        monkeypatch.setattr(reading_budget.ledger, "connect", lambda: db)
        identifier = reading_budget.configure(0.30)
        with reading_budget.session(identifier), reading_budget.attempted_requests() as attempted:
            assert bool(shift(case)) is allowed
            assert not attempted
            assert db.execute("SELECT COUNT(*) FROM reading_reservations").fetchone()[0] == 0
