"""Run in the offline replay environment."""

import pytest
from grounded_revision import revise
from replay_editor36 import review_summary
from summary_review import summary_request


def edition():
    lines = ["The rate is 5%."] + ["The survey is complete."] * 7
    lines.insert(4, "<resource-thesis>")
    lines.append("</resource-thesis>")
    return dict(
        answer=dict(
            summary="\n".join(lines), support=[dict(sentence=i, finding=1) for i in range(1, 9)]
        ),
        findings=[
            dict(quote="The rate is 5%. The survey is complete."),
            dict(quote="The forecast is 25%."),
        ],
    )


def test_wrong_number_even_when_reviewer_agrees():
    value = edition()
    value["answer"]["summary"] = value["answer"]["summary"].replace("5%", "25%")
    with pytest.raises(ValueError, match="number"):
        review_summary(value, lambda _: "YES")


def test_unused_source_not_supplied():
    assert "forecast" not in summary_request(edition())[-1]["content"]


@pytest.mark.parametrize("reply", ["YES", "YES but", "NO", ""])
def test_summary_requires_explicit_support(reply):
    result = review_summary(edition(), lambda _: reply)
    assert result["pending"] == (reply != "YES")


@pytest.mark.parametrize("bad", [0, -1, True, 2])
def test_bad_finding_id(bad):
    value = edition()
    value["answer"]["support"][0]["finding"] = bad
    with pytest.raises(ValueError):
        review_summary(value, lambda _: "YES")


def test_unsupported_page():
    with pytest.raises(ValueError):
        revise(dict(pages=[4]), dict(page=3), [], [])
