"""Offline regression tests for book review quality and cost feedback."""
import json

import pytest

from backend.domains.llm_wiki.review_prefix import InterruptedReview
from backend.domains.llm_wiki.review_sizing import response_group_size
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.services.reading_cache_transport import format_after_prefix
from backend.services.reading_progress import baseline, coverage, forecast
from backend.tests.test_semantic_review_parallel import prepared
from backend.tests.test_semantic_reading import response


@pytest.mark.parametrize("defect", ["", "wrong_source", "warning", "omit", "null"])
@pytest.mark.parametrize("cut", ["value", "key", "boundary", "malformed", "nu", "nul", "stop", "repair", "unicode", "unicode-stop"])
def test_cut_review_retries_only_unverified_notes(defect, cut):
    seen = []

    def generate(request):
        if request["phase"] != "verify":
            return response(request)
        seen.append([entry["primary"]["text"] for entry in request["notes"]])
        if len(seen) > 1:
            return response(request)
        selection = quote_selection(request)
        assert selection
        note = {"title": seen[0][0], "body_md": seen[0][0], "properties": {},
                "primary_quote_ids": selection.primary_ids[int(defect == "wrong_source")], "context_quote_ids": []}
        common = {"assessment": "Attribution checked against both passages.",
                  "warnings": ["Unclear attribution"] if defect == "warning" else [],
                  "unresolved_issues": [], "source_limitations": [], "evidence_requests": []}
        value = {"omit_reason": "Unclear"} if defect == "omit" else None if defect == "null" else note
        raw = json.dumps({**common, "changes": {"note_1": value, "note_2": {"title": "cut"}}})
        first = raw.split(', "note_2"')[0]
        escaped = first + ', "note_2": {"title": "L' + chr(92) + 'u2019'
        if cut in ("stop", "repair", "unicode-stop"):
            from types import SimpleNamespace
            from unittest.mock import patch
            from backend.services import reading_truncated_cache as transport
            from backend.services.llm_wiki_reading_runtime import ReadingRuntime, _structured_error
            partial = escaped if cut == "unicode-stop" else first + ', "note_2": nul'
            try:
                if cut in ("stop", "unicode-stop"):
                    operation = SimpleNamespace(input='{"phase":"verify"}', options={"reading_review_notes": 2})
                    with patch.object(transport, "_active"):
                        transport.check_completion(operation, partial, {"finish_reason": "stop"}, object(), "run")
                else:
                    with pytest.raises(json.JSONDecodeError) as caught:
                        json.loads(partial)
                    ReadingRuntime._repair_structured(None, "", request, selection, None, partial, caught.value)
            except InterruptedReview as failure:
                assert not failure.confirmed_limit
                _structured_error(failure, {}, True, selection)
            pytest.fail("A truncated review must be split")
        error = InterruptedReview({"unicode": escaped, "nu": first + ', "note_2": nu', "nul": first + ', "note_2": nul',
                                   "value": raw[:-4], "key": first + ', "not', "boundary": first,
                                   "malformed": first + ', "note_1":'}[cut])
        error.selection = selection
        raise error

    engine, gm, nm, _, _ = prepared(generate, count=2)
    engine.review(gm, nm)
    assert len(seen[0]) == 2
    assert sorted(x for group in seen[1:] for x in group) == sorted(seen[0][0 if defect or cut == "malformed" else 1:])
    assert coverage(engine.state) == {"review_total": 2, "review_done": 2}


def test_dynamic_grouping_preserves_complete_evidence():
    small = [{"note": {"body_md": "Text"}}] * 4
    long = [{"note": {"body_md": "Text" * 1700, "quotes": ["literal"] * 8}}] * 4
    assert response_group_size(small) == 4
    assert response_group_size(long) == 1
    assert long[-1]["note"]["body_md"] == "Text" * 1700


def test_native_prefix_keeps_strict_schema_images_and_all_source_fields():
    def wire(book, number):
        payload = {"notes": [number], "phase": "verify", "global_map": book, "all_notes_map": ["A", "B"]}
        schema = {"type": "object", "description": str(number)}
        output = {"type": "json_schema", "strict": True, "schema": schema}
        raw = json.dumps({"input": json.dumps(payload), "operation": "knowledge.process-source.phase",
                          "output_schema": schema})
        image = {"type": "input_image", "image_url": "page"}
        params = format_after_prefix({"model": "gpt-6.2-sol", "text": {"format": output},
            "input": [{"role": "system", "content": "Policy"},
                      {"role": "user", "content": [{"type": "input_text", "text": raw}, image]}]})
        assert params["input"][-1]["text"]["format"] == output
        block, original = params["input"][1]["content"]
        assert original == image
        assert json.loads(json.loads(block["text"])["input"]) == payload
        return params["prompt_cache_key"], block["text"].split("notes")[0]
    assert wire("Book", 1) == wire("Book", 2)
    assert wire("Book", 1) != wire("Other", 1)


def test_forecast_uses_only_new_work_and_preserves_held_costs():
    plan = baseline({"cost_usd": 2, "budget": {"spent_usd": 10}, "planned_calls": 5,
                     "phase_calls": {"review": 5}, "_reviewed": 90, "saved_chunks": 8})
    job = {"chunks_done": 8, "chunks_total": 8, "review_done": 95, "review_total": 100}
    budget = {"spent_usd": 12, "reserved_usd": 0.3, "remaining_usd": 0.5}
    result = forecast(job, budget, plan)
    assert result["forecast_total_usd"] == 14 and result["forecast_warning"]
    assert forecast({**job, "phase": "done"}, budget, plan)["forecast_remaining_usd"] == 0
    assert forecast(job, {**budget, "reserved_usd": 3}, plan)["forecast_remaining_usd"] == 3


def test_grouped_audits_use_passages_not_calls_after_resume():
    plan = baseline({"cost_usd": 20, "planned_calls": 17, "phase_calls": {"independent_review": 17},
                     "_audits": 12, "_audit_passages": 80, "_synthesis": 1, "_reviewed": 80})
    job = {"review_done": 80, "review_total": 80, "reading_audits": 28}
    result = forecast(job, {"spent_usd": 4, "remaining_usd": 10}, plan)
    assert 15 < result["forecast_remaining_usd"] < 18 and result["forecast_warning"]


@pytest.mark.parametrize("initial", [True, False])
def test_review_limit_keeps_stop_reason_without_accepting_repairs(monkeypatch, initial):
    from types import SimpleNamespace
    from backend.services import reading_truncated_cache as transport
    request = SimpleNamespace(input='{"phase":"verify"}', operation="knowledge.process-source.phase",
                              options={"reading_review_notes": 2}, tool_mode="none", max_model_calls=2)
    monkeypatch.setattr(transport, "_active", lambda *_: None)
    with pytest.raises(InterruptedReview) as info:
        transport.check_completion(request, "partial", {"finish_reason": "length"}, object(), "run", initial=initial)
    assert info.value.text == ("partial" if initial else "")
