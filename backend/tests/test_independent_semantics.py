from copy import deepcopy
import math

import pytest

from backend.domains.llm_wiki.independent_semantics import _verified, audit_edition, check, verify


class Local:
    def __init__(self, value=(.98, .01, .01)):
        self.value = value
        self.pairs = []

    def score(self, evidence, claim):
        self.pairs.append((evidence, claim))
        return self.value


def case():
    text = "La ciutat creix."
    loc = dict(page=8)
    origin = dict(segments=[dict(id="s", locator=loc, text=text)])
    note = dict(body_md=text, citations=[dict(segment_id="s", quote=text, locator=loc)])
    summary = dict(summary=text, support=[dict(sentence=1, finding=1)])
    return origin, [note], [deepcopy(note)], summary, [dict(page=8, quote=text)]


def test_separate_evidence_and_no_decisions_in_model():
    origin, drafts, notes, answer, findings = case()
    notes[0].update(body_md="La ciutat augmenta.", reason="SECRET", verdict="SECRET")
    model = Local()
    result = audit_edition(model, origin, drafts, notes, answer, findings)
    assert model.pairs == [("La ciutat creix.", "La ciutat creix."), ("La ciutat augmenta.", "La ciutat creix."),
                           ("La ciutat creix.", "La ciutat augmenta."), ("La ciutat creix.", "La ciutat creix.")]
    assert not result["automatic_approval"]
    assert result["forward"][0]["supported"]


def test_no_source_or_note_cannot_be_inferred_from_claim():
    model = Local()
    assert not verify(model, [], "Plou.", ["Plou."])["supported"]
    assert not verify(model, ["Plou."], "Plou.", [])["supported"]
    assert check(model, ["La ciutat creix."], "(2)")["status"] == "review"


@pytest.mark.parametrize("value", [(math.nan, .1, .9), (.1, .2, .4), (.3, .7)])
def test_invalid_scores_fail_closed(value):
    with pytest.raises(ValueError):
        check(Local(value), ["Plou."], "Plou.")


def test_model_cannot_overrule_quantity_or_silently_truncate():
    assert check(Local(), ["El total és 12."], "El total és 21.")["status"] == "review"
    assert check(Local(None), ["Plou."], "Plou.")["reason"] == "context_limit"


def test_conflicting_witness_vetoes_positive():
    class Conflict:
        def score(self, evidence, claim):
            return (.01, .01, .98) if "mai" in evidence else (.98, .01, .01)

    result = check(Conflict(), ["Plou.", "No plou mai."], "Plou.")
    assert result["status"] == "review" and result["reason"] == "possible_conflict"


def test_unbound_summary_and_mismatched_page():
    origin, drafts, notes, answer, findings = case()
    with pytest.raises(ValueError):
        audit_edition(Local(), origin, drafts, notes, answer, [dict(page=8, quote="Inventat.")])
    notes[0]["citations"][0]["locator"]["page"] = 9
    with pytest.raises(ValueError):
        audit_edition(Local(), origin, drafts, notes, answer, findings)


def test_changed_artifact_rejected(tmp_path):
    p = tmp_path / "model"
    p.write_bytes(b"other")
    with pytest.raises(ValueError):
        _verified(p, "0"*64)


def test_unwarranted_certainty_in_either_direction():
    model = Local()
    assert check(model, ["Could help."], "Sempre ajuda.")["status"] == "review"
    assert check(model, ["Always helps."], "Podria ajudar.")["status"] == "review"
