"""Use the offline replay environment for these checks."""

import pytest
import replay_holdout37 as trial


def test_recovery_failure_retains_first_result(monkeypatch):
    def fail(*args):
        raise ValueError("unbound source")

    monkeypatch.setattr(trial, "consolidate", lambda *a, **kw: dict(issues=["missing thesis"]))
    monkeypatch.setattr(trial, "recover", fail)
    result = trial.trial("x", {}, {}, {}, None)
    assert result["initial"]["issues"] == ["missing thesis"]
    assert result["stage"] == "recovery" and not trial.eligible(result)


def test_open_cases_not_eligible(monkeypatch):
    def fail(*args):
        raise ValueError("invalid input")

    monkeypatch.setattr(trial, "consolidate", lambda *a, **kw: fail())
    monkeypatch.setattr(trial, "recover", lambda *args: dict(review_pages=[3]))
    monkeypatch.setattr(trial, "edit", fail)
    result = trial.trial("x", {}, {}, {}, None)
    assert result["recovery"]["review_pages"] == [3]
    assert result["stage"] == "editorial" and not trial.eligible(result)


@pytest.mark.parametrize(
    "field,value",
    [
        ("review_pages", [4]),
        ("summary_requires_review", True),
        ("checks", dict(issues=["unbound"])),
        ("edition", dict(edits=[])),
    ],
)
def test_final_requires_all_controls(field, value):
    final = dict(
        review_pages=[],
        summary_requires_review=False,
        checks=dict(issues=[]),
        edition=dict(edits=[{}] * 4),
        automatic_approval=False,
    )
    assert trial.eligible(dict(final=final))
    final[field] = value
    assert not trial.eligible(dict(final=final))
