"""Structural controls for the diagnostic, independent of any workbook."""
import json

import pytest

from backend.services.reading_claim_evidence import assess_claim, witnesses
from backend.services.reading_claim_logic import challenge, counterexample, implication


def test_implication_direction_and_exception():
    a = implication("El pont tanca només si plou.")
    assert a == implication("Si el pont tanca, plou.")
    assert a == implication("El pont només tanca si plou.")
    assert counterexample(a, a) is None
    b = implication("El pont tanca si plou.")
    assert counterexample(a, b) == {"pont tanca": False, "plou": True}
    assert counterexample(b, a) == {"pont tanca": True, "plou": False}
    assert counterexample(b, implication("El pont tanca llevat que plou."))
    assert implication("If A then if B, C") is None


@pytest.mark.parametrize("source,claim,reason", [
    ("Heat accompanies light", "Heat causes light", "added_cause"),
    ("She left", "She wants shelter", "added_mental_state"),
    ("Jo says it is safe", "It is safe", "removed_attribution"),
    ("Jo says it is safe", "Al says it is safe", "unmatched_speaker"),
    ("It weighs 23 grams", "It weighs 32 grams", "unverified_quantity"),
    ("He may leave", "He must leave", "added_obligation"),
    ("The dog chased the cat", "The cat chased the dog", "role_reversal"),
    ("If P, Q", "If Q, P", "unproven_implication"),
])
def test_an_added_assertion_cannot_be_authorized_by_a_positive_vote(source, claim, reason):
    units = witnesses({"p": {"quote": source}})
    result = assess_claim("body.1", claim, units, lambda *_: json.dumps(dict(relation="supported", evidence=["E1"])))
    assert result["verdict"] == "insufficient" and result["veto"]
    assert result["objection"]["reason"] == reason


def test_polarity_and_abstention():
    assert challenge("La porta no obre", ["La porta obre"])["contradiction"]
    assert not challenge("La porta no obre", ["La porta no obre"])
    assert assess_claim("body.1", "A", {}, None)["verdict"] == "insufficient"
