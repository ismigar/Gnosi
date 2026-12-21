"""Reproduce the synthesis trust boundary using only synthetic reading receipts."""
import json

import pytest

from backend.domains.llm_wiki.synthesis_grounding import links, supported_saved
from backend.tests.test_resource_reading_improvements import _audit, attach_reviewer, setup

_FAITHFUL = "The author rejects the opponent's claim."
_INVERTED = "The author proves that innate knowledge is universal."
_INVENTED = "A survey measured 987654 participants."


@pytest.mark.parametrize("invented", [_INVENTED, _INVERTED,
                                      "The author endorses the opponent's claim of innate knowledge."])
def test_unresolved_synthesis_never_completes_but_retains_paid_passage_reviews(invented):
    reader, _, saved = setup(count=3)
    requests = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] != "source-synthesis":
            return _audit(prompt, validate, timeout)
        requests.append(request)
        answer = {"summary": invented}
        validate(answer)
        return json.dumps(answer), "mock"

    attach_reviewer(reader, review)
    with pytest.raises(ValueError, match="Unresolved synthesis claim"):
        reader.run()
    state = saved["new", "semantic-state"]
    assert state["independent_reviews"] and not state.get("completed")
    assert not state.get("independent_synthesis")
    assert requests[-1]["disputed_sentence"] == invented and "source_map" not in requests[-1]
    resumed, calls, _ = setup(count=3, checkpoints=saved, resume="new")
    resumed.job_id = "resumed"
    attach_reviewer(resumed, _audit)
    plan, _ = resumed.run()
    assert not calls and plan["reviewed"] and plan["summary"] == _FAITHFUL


def test_repair_only_the_bad_thesis_line_and_reuse_bound_result():
    reader, _, saved = setup(count=1)
    summary = f"{_FAITHFUL}\n<resource-thesis>\n{_INVERTED}\n</resource-thesis>"
    repairs = []

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        if "disputed_sentence" in request:
            repairs.append(request["disputed_sentence"])
        elif request["phase"] == "source-synthesis":
            schema = request["output_schema"]
            assert "support" in schema["required"] and set(schema["required"]) == set(schema["properties"])
            answer = {"summary": summary, "support": [{"sentence": 2, "finding": 1}]}
            validate(answer)
            return json.dumps(answer), "mock"
        return _audit(prompt, validate, timeout)

    attach_reviewer(reader, review)
    plan, _ = reader.run()
    assert repairs == [_INVERTED]
    assert plan["summary"] == summary.replace(_INVERTED, _FAITHFUL)
    resumed, calls, _ = setup(count=1, checkpoints=saved, resume="new")
    resumed.job_id = "resumed"
    attach_reviewer(resumed, review)
    again, _ = resumed.run()
    assert not calls and repairs == [_INVERTED] and again["summary"] == plan["summary"]


def test_offline_claims_must_preserve_units_polarity_and_bound_finding_references():
    note = {"citations": [{"quote": "La potència mesurada és de 5 mW."},
                          {"quote": "El cultiu no tolera temperatures altes."}]}
    assert supported_saved("La potència mesurada és de 5 mW.", [note])
    assert not supported_saved("La potència mesurada és de 5 MW.", [note])
    assert not supported_saved("El cultiu tolera temperatures altes.", [note])
    with pytest.raises(ValueError, match="finding numbers"):
        links({"summary": "A claim.", "support": [{"sentence": 1, "finding": 2}]}, 1)
