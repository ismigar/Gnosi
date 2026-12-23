"""No inference. Check compact transport against real PDF geometry and sealed traces."""
import json

import pytest

from backend.services.reading_source_trial import _EDIT, _READ, _run
from backend.services.reading_source_wire import compact, _split
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf, _TEST_QUOTE
from backend.tests.test_reading_source_trial import draft


def test_compact_trial_seals_expanded_citations(tmp_path):
    pdf = _demo_pdf(tmp_path, context_repetitions=0)
    roles = []

    def transport(prompt, schema, role):
        roles.append(role)
        data = json.loads(prompt)
        assert _TEST_QUOTE in data["source"][0]["spans"]["1"]
        assert str(pdf) not in prompt
        if role == "read":
            result = draft()
            result["notes"][0].pop("citations")
            result["notes"][0]["spans"] = [1]
            return json.dumps(result)
        assert data["notes"][0]["spans"] == [1] and "findings" not in data
        assert "citations" not in data["notes"][0]
        return json.dumps(dict(checks=[dict(span=1, note=1, evidence=_TEST_QUOTE, status="faithful",
                                            from_note=0, reason="Source supports this claim")]))

    ask = compact(transport)
    result = _run(pdf, 1, 1, "en", ask, ask)
    assert roles == ["read", "review", "verify"]
    assert result["status"] == "candidate", result.get("issue")
    assert result["edition"]["edits"][0]["citations"] == [dict(page=1, quote=_TEST_QUOTE)]


@pytest.mark.parametrize("spans", [[0], [-1], [True], [2], [1, 1], "1"])
def test_foreign_or_invalid_span_rejected(spans):
    note = dict(title="Topic", body_md="Claim", spans=spans, thesis=[])
    ask = compact(lambda *_: json.dumps(dict(notes=[note])))
    with pytest.raises(ValueError):
        ask(_READ, dict(source=[dict(page=5, text="Evidence")]))


def test_targeted_patch_never_rewrites_untouched_notes():
    text = "Primary evidence."
    before = dict(title="Title", body_md="Claim", citations=[dict(page=7, quote=text)], thesis=[])
    data = dict(source=[dict(page=7, text=text)], notes=[before, before],
                findings=[dict(note=2, reason="Missing", page=7, quote=text, status="omission")])
    after = dict(title="New title", body_md="Supported claim", spans=[1], thesis=[])
    ask = compact(lambda *_: json.dumps(dict(notes=[after])))
    result = json.loads(ask(_EDIT, data))
    assert result["notes"][0] == before and result["notes"][1]["title"] == "New title"
    with pytest.raises(ValueError):
        compact(lambda *_: json.dumps(dict(notes=[after, after])))(_EDIT, data)


def test_span_round_trip_keeps_punctuation_and_headings():
    text = "1. A title? A sentence with e.g. a name! Another example. Últim fragment."
    assert " ".join(_split(text)) == text
