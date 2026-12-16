"""Offline initial PDF grouping, evidence pooling, recovery and transport boundaries."""
from copy import deepcopy
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_planning import install_plan
from backend.domains.llm_wiki.review_sizing import rewrite_cost
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_review_execution import prepare_batch, recover_wave, review_window
from backend.services import reading_correction_facsimile as visual
from backend.services.agent_behavior import operation_input
from backend.services.llm_wiki_reading_runtime import ReadingRuntime, compact_structured_input
from backend.services.reading_budget import ReadingBudgetError
from backend.services.reading_performance import output_allowance
from backend.services.reading_visual_message import validate_reading_crop


def sample(pages=(1, 1, 2), length=5100):
    path = [{"key": str(i), "title": f"Part {i}"} for i in range(5)]
    sources = [{"id": str(i), "order": i + 1, "origin_label": "Book", "text": f"Source {i}.",
                "locator": {"page": page, "section": "Part 4", "section_path": deepcopy(path)}}
               for i, page in enumerate(pages)]
    chunks = [dict(kind="pdf", id=str(i), origin_id="doc", origin_label="Book", segments=[s])
              for i, s in enumerate(sources)]
    entries = [{"note": {"title": str(i), "body_md": "a" * length}} for i in range(len(sources))]
    targets = [(i, 0, entries[i]["note"], s, [s]) for i, s in enumerate(sources)]
    layout = {i: ("doc", page) for i, page in enumerate(pages)}
    deps = SimpleNamespace(count_tokens=lambda s: len(s) // 3, reviewer=SimpleNamespace(input_budget=100000))
    reader = SimpleNamespace(chunks=chunks, dependencies=deps, budget=100000, legacy_review=False, pdf_edges={},
                             relevant_index=lambda _, src, **kw: [{"ref": s["id"]} for s in src],
                             dimensions=[], granularity="balanced", origins=[])
    state = {"review_planning": 1, "review_continuity": 1, "hierarchical_reading": 1, "page_planning": 1,
             "reviewed_groups": {}, "autonomous_units": 1}
    engine = SimpleNamespace(reader=reader, state=state, deps=deps, save=lambda: None)
    keys = ReviewCheckpointKeys(entries, [[s] for s in sources])
    return engine, entries, targets, keys, layout


def plan(case):
    engine, entries, targets, keys, layout = case
    install_plan(engine.reader, engine.state, entries, targets, set(), keys, layout)


def batch(case, offset=0):
    engine, entries, targets, keys, layout = case
    return prepare_batch(engine, entries, targets, offset, "Overview", "Notes", set(), keys, layout)


def test_adjacent_reviews_keep_exact_anchors_retrieval_and_brain_links():
    case = sample()
    engine, entries, targets, keys, layout = case
    before = [batch(case, i) for i in range(len(entries))]
    assert [len(b.entries) for b in before] == [1, 1, 1]
    plan(case)
    merged = batch(case)
    assert merged.entries == entries and merged.targets == targets and merged.parts == (1, 1, 1)
    assert merged.payload["brain_notes"] == [{"ref": str(i)} for i in range(3)]
    assert set(map(encoded, merged.evidence)) == {encoded(s) for part in before for s in part.evidence}
    assert merged.key == keys.key(0, 3) and merged.defer_joins
    assert 115 * (960 + sum(map(rewrite_cost, entries))) <= 100 * merged.payload["_review_output_tokens"] <= 1638400
    engine.state = json.loads(json.dumps(engine.state))
    assert batch(case) == merged
    engine.state.update(reviewed_ranges={"1": 1}, reviewed_groups={keys.key(1, 1): {}})
    assert len(batch(case).entries) == len(batch(case, 1).entries) == 1


def test_page_trim_uses_shared_allowance_without_raising_the_total():
    case = sample((1, 1, 1, 2, 2, 2), length=3500)
    engine, entries, targets, keys, layout = case
    for target in targets[3:]:
        target[3]["locator"]["section_path"][-1]["key"] = "new"
    assert len(batch(case).entries) == 3 and len(batch(case, 3).entries) == 2
    plan(case)
    first, second = batch(case), batch(case, 3)
    assert (len(first.entries), len(second.entries)) == (3, 3)
    from backend.domains.llm_wiki.review_planning import funded_batches
    _accept(case, second)
    first, = funded_batches(engine.state, [first])
    assert first.payload["_review_output_tokens"] >= 960 + sum(map(rewrite_cost, entries[:3])) > 4096
    assert first.payload["_review_output_tokens"] + second.payload["_review_output_tokens"] <= 4096 + 4096 + 8192


@pytest.mark.parametrize("reason", ["legacy", "unknown", "changed", "different", "retry", "pending", "accepted"])
def test_exclude_unidentified_boundaries_and_previously_started_work(reason):
    case = sample((1, 1))
    engine, entries, targets, keys, layout = case
    if reason == "legacy":
        del engine.state["review_planning"]
    if reason == "unknown":
        targets[1][3]["locator"] = {"page": 1}
    if reason == "changed":
        targets[1][3]["locator"]["section_path"][-1]["key"] = "other"
    if reason == "different":
        layout[1] = ("other", 1)
    if reason == "pending":
        engine.state["pending_review_groups"] = {keys.key(1, 1): {"offset": 1, "size": 1}}
    if reason == "accepted":
        engine.state["reviewed_groups"] = {keys.key(1, 1): {}}
    plan(case)
    if reason == "retry":
        engine.state["review_range_limits"] = {"0": 1}
    assert len(review_window(engine.reader, engine.state, entries, 0, set(), keys, layout)[0]) == 1


@pytest.mark.parametrize("error", [ReadingInputTooLarge("panel"), ReadingBudgetError("reading_budget_exhausted")])
def test_preflight_returns_the_original_windows_and_keeps_their_keys(error):
    case = sample()
    before = [batch(case, i) for i in range(3)]
    plan(case)
    failed = batch(case)
    assert failed.parts
    assert not recover_wave(case[0], [(failed, error)], 0)
    plan(case)
    assert [batch(case, i) for i in range(3)] == before


def test_missing_verified_quote_rejects_the_union():
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
    case = sample((1, 1))
    engine, _, targets, _, _ = case
    # This retained option appears in the original scope only.
    targets[0][2]["citations"] = [{"segment_id": "0", "quote": "Source"}]
    targets[1][2]["citations"] = [{"segment_id": "1", "quote": "Source"}]
    def excerpts(sources, origins, retained):
        if len(retained) != 1:
            return {}
        return {segment_source_key(targets[0][3]): {"retained": [(0, 6)]}}
    engine.deps.pdf_quote_excerpts = excerpts
    plan(case)
    assert engine.state["review_pool"]
    assert len(batch(case).entries) == 1
    assert not engine.state["review_pool"]


@dataclass
class Runtime:
    correction_crop: object = None
    skill_id = "knowledge"
    performance_options = {"reading_pinned": True}
    _structured_operation = ReadingRuntime._structured_operation
    _reading_operation = ReadingRuntime._reading_operation


def test_verify_uses_original_digest_bound_panels_and_private_output_cap(monkeypatch):
    case = sample()
    plan(case)
    merged = batch(case)
    reader = case[0].reader
    reader.pdf_visual_pages = {"doc": {1: ("image",), 2: ("table",)}}
    def picture(runtime, reader, origin, pages, payload, **kw):
        assert len(pages) == 1
        data = b"\x89PNG\r\n\x1a\n" + bytes(pages)
        return replace(runtime, correction_crop=data), {**payload, "visual_pages": {
            "pages": pages, "reasons": {}, "png_sha256": sha256(data).hexdigest()}}
    monkeypatch.setattr(visual, "with_visual_pages", picture)
    runtime, request = visual.attach_review_panels(Runtime(), reader, [t[3] for t in merged.targets],
        {"phase": "verify", "reading_engine": "semantic", **merged.payload}, merged.parts)
    assert request["visual_pages"]["panel_pages"] == [[1], [2]]
    wire = compact_structured_input(encoded(request))
    operation = runtime._reading_operation(wire, merged.schema, 30, request)
    assert output_allowance(operation) == merged.payload["_review_output_tokens"] == 8192
    assert "_review_output_tokens" not in wire and "reading_review_output" not in operation_input(operation)
    visual.bind_image(operation, request, runtime.correction_crop)
    validate_reading_crop(operation, runtime.correction_crop)
    with pytest.raises(ValueError):
        visual.bind_image(operation, request, tuple(reversed(runtime.correction_crop)))
    operation.options["reading_review_output"] = 20000
    assert output_allowance(operation) == 4096


def test_old_typographic_heading_does_not_hide_two_printed_subsections():
    case = sample((1, 2, 3))
    engine, entries, targets, keys, layout = case
    for i, target in enumerate(targets, 1):
        target[3]["locator"]["section_path"] = [{"key": "pdf-typo:heading-1", "title": "Index"}]
        target[3]["text"] = f"I.{i}. The hierarchy of chapter {i}"
    plan(case)
    assert not engine.state["review_pool"]


def _accept(case, merged):
    state = case[0].state
    state["reviewed_groups"][merged.key] = {"assessment": "OK"}
    state.setdefault("reviewed_ranges", {})[str(merged.offset)] = len(merged.entries)


def test_delayed_response_margin_is_bound_only_after_donors_are_saved(monkeypatch):
    from backend.domains.llm_wiki import semantic_review_execution
    from backend.domains.llm_wiki.review_planning import dispatch
    case = sample((1, 2, 2, 2))
    engine, entries, targets, _, layout = case
    entries[0]["note"]["body_md"] = "a" * 24000
    targets[0][3]["locator"]["section_path"][-1]["key"] = "different"
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, layout
    plan(case)
    before, donor = batch(case), batch(case, 1)
    assert "_review_output_tokens" not in before.payload
    sent = []
    def queue(engine, batches, deferred, checkpoints):
        for item in batches:
            sent.append(item)
            _accept(case, item)
        return True
    monkeypatch.setattr(semantic_review_execution, "run_review_queue", queue)
    assert dispatch(engine, iter([before, donor]), set(), keys)
    assert [b.offset for b in sent] == [1, 0]
    funded = sent[1]
    request = {"phase": "verify", "reading_engine": "semantic", **funded.payload}
    operation = Runtime()._reading_operation(compact_structured_input(encoded(request)), funded.schema, 30, request)
    assert output_allowance(operation) == 960 + rewrite_cost(entries[0]) > 8192
    assert "review_shortfalls" not in engine.state


@pytest.mark.parametrize("reason", ["context", "budget", "missing_quote"])
def test_failed_coalescing_never_advances_output_savings(reason):
    from backend.domains.llm_wiki.review_planning import funded_batches
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
    case = sample((1, 1, 1, 2, 2, 2), length=3500)
    engine, _, targets, _, _ = case
    for target in targets[3:]:
        target[3]["locator"]["section_path"][-1]["key"] = "new"
    if reason == "missing_quote":
        for i, t in enumerate(targets[3:], 3):
            t[2]["citations"] = [{"segment_id": str(i), "quote": "Source"}]
        def excerpts(sources, origins, retained):
            return {segment_source_key(targets[-1][3]): {"retained": [(0, 6)]}} if len(retained) == 1 else {}
        engine.deps.pdf_quote_excerpts = excerpts
    plan(case)
    before, donor = batch(case), batch(case, 3)
    if reason != "missing_quote":
        error = ReadingInputTooLarge("panel") if reason == "context" else ReadingBudgetError("reading_budget_exhausted")
        assert not recover_wave(engine, [(donor, error)], 0)
    assert not batch(case, 3).parts
    delayed, = funded_batches(engine.state, [before])
    assert "_review_output_tokens" not in delayed.payload
    assert delayed == batch(case)


def test_contiguous_slices_keep_joint_source_numbers_during_panel_preflight(monkeypatch):
    from backend.agent import model_catalog
    from backend.domains.llm_wiki import pdf_visual_pages
    from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
    from backend.domains.llm_wiki.semantic_review import review_material
    from backend.domains.llm_wiki.semantic_review_execution import _ask_rounds
    engine, _, targets, _, layout = sample((1, 1))
    reader = engine.reader
    reviewer = Runtime()
    reviewer.provider, reviewer.model, reviewer.input_budget = "mock", "mock", 100000
    reviewer.count_tokens = lambda text, **kw: len(text) // 3
    reviewer.count_structured_tokens = ReadingRuntime.count_structured_tokens.__get__(reviewer)
    reader.title, reader.language, reader.models = "Book", "en", []
    reader.dependencies.reviewer = reviewer
    reader.pdf_origin_file = lambda _: ("book.pdf", "digest")
    reader.pdf_visual_pages = {"doc": {1: ("image",)}}
    plans = {}
    for i, target in enumerate(targets):
        source = target[3]
        source["id"] = "a"
        source["locator"].update(char_start=9 * i, char_end=9 * i + 9)
        citation = {"segment_id": "a", "quote": source["text"], "source_locator": source["locator"]}
        note = {**target[2], "source_segment_id": "a", "citations": [citation], "dimensions": {}}
        plans[str(i)] = {"notes": [note]}
    _, entries, targets = review_material(reader, plans)
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, layout
    plan(case)
    merged = batch(case)
    assert merged.parts == (1, 1)
    sent = []
    def ask(key, phase, payload, *args, **kw):
        selected = quote_selection({"phase": phase, **payload})
        assert payload["layout_evidence"] == {"document": "Book", "pages": {"1": ("image",)}}
        sent.append(json.loads(selected.input)["source_continuity_pairs"])
        return {"assessment": "OK", "unresolved_issues": [], "warnings": [], "changes": []}
    reader.ask = ask
    png = b"\x89PNG\r\n\x1a\n1"
    monkeypatch.setattr(model_catalog, "catalog_model_metadata_index", lambda: {"mock:mock": {"tags": ["vision"]}})
    monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", lambda *a, **k: (
        png, dict(pages=[1], png_sha256=sha256(png).hexdigest(), reasons={"1": ["image"]})))
    _ask_rounds(reader, merged, None)
    assert sent == [[[1, 2]]]


def _review_notes(size=2):
    from backend.domains.llm_wiki.semantic_review import review_material
    engine, _, targets, _, layout = sample((1,) * size)
    reader = engine.reader
    reader.language, reader.models = "en", []
    reader.dependencies.reviewer = SimpleNamespace(identity="r", input_budget=100000)
    plans = {}
    for i, t in enumerate(targets):
        source = t[3]
        source["text"] = f"The author calls for precise references to edition {i}."
        note = {"source_segment_id": str(i), "title": f"How to cite edition {i} accurately",
                "body_md": f"References to edition {i} should identify the exact work.",
                "citations": [{"segment_id": str(i), "quote": source["text"]}], "dimensions": {}}
        plans[str(i)] = {"notes": [note]}
    _, entries, targets = review_material(reader, plans)
    for entry in entries:
        entry["prior_observations"] = ["Verify the original edition."] * 15
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, layout
    plan(case)
    merged = batch(case)
    assert merged.parts == (1,) * size
    engine.state["step"] = 0
    reader.phase = lambda *args: None
    reader.job_id, reader.resume_job_id = "current", "old"
    reader.pdf_body_slices, reader.warnings = {}, []
    return case, merged


@pytest.mark.parametrize("finding", ["note_2: Check attribution", "Check attribution in both claims"])
def test_joint_evidence_round_never_self_certifies_a_disputed_singleton(monkeypatch, finding):
    from backend.domains.llm_wiki.semantic_review_execution import _ask_rounds
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
    case, merged = _review_notes()
    reader = case[0].reader
    monkeypatch.setattr(visual, "attach_review_panels", lambda runtime, reader, primaries, payload, widths: (runtime, payload))
    sent = []
    def ask(key, phase, payload, check, schema, **kw):
        sent.append(phase)
        clean = dict(assessment="Checked", warnings=[], changes=[], unresolved_issues=[])
        if len(sent) == 1:
            answer = dict(clean, unresolved_issues=[finding], evidence_requests=[
                dict(note=2, document="Book", query="edition", pages=[1], reason="Check attribution.", others_final=False)])
        elif phase == "verify":
            assert key.startswith("joint-proposal-") and payload["disputed_claims"]
            with pytest.raises(PassageReviewIssue):
                check(clean)
            changed = []
            for n in ([2] if "note_2" in finding else [1, 2]):
                original = payload["notes"][n - 1]
                replacement = dict(original["note"], body_md=original["primary"]["text"])
                changed.append(dict(note=n, replacement=replacement))
            answer = dict(clean, changes=changed)
        else:
            assert phase == "source-assessment" and payload["findings"] == [finding]
            assert payload["original_note_positions"] == ([2] if "note_2" in finding else [1, 2])
            decisions = [dict(note=i, citation=1, findings=[1], status="addressed", reading_excerpt=note["body"],
                              reason="The original specifies the author and edition.")
                         for i, note in enumerate(payload["proposed_notes"], 1)]
            with pytest.raises(PassageReviewIssue):
                check({"unresolved_issues": [], "decisions": decisions[:-1]})
            answer = {"unresolved_issues": [], "decisions": decisions}
        check(answer)
        return answer
    reader.ask = ask
    answer, _, _ = _ask_rounds(reader, merged, None)
    assert sent == ["verify", "verify", "source-assessment"]
    assert answer["resolution_proofs"]["assessment"].startswith("joint-assessment-")


def test_replay_precedes_new_quote_selection_and_never_resends_paid_work(monkeypatch):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    case, merged = _review_notes()
    engine, entries, targets, _, layout = case
    clean = dict(assessment="OK", changes=[], warnings=[], unresolved_issues=[])
    execution.store_result(engine, merged, (clean, [], merged.retrieved))
    engine.state = json.loads(json.dumps(engine.state))
    engine.deps.pdf_quote_excerpts = lambda *a: pytest.fail("Do not replan a saved group")
    monkeypatch.setattr(execution, "ask_batch", lambda *a: pytest.fail("Do not bill twice"))
    for replay_only in (True, False):
        (restored, notes), = execution.review_batches(
            engine, entries, targets, "Overview", "Notes", set(), layout_pages=layout, checkpoints_only=replay_only)
        assert restored.key == merged.key and len(notes) == 2 and engine.state["reviewed_ranges"] == {"0": 2}


def test_stale_review_replans_from_sources_before_dispatch(monkeypatch):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    case, merged = _review_notes()
    engine, entries, targets, _, layout = case
    clean = dict(assessment="OK", changes=[], warnings=[], unresolved_issues=[])
    execution.store_result(engine, merged, (clean, [], merged.retrieved))
    engine.deps.reviewer.identity = "changed"
    sent = []
    def ask(reader, b, report):
        sent.append(b)
        return clean, [], b.retrieved
    monkeypatch.setattr(execution, "ask_batch", ask)
    list(execution.review_batches(engine, entries, targets, "Overview", "Notes", set(), layout_pages=layout))
    assert sent == [merged] and engine.state["pdf_review_revisions"] == {merged.key: "changed"}


@pytest.mark.parametrize("finding,affected,partial", [
    ("note_2: Check attribution", [1], False),
    ("note_1: Check attribution, also for note_2", [0, 1], False),
    ("Compare nota 2 with the source", [1], False),
    ("note_2: Check attribution, also for note_3", [1, 2], True),
    ("note_1: Check attribution, also for note_3", [0, 2], True),
    ("note_2: Check attribution in note_2", [1], True),
])
def test_split_objections_get_separate_assessment_on_each_affected_child(monkeypatch, finding, affected, partial):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    from backend.domains.llm_wiki.semantic_review_findings import PartialJointReview, defer_review, include_prior_findings
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
    case, merged = _review_notes(3 if partial else 2)
    engine = case[0]
    reader = engine.reader
    monkeypatch.setattr(visual, "attach_review_panels", lambda runtime, reader, primaries, payload, widths: (runtime, payload))
    sent = []
    clean = dict(assessment="Checked", warnings=[], changes=[], unresolved_issues=[])
    def ask(key, phase, payload, check, schema, **kw):
        sent.append(phase)
        if len(sent) == 1 and partial:
            answer = dict(clean, unresolved_issues=[finding])
        elif len(sent) == 1:
            answer = dict(clean, unresolved_issues=[finding], evidence_requests=[
                dict(note=2, document="Book", query="edition", pages=[1], reason="Check attribution.", others_final=False)])
        elif len(sent) == 2 and not partial:
            raise ReadingInputTooLarge("panel")
        elif phase == "verify":
            assert payload["disputed_claims"]
            original, = payload["notes"]
            replacement = dict(original["note"], body_md=original["primary"]["text"])
            answer = dict(clean, changes=[dict(note=1, replacement=replacement)])
        else:
            assert phase == "source-assessment"
            note, = payload["proposed_notes"]
            decision = dict(note=1, citation=1, findings=[1], status="addressed", reading_excerpt=note["body"],
                            reason="The original specifies the author and edition.")
            with pytest.raises(PassageReviewIssue):
                check({"unresolved_issues": [], "decisions": [dict(decision, note=2)]})
            answer = {"unresolved_issues": [], "decisions": [decision]}
        check(answer)
        return answer
    reader.ask = ask
    if partial:
        with pytest.raises(PartialJointReview) as partial_error:
            execution._ask_rounds(reader, merged, None)
        defer_review(engine, merged, partial_error.value, set(), case[3])
        assert len(engine.state["reviewed_groups"]) == 3 - len(affected)
        field = "pending_review_groups"
    else:
        with pytest.raises(ReadingInputTooLarge) as exc:
            execution._ask_rounds(reader, merged, lambda items: execution.stage_evidence_findings(engine, merged, items))
        assert not recover_wave(engine, [(merged, exc.value)], 0)
        field = "evidence_round_findings"
    engine.state = json.loads(json.dumps(engine.state))
    for offset in range(len(merged.targets)):
        child = include_prior_findings(batch(case, offset), engine.state[field])
        if offset in affected:
            answer, _, _ = execution._ask_rounds(reader, child, None)
            assert answer["resolution_proofs"]["assessment"].startswith("joint-assessment-")
        else:
            assert "prior_findings" not in child.payload
    assert sent == ["verify"] * (1 if partial else 2) + ["verify", "source-assessment"] * len(affected)


@pytest.mark.parametrize("width", [1, 3])
@pytest.mark.parametrize("error", [ReadingBudgetError("reading_budget_exhausted"), ReadingInputTooLarge("panel")])
def test_rejected_extra_margin_retries_original_request_without_splitting(monkeypatch, width, error):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    from backend.domains.llm_wiki.review_planning import funded_batches
    engine, entries, targets, _, layout = sample((1,) * width + (2,) * 3, length=3500 if width == 3 else 5100)
    if width == 1:
        entries[0]["note"]["body_md"] = "a" * 24000
    for target in targets[width:]:
        target[3]["locator"]["section_path"][-1]["key"] = "other"
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, layout
    plan(case)
    before, donor = batch(case), batch(case, width)
    _accept(case, donor)
    funded, = funded_batches(engine.state, [before])
    assert funded.payload["_review_output_tokens"] > (8192 if width == 1 else 4096)
    def deny(*args):
        raise error
    monkeypatch.setattr(execution, "ask_batch", deny)
    assert not execution.run_review_queue(engine, iter([funded]), set(), keys)
    engine.state = json.loads(json.dumps(engine.state))
    assert batch(case) == before and engine.state["reviewed_groups"].keys() == {donor.key}


@pytest.mark.parametrize("recipient_accepted", [False, True])
@pytest.mark.parametrize("revised", [False, True])
def test_resume_rechecks_savings_before_honouring_an_outstanding_margin(monkeypatch, recipient_accepted, revised):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    from backend.domains.llm_wiki.review_planning import funded_batches
    from backend.domains.llm_wiki.review_sizing import review_output_limit
    (engine, entries, targets, _, layout), _ = _review_notes(4)
    for field in ("review_pool", "review_baseline", "review_shortfalls"):
        engine.state.pop(field, None)
    entries[0]["prior_observations"] = ["Review the original."] * 80
    targets[0][3]["locator"]["section_path"][-1]["key"] = "other"
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets])
    case = engine, entries, targets, keys, layout
    plan(case)
    before, donor = batch(case), batch(case, 1)
    assert donor.parts == (1, 1, 1)
    clean = dict(assessment="OK", changes=[], warnings=[], unresolved_issues=[])
    execution.store_result(engine, donor, (clean, [], donor.retrieved))
    funded, = funded_batches(engine.state, [before])
    assert funded.has_margin
    if recipient_accepted:
        execution.store_result(engine, funded, (clean, [], funded.retrieved))
    engine.state = json.loads(json.dumps(engine.state))
    if revised:
        engine.deps.reviewer.identity = "new"
    sent = {}
    def ask(reader, b, report):
        if b.parts:
            raise ReadingInputTooLarge("panel")
        assert b.offset not in sent
        sent[b.offset] = b.payload.get("_review_output_tokens", review_output_limit(len(b.entries)))
        return clean, [], b.retrieved
    monkeypatch.setattr(execution, "ask_batch", ask)
    restored = list(execution.review_batches(engine, entries, targets, "Overview", "Notes", set(), layout_pages=layout))
    assert sum(len(notes) for _, notes in restored) == len(entries)
    if revised:
        assert sent == {i: 8192 for i in range(4)}
    elif recipient_accepted:
        assert not sent
    else:
        assert sent == {0: funded.payload["_review_output_tokens"]}
