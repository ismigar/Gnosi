from copy import deepcopy
import pytest
from backend.domains.llm_wiki.audit_quote_spans import restore_quotes
from backend.domains.llm_wiki.semantic_context import source_view

text = "a first phrase with a\nprinted break and the last phrase"
primary = {"id": "first", "text": "A different primary source."}
support = {"id": "second", "text": text}
selector = "@span(2) a first phrase || the last phrase"


def restore(quote, sources):
    raw = {"changes": [{"replacement": {"quotes": [quote]}}], "evidence_quote": "unchanged"}
    saved = deepcopy(raw)
    result = restore_quotes(raw, [source_view(primary), source_view(support)], sources)
    assert raw == saved and result["evidence_quote"] == "unchanged"
    return result["changes"][0]["replacement"]["quotes"][0]


def test_exact_newline_and_owned_support():
    assert restore(selector, [primary, support]) == text


@pytest.mark.parametrize(
    "bad",
    [
        "@span(1) a first phrase || the last phrase",
        "@span(2) the last phrase || a first phrase",
        "@span(2) first phrase || the last phrase",
        "@span(3) a first phrase || the last phrase",
        "@span(2) a first phrase || absent last phrase",
    ],
)
def test_invalid_boundaries(bad):
    with pytest.raises(ValueError):
        restore(bad, [primary, support])


def test_unlisted_evidence_with_same_literal_is_ambiguous():
    with pytest.raises(ValueError):
        restore(selector, [primary, support, {**support, "id": "third"}])


def test_literal_marker_in_book_is_kept():
    raw = {"changes": [{"replacement": {"quotes": [selector]}}]}
    source = {"text": selector}
    assert restore_quotes(raw, [source_view(source)], [source]) == raw


@pytest.mark.parametrize("legacy", [True, False])
def test_legacy_visual_checkpoint_precedes_fresh_span_request(legacy):
    from types import SimpleNamespace
    from backend.domains.llm_wiki.audit_corrections import _ask_correction
    from backend.domains.llm_wiki.audit_quote_spans import SpanReview
    from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable

    material = dict(
        source_binding="original-slot-key",
        passages={"passage_1": {}},
        instruction="read",
        output_schema={},
    )
    visual = {**material, "facsimile": {"png_sha256": "test"}}
    bound = SimpleNamespace(correction_crop=b"png", input_budget=8192, count_structured_tokens=len)
    runtime = SimpleNamespace(with_correction_facsimile=lambda *args: (bound, visual))
    calls = []
    answer = {"passage_1": {"changes": []}}

    def ask(key, phase, request, *args, checkpoint_only, **kwargs):
        calls.append((request, checkpoint_only))
        if checkpoint_only and (request is material or not legacy):
            raise ReadingCheckpointUnavailable(key)
        return answer

    worker = SimpleNamespace(
        title="title", language="es", origins=[{"_annotation_pdf_path": "book"}], ask=ask
    )
    result = _ask_correction(worker, runtime, [object()], material)
    assert calls[:2] == [(material, True), (visual, True)]
    assert result == answer
    if legacy:
        assert len(calls) == 2 and result is answer
    else:
        assert len(calls) == 3 and not calls[2][1]
        assert calls[2][0]["source_binding"] != material["source_binding"]
        assert isinstance(result, SpanReview)


@pytest.mark.parametrize("mode", ["fresh", "literal", "invalid", "truncated", "foreign"])
def test_saved_passage_reflects_the_actual_wire(monkeypatch, mode):
    import json
    from types import SimpleNamespace
    from backend.domains.llm_wiki import audit_corrections as corrections, independent_review
    from backend.domains.llm_wiki.audit_quote_spans import SpanReview, span_binding
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch

    case = SimpleNamespace(occurrence="pending", receipt="review", primary=primary)
    material = {"original": source_view(primary), "support": [source_view(support)]}
    entry = corrections.Correction(
        case, ["original issue"], "slot", material, {"type": "object"}, [primary, support]
    )
    state = {
        "pending_audits": {"pending": {"audit_findings": ["original issue"]}},
        "independent_reviews": {},
        "step": 0,
    }
    engine = SimpleNamespace(state=state, reader=SimpleNamespace(models=[]), save=lambda: None)
    worker = SimpleNamespace(title="test", language="en", models=[])
    raw = {
        "changes": [
            {"replacement": {"quotes": [selector if mode != "invalid" else "@span(99) invalid"]}}
        ]
    }
    output = {"passage_1": raw}

    def ask(worker, reviewer, entries, request):
        if mode in ("truncated", "foreign"):
            binding = (
                span_binding(request["source_binding"]) if mode == "truncated" else "wrong-book"
            )
            raise IncompleteReadingBatch(json.dumps(output)[:-15], binding)
        return output if mode == "literal" else SpanReview(output)

    monkeypatch.setattr(independent_review, "fits_review", lambda *a: True)
    monkeypatch.setattr(corrections, "_ask_correction", ask)
    checked = []

    def check(worker, entry, value):
        checked.append(value)
        return value

    monkeypatch.setattr(corrections, "checked_correction", check)
    corrections._correct(engine, worker, object(), [entry])
    if mode in ("fresh", "literal"):
        assert len(checked) == 1
        assert checked[0]["changes"][0]["replacement"]["quotes"] == [
            text if mode == "fresh" else selector
        ]
        assert "review" in state["independent_reviews"] and not state["pending_audits"]
    else:
        assert not checked and not state["independent_reviews"]
        assert state["pending_audits"]["pending"]["audit_findings"] == ["original issue"]
