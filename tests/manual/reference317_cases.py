import pytest

from reference317 import amend, fingerprint


def test_correction_requires_exact_source_and_original():
    patch = dict(before=fingerprint("yes"), after="no", evidence=["not today"])
    assert amend("yes", patch, ["not today"]) == "no"
    for text, quotes in [("changed", ["not today"]), ("yes", ["today"]), ("yes", [])]:
        with pytest.raises(ValueError):
            amend(text, patch, quotes)
