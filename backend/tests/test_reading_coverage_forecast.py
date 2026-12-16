"""Audit savings must not turn a hypothesis or an estimate into a review."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_transport import compact_batch
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.reading_units import unit_audits
from backend.domains.llm_wiki.review_selection import selected_passages
from backend.domains.llm_wiki.semantic_review import review_material
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.services.reading_coverage_forecast import projected_state
from backend.services.reading_semantic_estimate import independent_estimate
from backend.tests.test_reading_units import RULE, CASE, TITLE, BODY
from backend.tests.test_semantic_reading import setup


def fixture():
    reader, _, _ = setup(count=2)
    a, b = reader.chunks
    first, second = a["segments"][0], b["segments"][0]
    first["text"], second["text"] = RULE, CASE
    draft = {"source_segment_id": first["id"], "body_md": RULE, "title": TITLE, "dimensions": {},
             "citations": [{"segment_id": first["id"], "quote": RULE}]}
    row = {"segment_id": second["id"], "reason": "Covered by passage_1",
           "unit_anchor": [a["id"], first["id"], first["locator"]]}
    plans = {a["id"]: {"notes": [draft], "coverage": [], "evidence_segments": [first, second]},
             b["id"]: {"notes": [], "coverage": [row]}}
    return reader, plans, draft, row, second


def test_rebind_only_the_current_review_without_mutating_the_checkpoint():
    reader, plans, _, _, second = fixture()
    _, entries, targets = review_material(reader, plans)
    key = ReviewCheckpointKeys(entries, [t[4] for t in targets]).key(0, 1)
    note = {"title": TITLE, "body_md": BODY, "quotes": [RULE, CASE], "properties": {}}
    answer = {"assessment": "OK", "unresolved_issues": [], "changes": [{"note": 1, "replacement": note}], "warnings": []}
    state = {"plans": plans, "units_prepared": True, "review_quality_version": REVIEW_QUALITY_VERSION,
             "reviewed_groups": {key: answer}, "pdf_review_revisions": {key: "v1"},
             "reviewed_ranges": {"0": 1}, "unit_audits": [second["id"]]}
    original = deepcopy(state)
    assert projected_state(reader, state, "v1")["unit_audits"] == []
    assert state == original
    assert projected_state(reader, state, "v2")["unit_audits"] == [second["id"]]
    del answer["unresolved_issues"]
    assert projected_state(reader, state, "v1")["unit_audits"] == [second["id"]]
    answer["unresolved_issues"] = []
    note["body_md"] = BODY + " [^missing]"
    assert projected_state(reader, state, "v1")["unit_audits"] == [second["id"]]
    note["body_md"] = BODY
    note["quotes"] = [RULE, "A quotation missing from the source"]
    assert projected_state(reader, state, "v1")["unit_audits"] == [second["id"]]


def test_only_a_complete_unique_reviewed_example_can_skip_duplicate_work():
    reader, plans, draft, row, second = fixture()
    row.pop("unit_anchor")
    row["reason"] = "Supporting example"
    draft.update(body_md=RULE + "\n" + CASE)
    draft["citations"].append({"segment_id": second["id"], "quote": CASE})
    key = second["id"]
    assert unit_audits(plans, reader.chunks) == [key]
    assert unit_audits(plans, reader.chunks, reviewed=True) == []
    assert key in selected_passages(reader.chunks, {"unit_audits": []})
    draft["review_status"] = "pending"
    assert unit_audits(plans, reader.chunks, reviewed=True) == [key]
    del draft["review_status"]
    draft["citations"][-1]["quote"] = CASE[:20]
    assert unit_audits(plans, reader.chunks, reviewed=True) == [key]
    draft["citations"][-1]["quote"] = CASE
    reader.chunks[1]["origin_id"] = "different"
    assert unit_audits(plans, reader.chunks, reviewed=True) == [key]


def test_transport_round_trip_keeps_every_source_and_its_positions():
    sources = [{"document": "Long source label.pdf", "location": {"page": i, "section": TITLE}, "text": CASE}
               for i in range(10)]
    request = dict(phase="source-audit-batch", source_binding="digest", originals=sources, instruction="Check.")
    wire = json.dumps(request, ensure_ascii=False, separators=(",", ":"))
    result = json.loads(compact_batch(wire, request))
    shared = result["shared_original_fields"]
    assert len(compact_batch(wire, request).encode()) < len(wire.encode())
    for original, compact in zip(sources, result["originals"], strict=True):
        assert original == {**compact, "document": shared["document"],
                            "location": {**shared["location"], **compact["location"]}}
    sources[0]["document"] = "Another edition"
    assert "document" not in json.loads(compact_batch(json.dumps(request), request))["shared_original_fields"]


@pytest.mark.parametrize("targeted", [0, 1, 16])
def test_known_corrections_never_count_as_contingencies(targeted):
    reviewer = SimpleNamespace(instructions="verify", input_budget=64000, audit_batch_size=8)
    audit = independent_estimate(reviewer, len, 16, targeted, 0, 1, 100)
    assert audit.correction_outputs - audit.contingency_outputs == targeted * 768
    assert (audit.contingency_inputs > 0) == (targeted < 16)


def test_changed_batch_recovers_paid_wire_before_dispatch(monkeypatch):
    from backend.services import agent_execution as execution
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime, compact_structured_input
    sources = [{"document": TITLE, "location": {"section": RULE, "page": i}, "text": CASE} for i in range(8)]
    prompt = json.dumps(dict(phase="source-audit-batch", source_binding="digest", originals=sources, instruction="Check.",
                             reading_engine="semantic", output_schema={"type": "object"}, passages={"one": {}}))
    runtime = ReadingRuntime("review", "openai", "review", "", 100000,
                             SimpleNamespace(behavior_resources=False, parent_run_id="paid"))
    seen = []

    def recover(operation, snapshot, provider, model, validate):
        seen.append(operation.input)
        if operation.input == compact_structured_input(prompt):
            return validate('{"saved":true}'), model

    monkeypatch.setattr(execution, "recover_reading_operation", recover)
    monkeypatch.setattr(execution, "_operation_context", lambda op, snapshot: (snapshot, {}, None))
    monkeypatch.setattr("backend.services.reading_result_cache.result_key", lambda *_: "")
    monkeypatch.setattr("backend.services.reading_truncated_cache.check_previous", lambda *_: None)
    monkeypatch.setattr(execution, "run_sync", lambda *a, **k: pytest.fail("Repeated a paid audit"))
    assert runtime.generate_structured(prompt, lambda _: None, 90) == ('{"saved":true}', "review")
    assert len(seen) == 2 and "shared_original_fields" in json.loads(seen[0])
