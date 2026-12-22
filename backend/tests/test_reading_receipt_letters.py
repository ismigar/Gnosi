"""Private trial regression using a synthetic correspondence."""
from copy import deepcopy

import pytest

from backend.services.reading_receipt_letters import restore_letter


def example():
    source = dict(page=3, quote='Refiriéndose a una carta de Ada Soler, quien escribió que la música '
                  'es una forma de libertad, Martí rechaza esta interpretación como una “ilusión”.')
    old = dict(text="Martí rebutja aquesta interpretació de la música.", citations=[source])
    edit = dict(body_md=old["text"], selected=[old], citations=[source], attributions=[source])
    answers = [dict(notes=[dict(page=3, ids=[1], body=body)]) for body in
               ("Ada Soler presenta la música com una forma de llibertat.",
                "Martí rebutja aquesta interpretació musical com una il·lusió.")]
    return edit, answers, [source]


def test_letter_round_trip():
    edit, answers, evidence = example()
    before = deepcopy(edit)
    result = restore_letter(edit, answers, evidence)
    assert edit == before
    assert result["body_md"] == "En una carta, " + " ".join(a["notes"][0]["body"] for a in answers)
    assert " ".join(c["quote"] for c in result["citations"][-3:]) == evidence[0]["quote"]
    assert result["letter_replaces"] == edit["selected"]


@pytest.mark.parametrize(("which", "old", "new"), [
    (0, "Ada Soler", "Anna Soler"),
    (0, "presenta", "no presenta"),
    (1, "Martí", "Soler"),
    (1, "rebutja", "accepta"),
    (1, "rebutja", "no rebutja"),
])
def test_unconfirmed_roles_and_polarity(which, old, new):
    edit, answers, evidence = example()
    note = answers[which]["notes"][0]
    note["body"] = note["body"].replace(old, new)
    assert restore_letter(edit, answers, evidence) == edit


def test_reject_ambiguous_alternatives_and_wrong_evidence():
    edit, answers, evidence = example()
    different = deepcopy(answers[0])
    different["notes"][0]["body"] = different["notes"][0]["body"].replace("una forma", "un exemple")
    assert restore_letter(edit, answers + [different], evidence) == edit
    assert restore_letter(edit, answers, [dict(evidence[0], page=4)]) == edit
