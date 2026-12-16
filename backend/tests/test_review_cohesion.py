"""Check the real PDF planning, evidence, pricing and restart path without a provider."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import json

import pytest

from backend.agent import model_catalog
from backend.domains.llm_wiki import review_cohesion as cohesion, semantic_review_execution as execution
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_cohesion_plan import Planner, Capacity
from backend.domains.llm_wiki.review_pool import review_payload
from backend.domains.llm_wiki.review_section_plan import Section, windows
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.services import reading_budget, reading_review_boundary as pricing
from backend.services.reading_performance import output_allowance
from backend.services.reading_section_capacity import check_price
from backend.services.reading_visual_message import validate_reading_crop
from backend.tests.test_indexed_pdf_review import book
from backend.tests.test_review_boundary import accepted, run
from backend.tests.test_review_planning import batch
from backend.tests.test_review_sections import initial


def example(monkeypatch, *, limit=98304, size=39, break_at=None):
    pages = tuple(i // 3 + 2 for i in range(size))
    engine, entries, targets, _, layout = book(monkeypatch, pages=pages, observations=(9,) * size)
    for i, t in enumerate(targets):
        path = [{"key": str(j), "title": f"Part {j}"} for j in range(4)]
        path.append({"key": "other" if break_at and i >= break_at else "editions", "title": "Citations"})
        t[3]["locator"]["section_path"] = path
        entries[i]["primary"]["locator"] = t[3]["locator"]
    meta = {"tags": ["vision"], "context_window": 1050000}
    if limit is not None:
        meta["max_output_tokens"] = limit
    monkeypatch.setattr(model_catalog, "catalog_model_metadata_index", lambda: {"openai:gpt-6.2-sol": meta})
    return engine, entries, targets, ReviewCheckpointKeys(entries, [t[4] for t in targets]), layout


def test_whole_section_survives_queue_and_restart_with_one_decision_per_note(monkeypatch):
    case = example(monkeypatch)
    engine, entries, targets, *_ = case
    calls = []

    def send(reader, group, report):
        calls.append(group.key)
        assert group.entries == entries and group.targets == targets
        q = pricing.quote(reader, group)
        assert len(q.panels) > 3 and q.output > 16_384
        assert q.reservation == group.redistribution["reservation"]
        return accepted(group)

    monkeypatch.setattr(execution, "ask_batch", send)
    first = run(case)
    assert len(calls) == len(first) == 1
    assert [n["title"] for group, notes in first for n in notes] == [t[2]["title"] for t in targets]
    engine.state = json.loads(json.dumps(engine.state))
    monkeypatch.setattr(execution, "ask_batch", lambda *_: pytest.fail("A paid range cannot be sent again"))
    assert [g.key for g, _ in run(case)] == calls


def test_unpublished_output_cap_uses_smaller_decisions_with_all_sources_and_bodies(monkeypatch):
    case = example(monkeypatch, limit=None)
    engine, entries, targets, _, _ = case
    initial(case)
    engine.state = json.loads(json.dumps(engine.state))
    spans = windows(engine.state, len(entries))
    assert len(spans) == 2
    groups = [batch(case, a) for a, _ in spans]
    assert [t for g in groups for t in g.targets] == targets
    prices = []
    for group in groups:
        _, data = review_payload(engine.reader, group)
        order = data["review_units"][0]["order"]
        assert [p for p in order if isinstance(p, int)] == list(range(1, len(group.entries) + 1))
        assert [group.entries[v - 1]["note"]["body_md"] if isinstance(v, int) else v["body"]
                for v in order] == [e["note"]["body_md"] for e in entries]
        prices.append(pricing.quote(engine.reader, group))
    assert prices[0].panels == prices[1].panels and prices[0].choices == prices[1].choices
    assert set(prices[0].primary).isdisjoint(prices[1].primary)
    assert set(prices[0].primary) | set(prices[1].primary) == set(range(39))


def test_review_boundary_shares_the_physical_page_but_not_its_decisions(monkeypatch):
    case = example(monkeypatch, size=51, break_at=25)
    engine, entries, _, _, layout = case
    initial(case)
    assert windows(engine.state, len(entries)) == [(0, 25), (25, 51)]
    left, right = [pricing.quote(engine.reader, batch(case, start)) for start in (0, 25)]
    common = layout[24][1]
    assert common == layout[25][1]
    assert any(common in pages and right.panels[pages] == png for pages, png in left.panels.items()
               if pages in right.panels)
    assert set(left.primary) == set(range(25)) and set(right.primary) == set(range(25, 51))


def test_stale_sibling_never_silently_changes_review_context(monkeypatch):
    case = example(monkeypatch, limit=None)
    initial(case)
    engine, entries, targets, _, layout = case
    entries[-1]["note"]["body_md"] += " Changed."
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    with pytest.raises(ReadingCheckpointUnavailable):
        batch((engine, entries, targets, keys, layout))


@pytest.mark.parametrize("reason", ["cost", "funds", "quote", "capacity", "loss"])
def test_failed_preflight_keeps_the_entire_previous_plan(monkeypatch, reason):
    case = example(monkeypatch)
    engine, entries, targets, keys, layout = case
    with monkeypatch.context() as m:
        m.setattr(cohesion, "consolidate", lambda *args: False)
        initial(case)
    saved = deepcopy(engine.state)
    old = pricing.quote

    def price(reader, group):
        q = old(reader, group)
        if not q.reservation:
            return q
        if reason == "cost":
            return replace(q, amount=Decimal("1000"))
        if reason == "quote":
            return replace(q, choices=set())
        if reason == "loss":
            return replace(q, primary={})
        return q

    monkeypatch.setattr(pricing, "quote", price)
    if reason == "funds":
        monkeypatch.setattr(reading_budget, "fits_remaining", lambda _: False)
    if reason == "capacity":
        engine.deps.reviewer.snapshot.profile = {"max_tokens": 16384}
    assert not cohesion.consolidate(engine, entries, targets, "Overview", "Notes", set(), keys, layout)
    assert engine.state == saved


def test_verified_wire_rejects_price_changes_and_unbound_images(monkeypatch):
    case = example(monkeypatch)
    engine = case[0]
    initial(case)
    group = batch(case)
    runtime, _ = review_payload(engine.reader, group)
    wires = []
    original = pricing.reading_message

    def record(op, provider, png):
        wires.append(op)
        return original(op, provider, png)

    monkeypatch.setattr(pricing, "reading_message", record)
    q = pricing.quote(engine.reader, group)
    op = wires[0]
    assert output_allowance(op) == q.output and op.max_model_calls == 1
    check_price(runtime, op, op.output_schema)
    with pytest.raises(ValueError):
        validate_reading_crop(op, tuple(reversed(runtime.correction_crop)))
    ordinary = op.model_copy(update={"options": {**op.options, "reading_full_review": False}})
    with pytest.raises(ValueError):
        validate_reading_crop(ordinary, runtime.correction_crop)
    monkeypatch.setattr(model_catalog, "catalog_model_cost", lambda *a, **k: {"cost_in": 3, "cost_out": 10})
    with pytest.raises(ReadingInputTooLarge):
        check_price(runtime, op, op.output_schema)


def test_overflow_respects_shared_citation_and_chapter_boundaries():
    entries = [{"note": {"title": str(i), "body_md": "Text"}} for i in range(12)]
    units = [Section(0, 8, ("Chapter", "First"), chapter="a"), Section(8, 12, ("Chapter", "Second"), chapter="b")]
    layout = {i: ("doc", i + 1) for i in range(12)}
    planner = Planner({"review_pool": {}}, entries, units, [(0, 4), (4, 8), (8, 12)], layout,
                      [{"start": 0, "links": [[4, 5]]}])
    decisions = planner.propose(Capacity(5, 6, 32768), set(), split=True)
    assert [d.context for d in decisions] == [(0, 8), (0, 8), (8, 12)]
    assert decisions[0].end in (3, 5)
    assert [d.span for d in planner.propose(Capacity(20, 20, 65536), set(), split=False)] == [(0, 8), (8, 12)]


def test_chapter_opener_respects_distinct_identity(monkeypatch):
    engine, entries, targets, _, layout = example(monkeypatch)
    for i, t in enumerate(targets):
        path = [{"key": "chapter-b" if i else "chapter-a", "title": "Introduction"}]
        if i:
            path.append({"key": "examples", "title": "Examples"})
        t[3]["locator"]["section_path"] = path
        entries[i]["primary"]["locator"] = t[3]["locator"]
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    initial((engine, entries, targets, keys, layout))
    for slot in engine.state["review_pool"].values():
        saved = slot.get("redistribution", {})
        if "scope" in saved:
            start, end, _ = saved["scope"]
            assert start >= 1 or end <= 1


def test_deferred_section_preserves_the_next_unanswered_window(monkeypatch):
    from backend.domains.llm_wiki.semantic_review_findings import defer_review, ReportedJointIssues
    case = example(monkeypatch, size=51, break_at=25)
    engine, entries, _, keys, _ = case
    engine.reader.resume_job_id = None
    initial(case)
    first, sibling = batch(case), batch(case, 25)
    defer_review(engine, first, ReportedJointIssues(["Clarify all claims"], "reading_quality_unresolved: clarify"), set(), keys)
    engine.state = json.loads(json.dumps(engine.state))
    found = []
    pos = 0
    while pos < len(entries):
        group = batch(case, pos)
        pos += len(group.entries)
        found.append((group.offset, pos))
    assert found == [(0, 25), (25, 51)]
    assert batch(case, 25).redistribution == sibling.redistribution



def test_unscoped_evidence_round_keeps_section_context_and_gets_a_new_reservation(monkeypatch):
    from backend.domains.llm_wiki.chunking import encoded
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.pdf_review_excerpts import quote_bindings
    from backend.services.reading_correction_facsimile import bind_image

    case = example(monkeypatch)
    initial(case)
    reader = case[0].reader
    group = batch(case)
    rounds = []

    def ask(key, phase, payload, check, schema, **options):
        runtime = options["executor"]
        evidence = options["quote_evidence"]
        bindings = quote_bindings(evidence)
        data = {"phase": phase, "resource": reader.title, "language": reader.language, **payload}
        if len({a for a, _ in bindings}) < len(set(bindings)):
            data["pdf_quote_sources"] = bindings
        data = ContextualReader._review_request(reader, data, phase, options["page_context"], evidence, bindings,
                                                 options["offer_excerpts"], options["pdf_citations"])
        _, text, schema, size = runtime._structured_input(encoded(data), data)
        op = runtime._reading_operation(text, schema, 150, data)
        bind_image(op, data, runtime.correction_crop)
        assert size < runtime.input_budget
        check_price(runtime, op, schema)
        validate_reading_crop(op, runtime.correction_crop)
        assert json.loads(text)["review_units"] == group.redistribution["units"]
        rounds.append((runtime.section_reservation, output_allowance(op)))
        answer = accepted(group)[0]
        if len(rounds) == 1:
            answer["evidence_requests"] = [dict(note=2, document="Book", query="edition", pages=[1],
                                                 reason="Check attribution.", others_final=False)]
        check(answer)
        return answer

    reader.ask = ask
    execution._ask_rounds(reader, group, None)
    assert len(rounds) == 2 and rounds[0][0] and rounds[1][0] is None
    assert rounds[0][1] == rounds[1][1] == group.payload["_review_output_tokens"]



def test_joint_assessment_uses_all_bound_panels_after_a_finding(monkeypatch):
    from backend.domains.llm_wiki.chunking import encoded
    from backend.services.reading_correction_facsimile import bind_image

    case = example(monkeypatch)
    initial(case)
    reader = case[0].reader
    group = batch(case)
    phases = []

    class Assessed(Exception):
        pass

    def ask(key, phase, payload, check, schema, **options):
        runtime = options["executor"]
        phases.append(phase)
        if phase == "source-assessment":
            data = {"phase": phase, "resource": reader.title, "language": reader.language, **payload}
            _, text, schema, size = runtime._structured_input(encoded(data), data)
            op = runtime._reading_operation(text, schema, 150, data)
            bind_image(op, data, runtime.correction_crop)
            assert size <= runtime.input_budget and len(runtime.correction_crop) > 3
            validate_reading_crop(op, runtime.correction_crop)
            check_price(runtime, op, schema)
            assert runtime.section_reservation is None
            assert not op.options.get("reading_full_review")
            raise Assessed()
        answer = accepted(group)[0]
        if len(phases) == 1:
            answer.update(unresolved_issues=["note_39: Check attribution"], evidence_requests=[
                dict(note=39, document="Book", query="edition", pages=[1], reason="Check attribution.", others_final=False)])
        else:
            entry = payload["notes"][38]
            answer["changes"] = [dict(note=39, replacement=dict(entry["note"], body_md=entry["primary"]["text"]))]
        check(answer)
        return answer

    reader.ask = ask
    with pytest.raises(Assessed):
        execution._ask_rounds(reader, group, None)
    assert phases == ["verify", "verify", "source-assessment"]


@pytest.mark.parametrize("position", [1, 7, 19, 25])
def test_scoped_dispute_does_not_consume_the_next_section(monkeypatch, position):
    from backend.domains.llm_wiki.semantic_review_findings import defer_review, ReportedJointIssues
    case = example(monkeypatch, size=51, break_at=25)
    engine, entries, _, keys, _ = case
    engine.reader.resume_job_id = None
    initial(case)
    first, sibling = batch(case), batch(case, 25)
    issue = ReportedJointIssues([f"note_{position}: Check attribution."], "reading_quality_unresolved: clarify")
    defer_review(engine, first, issue, set(), keys)
    engine.state = json.loads(json.dumps(engine.state))
    found = []
    pos = 0
    while pos < len(entries):
        group = batch(case, pos)
        pos += len(group.entries)
        found.append((group.offset, pos))
    assert (position - 1, position) in found
    assert found[-1] == (25, 51)
    assert group.key == sibling.key and group.redistribution == sibling.redistribution


def test_complete_receipts_replay_without_reattaching_visual_pages(monkeypatch):
    case = example(monkeypatch)
    engine, entries, targets, _, _ = case
    monkeypatch.setattr(execution, "ask_batch", lambda reader, b, report: accepted(b))
    first = run(case)
    engine.state = json.loads(json.dumps(engine.state))
    monkeypatch.setattr(execution, "ask_batch", lambda *_: pytest.fail("A paid range cannot be sent again"))
    replay = list(execution.review_batches(engine, entries, targets, "Overview", "Notes", set(),
                                           layout_pages={}, checkpoints_only=True))
    assert [b.key for b, _ in replay] == [b.key for b, _ in first]


def test_unaffordable_whole_request_falls_back_before_any_dispatch(monkeypatch):
    case = example(monkeypatch)
    engine, entries, *_ = case
    old = pricing.quote
    priced = []

    def price(reader, group):
        q = old(reader, group)
        if q.reservation:
            priced.append(len(group.entries))
            if len(group.entries) == len(entries):
                return replace(q, amount=Decimal("1000"))
        return q

    monkeypatch.setattr(pricing, "quote", price)
    initial(case)
    spans = windows(engine.state, len(entries))
    assert len(spans) == 2 and priced == [len(entries), *(b - a for a, b in spans)]
    assert all(batch(case, a).redistribution["scope"][:2] == [0, len(entries)] for a, _ in spans)


@pytest.mark.parametrize("position, refusal", [
    (1, "layout"), (2, None), (12, "budget"), (12, "capacity"), (24, None), (1, "overflow"),
])
def test_interrupted_section_replays_only_unpaid_notes(monkeypatch, position, refusal):
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.pdf_review_excerpts import quote_bindings
    from backend.domains.llm_wiki.review_prefix import InterruptedReview, recover_review
    from backend.domains.llm_wiki.semantic_quote_selection import quote_selection

    overflow = refusal == "overflow"
    case = example(monkeypatch, limit=None) if overflow else example(monkeypatch, size=51, break_at=25)
    engine, entries, targets, keys, _ = case
    engine.reader.resume_job_id = None
    initial(case)
    first = batch(case)
    sibling = batch(case, len(first.entries))
    full = pricing.quote(engine.reader, first)

    def cut(reader, group, report):
        if group.offset:
            return accepted(group)
        _, payload = review_payload(reader, group)
        data = {"phase": "verify", "resource": reader.title, "language": reader.language, **payload}
        request = ContextualReader._review_request(reader, data, "verify", None, group.evidence,
                                                    quote_bindings(group.evidence), True, [])
        selection = quote_selection(request)
        changes = {f"note_{n}": None for n in range(1, position)}
        changes[f"note_{position}"] = {"title": None, "body": group.entries[position - 1]["primary"]["text"],
                                       "properties": {}, "own": selection.primary_ids[position - 1], "also": []}
        answer = dict(assessment="Read source", warnings=[], unresolved_issues=[], source_limitations=[],
                      evidence_requests=[], changes=changes)
        error = InterruptedReview(json.dumps(answer)[:-2] + f', "note_{position + 1}": nu')
        error.selection = selection
        recover_review(error, group, reader)
        assert error.recovered and set(error.recovered.accepted) == {position - 1}
        raise error

    monkeypatch.setattr(execution, "ask_batch", cut)
    with pytest.raises(InterruptedReview):
        run(case)
    engine.state = json.loads(json.dumps(engine.state))
    assert engine.state["reviewed_ranges"][str(position - 1)] == 1
    if sibling.key not in engine.state["reviewed_groups"]:
        execution.store_result(engine, sibling, accepted(sibling))
    paid = set(engine.state["reviewed_groups"])
    if position == 1:
        monkeypatch.setattr(execution, "ask_batch", lambda *_: pytest.fail("Missing PDF"))
        with monkeypatch.context() as m:
            m.setattr(engine.reader, "pdf_visual_pages", {})
            with pytest.raises(ReadingCheckpointUnavailable):
                run((engine, entries, targets, keys, {}))
    sent = []

    def resume(reader, group, report):
        assert group.key not in paid and not group.offset < position <= group.offset + len(group.entries)
        sent.append((group.offset, len(group.entries)))
        if not group.offset and len(group.entries) > 1:
            if refusal == "budget":
                raise reading_budget.ReadingBudgetError("reading_budget_exhausted")
            if refusal == "capacity":
                raise ReadingInputTooLarge()
        runtime, payload = review_payload(reader, group)
        assert runtime and runtime.section_reservation is None
        order = payload["review_units"][0]["order"]
        bodies = [group.entries[v - 1]["note"]["body_md"] if isinstance(v, int) else v["body"] for v in order]
        expected = entries if overflow else first.entries
        assert bodies == [e["note"]["body_md"] for e in expected]
        q = pricing.quote(reader, group)
        assert q.panels == full.panels and q.choices == full.choices
        return accepted(group)

    monkeypatch.setattr(execution, "ask_batch", resume)
    replay = run(case)
    assert sent and [t for group, _ in replay for t in group.targets] == targets
    assert replay[-1][0].key == sibling.key
    if refusal in ("budget", "capacity"):
        assert sent[0][1] > 1 and (0, 1) in sent
    engine.state = json.loads(json.dumps(engine.state))
    engine.reader.pdf_visual_pages = {}
    monkeypatch.setattr(execution, "ask_batch", lambda *_: pytest.fail("Paid child"))
    restored = run((engine, entries, targets, keys, {}))
    assert [b.key for b, _ in restored] == [b.key for b, _ in replay]


def test_saved_only_pending_view_uses_anchored_pages_without_authorizing_dispatch(monkeypatch):
    from backend.domains.llm_wiki.semantic_review_findings import defer_review, ReportedJointIssues
    case = example(monkeypatch, size=51, break_at=25)
    engine, entries, targets, keys, _ = case
    engine.reader.resume_job_id = None
    initial(case)
    first, sibling = batch(case), batch(case, 25)
    issue = ReportedJointIssues(["Clarify all claims"], "reading_quality_unresolved: clarify")
    defer_review(engine, first, issue, set(), keys)
    execution.store_result(engine, sibling, accepted(sibling))
    engine.state = json.loads(json.dumps(engine.state))
    engine.reader.pdf_visual_pages = {}
    monkeypatch.setattr(execution, "ask_batch", lambda *_: pytest.fail("No paid calls"))
    replay = list(execution.review_batches(engine, entries, targets, "Overview", "Notes", set(),
                                           layout_pages={}, checkpoints_only=True, allow_unverified=True))
    assert [b.key for b, _ in replay] == [first.key, sibling.key]
    assert len(replay[0][1]) == 25 and all(n["review_status"] == "pending" for n in replay[0][1])
    assert len(replay[1][1]) == 26 and not any(n.get("review_status") == "pending" for n in replay[1][1])
    with pytest.raises(ReadingCheckpointUnavailable):
        batch((engine, entries, targets, keys, {}))
