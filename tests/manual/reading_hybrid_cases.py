from copy import deepcopy

import pytest

from reading_hybrid_gate import canonical_hash, score


def test_gate_rejects_any_wrong_or_unverified_answer():
    labels = ["supported", "contradicted", "insufficient", "supported"] * 6
    key = canonical_hash(["bound", labels])
    data = dict(input="bound", results=[dict(first=dict(relation=r), second=dict(relation=r),
                                            warning="", verdict=r) for r in labels])
    assert score(data, canonical_hash(data), labels, key)["passed"]
    for change in (dict(verdict="unresolved"), dict(second=None), dict(verdict="supported")):
        bad = deepcopy(data)
        bad["results"][1].update(change)
        assert not score(bad, canonical_hash(bad), labels, key)["passed"]
    with pytest.raises(ValueError):
        score(data, "changed", labels, key)
    with pytest.raises(ValueError):
        score(data, canonical_hash(data), labels[::-1], key)
