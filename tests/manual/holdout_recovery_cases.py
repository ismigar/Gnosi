"""Run with pytest from the offline replay environment alongside replay_unseen_reading."""
from copy import deepcopy

import pytest

from recover_holdout import unpack


def draft(page=3, ids=None):
    return dict(page=page, title="Example", body="A supported example [1, 2].", ids=[1, 2] if ids is None else ids)


def split(*notes):
    return unpack(dict(notes=list(notes), summary=[], thesis=[]), [{}, {}], [3, 4])


def test_alternate_keeps_its_own_sources_and_original_is_immutable():
    original = draft()
    other = dict(draft(ids=[2]), body="Another version.")
    saved = deepcopy(original)
    first, alternative = split(original, draft(4), other, dict(page=0, title="", body="", ids=[]))
    assert first["notes"][0]["body"] == "A supported example."
    assert first["notes"][0]["ids"] == [1, 2]
    assert original == saved
    assert alternative["notes"] == [other]


def test_unconfirmed_marker_is_not_stripped():
    assert split(draft(ids=[1]), draft(4))[0]["notes"][0]["body"].endswith("[1, 2].")


@pytest.mark.parametrize("extra", [draft(0), draft(5), draft(ids=[3]), draft(ids=[True])])
def test_bad_alternatives_cannot_disappear(extra):
    with pytest.raises(ValueError):
        split(draft(), draft(4), extra)


def test_duplicate_never_fills_an_absent_page():
    with pytest.raises(ValueError):
        split(draft(), draft())
