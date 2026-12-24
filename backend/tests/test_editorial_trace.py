from copy import deepcopy

import pytest

from backend.domains.llm_wiki.editorial_agent import review
from backend.domains.llm_wiki.editorial_trace import signals
from backend.tests.test_editorial_agent import sample


@pytest.mark.parametrize(("draft", "changed", "signal"), [
    ("La planta no creix.", "La planta creix.", "polarity"),
    ("Marta helped Joan.", "Joan helped Marta.", "roles_or_scope"),
    ("El nombre és 12.", "El nombre és 21.", "quantity"),
    ("La font obre només al maig.", "La font obre tot l’any.", "condition"),
    ("El consum podria augmentar.", "El consum augmenta.", "certainty"),
    ("El consum està associat al risc.", "El consum causa el risc.", "causation"),
])
def test_changed_meaning(draft, changed, signal):
    assert signal in signals(draft, changed)
    assert not signals(draft, draft)


@pytest.mark.parametrize("removed", ["The lake is deep.", "For example, the Nile flows north."])
def test_removed_idea_or_example(removed):
    origins, drafts, notes = sample()
    drafts[0]["body_md"] = "The river flows south. " + removed
    origins[0]["segments"][0]["text"] += " " + removed
    drafts[0]["citations"] = [dict(segment_id="a", quote=drafts[0]["body_md"])]
    result = review(origins, drafts, notes, "en")
    assert result["inventory"][1]["id"] in result["cases"][0]["ideas"]
    assert not result["automatic_approval"]


def test_relocated_sentence_is_a_lead_not_a_new_citation():
    origins, drafts, notes = sample()
    origins[0]["segments"][1]["text"] = "The lake is deep."
    moved = dict(title="Lake", body_md="The lake is deep.", citations=[dict(segment_id="b", quote="The lake is deep.")])
    result = review(origins, drafts, notes + [moved], "en")
    idea = result["inventory"][1]
    assert idea["trace"]["note"] == 1 and idea["trace"]["reasons"] == ["other_passage"]
    assert not idea["retained"]
    separate = deepcopy(origins)
    separate.append(dict(segments=[separate[0]["segments"].pop()]))
    isolated = review(separate, drafts, notes + [moved], "en")
    assert isolated["inventory"][1]["trace"].get("note") != 1
