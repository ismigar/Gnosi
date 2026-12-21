"""Synthetic source-marker regressions. Run with pytest from the checkout."""
from copy import deepcopy

import pytest

from replay_unseen_reading import clean_markers, normalize


@pytest.mark.parametrize(("text", "ids", "expected"), [
    ("One. [1, 2] Two. [3]", [1, 2, 3], "One. Two."),
    ("One (1-2). Two (3).", [1, 2, 3], "One. Two."),
    ("One (1–3).", [1, 2, 3], "One."),
    ("One (3-1).", [1, 2, 3], "One (3-1)."),
    ("One (2).", [2], "One (2)."),
    ("One (1, 2).", [1, 2, 3], "One (1, 2)."),
    ("One (1994).", [1, 2], "One (1994)."),
    ("One. [3, 5]", [1, 3], "One. [3, 5]"),
])
def test_markers(text, ids, expected):
    assert clean_markers(text, ids, [{}, {}, {}]) == expected


def test_split_keeps_receipt_and_source_ids():
    source = dict(notes=[], summary=[], thesis=[dict(text="First sentence. Second sentence.", ids=[1, 2])])
    before = deepcopy(source)
    result = normalize(source, [{}, {}])
    assert source == before
    assert result["thesis"] == [dict(text=t, ids=[1, 2]) for t in ("First sentence.", "Second sentence.")]


def test_invalid_references_fail_closed():
    with pytest.raises(ValueError):
        clean_markers("Text. [1, 3]", [1, 3], [{}, {}])
