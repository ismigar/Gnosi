import pytest

from reading_source_regression import canonical_hash, regression


def test_abstention_is_not_model_success_or_a_missing_row():
    probe = dict(status="abstained", automatic_approval=False, repairs=0, trace=[], issue="Missing text layer")
    row = dict(assisted="match", notes=2, source_probe=dict(probe, seal=canonical_hash(probe)))
    expected = {"a": "match"}
    assert regression(expected, {"a": row})["autonomous_verified"] == 0
    with pytest.raises(ValueError):
        regression(expected, {})
    with pytest.raises(ValueError):
        regression({"a": "different"}, {"a": row})
    probe.update(edition={})
    row.update(source_probe=dict(probe, seal=canonical_hash(probe)))
    with pytest.raises(ValueError):
        regression(expected, {"a": row})
