from copy import deepcopy

import pytest

from reading_review_replay import reencode


def test_replay_preserves_findings_and_never_mutates_records():
    notes = [dict(body_md="Una condició."), dict(body_md="Un efecte.")]
    first = dict(sentence="Una condició.", source="S3", reason="Missing condition",
                 status="omission", from_note=1)
    second = dict(sentence="N2S1", source="S2", reason="Other note", status="elsewhere", from_note=1)
    raw = dict(checks=[first, dict(first, status="uncertain", from_note=0), second])
    saved = deepcopy(raw)
    result = reencode(raw, notes)
    assert raw == saved
    assert result["checks"] == [
        dict(sentence="N1S1", source="S3", status="omission", reason="Missing condition"),
        dict(sentence="N1S1", source="S3", status="uncertain", reason="Missing condition"),
        dict(sentence="N2S1", source="S2", status="elsewhere:N1", reason="Other note"),
    ]


@pytest.mark.parametrize("change", [
    dict(sentence="Repeated."), dict(sentence="Unique"), dict(sentence="N1S3"),
    dict(from_note=2), dict(from_note=True), dict(status="elsewhere", from_note=1),
    dict(status="elsewhere", from_note=3), dict(status="elsewhere:N2"),
])
def test_replay_never_guesses_or_discards_a_conflict(change):
    notes = [dict(body_md="Unique. Repeated."), dict(body_md="Repeated.")]
    check = dict(sentence="N1S1", source="S1", reason="Recorded", status="faithful", from_note=0)
    with pytest.raises(ValueError):
        reencode(dict(checks=[{**check, **change}]), notes)
