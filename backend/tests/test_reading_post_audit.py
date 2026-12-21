"""Reading cost and evidence regressions using in-memory jobs."""
import json

import pytest

from backend.tests.test_resource_reading_improvements import _audit, attach_reviewer
from backend.tests.test_semantic_reading import response, setup
from backend.tests.test_short_section_batches import _reader


def test_light_sections_fit_twelve_and_cover_all_sources(monkeypatch):
    monkeypatch.setenv("GNOSI_READING_PILOT_12", "1")
    reader, calls = _reader(48)
    reader.run()
    groups = [r["primary_passages"] for r in calls if r["phase"] == "interpret"]
    assert [len(g) for g in groups] == [12] * 4
    assert len({p["text"] for g in groups for p in g}) == 48


@pytest.mark.parametrize("reason", ["Already discussed earlier in the book.", "Non-substantive navigation omitted automatically."])
def test_unproven_omission_resumes_only_its_original(reason):
    def omit(request):
        result = response(request)
        for passage in result.get("passages", []):
            if passage["notes"][0]["title"].startswith("Argument 1:"):
                passage.update(notes=[], reason=reason)
        return result

    reader, _, checkpoints = setup(count=4, generate=omit)
    attach_reviewer(reader, _audit)
    reader.run()
    assert len(checkpoints["new", "semantic-state"]["pending_audits"]) == 1
    audited = []

    def restore(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] != "source-audit":
            return _audit(prompt, validate, timeout)
        original = request["original"]["text"]
        audited.append(original)
        answer = dict(assessment="Restored omitted claim.", evidence_quote=original, unresolved_issues=[],
                      changes=[dict(position=0, reason="Restore omitted content",
                                    replacement=dict(title=original, body_md=original, quotes=[original], properties={}))],
                      finding_resolutions={"issue_1": {"status": "addressed", "reason": "Restored with its bound quotation."}})
        validate(answer)
        return json.dumps(answer), "audit-model"

    resumed, calls, _ = setup(count=4, checkpoints=checkpoints, resume="new")
    attach_reviewer(resumed, restore)
    resumed.run()
    assert len(audited) == 1 and audited[0].startswith("Argument 1:")
    assert not any(r["phase"] == "interpret" for r in calls)
    assert not checkpoints["new", "semantic-state"].get("pending_audits")


def test_route_prices_include_reviews_even_when_fewer_calls_would_reuse_more():
    from backend.services.reading_estimate import _economical_route

    full = dict(planned_calls=16, priced=True, cost_usd=.54)
    shifted = dict(planned_calls=15, priced=True, cost_usd=.58)
    stable = dict(planned_calls=12, priced=True, cost_usd=.42)
    assert _economical_route([shifted, full]) is full
    assert _economical_route([shifted, full, stable]) is stable
    stable.update(priced=False, cost_usd=None)
    assert _economical_route([shifted, full, stable]) is full
