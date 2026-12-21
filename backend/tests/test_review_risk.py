"""Risk escalations supplement structural audits and stay budgeted on restart."""
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.review_risk import high_risk, simple_scan
from backend.domains.llm_wiki.review_selection import selected_passages
from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch
from backend.services.reading_semantic_estimate import independent_work
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_semantic_reading import setup


@pytest.mark.parametrize("text", ["No hi ha cap prova.", "Segons la font", "Salvo una excepción.",
                                  "The text contradicts the claim.", "Il ne répond jamais.", "They didn't agree."])
def test_source_risk_even_if_the_draft_dropped_it(text):
    assert high_risk(text, {"body_md": "A simple observation.", "quotes": ["observation"]})


def test_one_control_defect_doubles_the_control_sample_once_and_resumes():
    from backend.tests.test_semantic_reading import response

    def clean(request):
        result = response(request)
        if request["phase"] == "interpret":
            result.update(questions=[], contradictions=[])
        return result

    reader, _, saved = setup(count=9, generate=clean)
    for i, chunk in enumerate(reader.chunks):
        chunk["segments"][0].update(locator={"section": "One"}, text=f"Observation {i} describes the surroundings.")
    legacy = selected_passages(reader.chunks, {}, "balanced")
    sample = selected_passages(reader.chunks, {"risk_sampling": 1}, "balanced")
    assert len(legacy) == 1 and legacy < sample and len(sample) == 2
    [control] = sample - legacy
    original = next(c["segments"][0]["text"] for c in reader.chunks if c["segments"][0]["id"] == control)
    audited = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-audit":
            quote = request["original"]["text"]
            audited.append(quote)
            changes = [{"position": 1, "reason": "Specify the subject.",
                        "replacement": {"title": "The surroundings", "body_md": quote, "properties": {}, "quotes": [quote]}}]
            answer = {"assessment": "Grounded.", "evidence_quote": quote,
                      "changes": changes if quote == original else [], "unresolved_issues": []}
        else:
            answer = {"summary": "Verified descriptions of the surroundings."}
        validate(answer)
        return json.dumps(answer), "reviewer"

    attach_reviewer(reader, review)
    reader.run()
    state = saved["new", "semantic-state"]
    assert state["risk_expanded"] and len(set(audited)) == len(audited) == 3
    assert len(selected_passages(reader.chunks, state, "balanced")) == 3
    assert independent_work(reader.chunks, state, state["independent_revision"], granularity="balanced") == (set(), set(), 0)
    state["independent_reviews"].pop(control)
    assert independent_work(reader.chunks, state, state["independent_revision"], granularity="balanced")[0] == {control}


@pytest.mark.parametrize("verified,issue,reader_route", [(True, False, True), (False, False, False), (True, True, False)])
def test_only_corroborated_simple_prose_can_leave_the_visual_reviewer(monkeypatch, verified, issue, reader_route):
    from backend.domains.llm_wiki.review_pool import review_payload
    reader = SimpleNamespace(dependencies=SimpleNamespace(reviewer=object()))
    entry = {"primary": {"text": "Simple text."}, "note": {"quotes": ["Simple text."]},
             "validation_issues": ["Check the citation."] if issue else []}
    assert not simple_scan({}, [entry], 0)
    eligible = simple_scan({"risk_sampling": 1}, [entry], 0)
    batch = ReviewBatch(0, [entry], [], [], {}, {}, "key", True, simple_scan_candidate=eligible)
    marker = "corroborated_scan" if verified else "visual_pages"
    monkeypatch.setattr("backend.services.reading_correction_facsimile.attach_review_panels",
                        lambda reviewer, *_: (reviewer, {marker: {"page": 1}}))
    runtime, payload = review_payload(reader, batch)
    assert (runtime is None) is reader_route
    assert marker in payload


def test_scan_receipt_tracks_actual_executor_on_resume(monkeypatch):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    worker = SimpleNamespace(dependencies=SimpleNamespace(reviewer=SimpleNamespace(identity="sol-v1")), models=["reader"])
    worker.ask = lambda *a, **kw: {"changes": [], "unresolved_issues": []}
    batch = ReviewBatch(0, [], [], [], {}, {}, "scan", True, simple_scan_candidate=True)
    state = {"identity_parts": {"execution": "reader-v1"}, "step": 0, "reviewed_groups": {}}
    engine = SimpleNamespace(reader=SimpleNamespace(models=[]), deps=worker.dependencies, state=state, save=lambda: None)
    monkeypatch.setattr("backend.services.reading_correction_facsimile.attach_review_panels",
                        lambda reviewer, *_: (reviewer, {"corroborated_scan": {"page": 1}}))
    monkeypatch.setattr(execution, "review_page_context", lambda *_: SimpleNamespace(pairs=[], additions=[]))
    execution.store_result(engine, batch, execution._ask_rounds(worker, batch, None))
    assert state["reviewed_groups"]["scan"] == {"changes": [], "unresolved_issues": []}
    assert not execution.stale_review(state, "scan", True, "sol-v2")
    state["identity_parts"]["execution"] = "reader-v2"
    assert execution.stale_review(state, "scan", True, "sol-v2")


def test_semantic_traps_require_specialist_even_if_ocr_is_exact():
    from backend.domains.llm_wiki.semantic_contracts import semantic_note
    from scripts.reading_fidelity import corpus, reference
    origin, cases = corpus()
    notes = reference()["notes"]
    chunks = [{"id": "c", "segments": origin["segments"]}]
    state = dict(risk_sampling=1, plans={"c": {"notes": notes}})
    for case, note in zip(cases, notes, strict=True):
        source = case["sources"][0]
        for error in case["errors"]:
            note.update(title="Finding", body_md=error)
            entry = {"primary": source, "note": semantic_note(note, [])}
            assert not simple_scan(state, [entry], 0), case["id"]
            assert source["id"] in selected_passages(chunks, state, "balanced")


def test_high_risk_omissions_are_audited_even_with_plausible_coverage():
    from scripts.reading_fidelity import corpus, reference
    origin, cases = corpus()
    records = origin["segments"]
    chunks = [{"id": "c", "segments": records}]
    omitted = {cases[i]["sources"][0]["id"] for i in (1, 2)}
    plan = {"notes": [n for n in reference()["notes"] if n["source_segment_id"] not in omitted],
            "coverage": [{"segment_id": s["id"], "reason": "Introductory background." if s["id"] in omitted
                          else "interpreted"} for s in records]}
    state = dict(risk_sampling=1, plans={"c": plan})
    assert omitted <= selected_passages(chunks, state, "balanced")
