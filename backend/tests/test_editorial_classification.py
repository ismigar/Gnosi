"""One independent synthesis, with grounded abstention and actual dimension reduction."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.cross_fragment_units import _candidates, consolidate, review_decisions
from backend.domains.llm_wiki.editorial_classification import nominate
from backend.domains.llm_wiki.planning import validate_ai_dimensions
from backend.domains.llm_wiki.review_synthesis import synthesize
from backend.tests.test_editorial_rewrites import note


def drafts():
    first = note(1, "La sangría permite identificar la jerarquía del índice",
                 "La sangría del índice muestra qué apartados dependen de otros.")
    second = note(2, "La jerarquía del índice se reconoce por la sangría",
                  "La sangría también permite reconocer los apartados del mismo nivel.")
    shared = [*first["citations"], *second["citations"], {"segment_id": "3", "quote": "El índice muestra los niveles."}]
    first["citations"] = [*deepcopy(shared), {"segment_id": "4", "quote": "La relación es visible."}]
    second["citations"] = deepcopy(shared)
    first["dimensions"] = {"kind": ["Síntesi"], "topics": ["índice"]}
    second["dimensions"] = {"kind": ["Concepte"], "topics": ["sangría"]}
    labels = ["Concepte", "Síntesi"]
    specs = [dict(field_id="kind", role="idea_type", type="select", multiple=False, allowed_labels=labels,
                  by_label={value.casefold(): value for value in labels}),
             dict(field_id="topics", multiple=True, by_label={"índice": "índice", "sangría": "sangría"})]
    segments = [{"id": str(i), "locator": {"section_path": [{"key": "4.1", "title": "El índice"}]}} for i in (1, 2)]
    return [({"origin_id": "book", "segments": segments}, {"notes": [first, second]})], specs


def decision():
    return dict(pair=1, action="same_claim", questions=["¿Cómo muestra el índice la jerarquía?"],
                reason=dict(idea_type="Concepte", shared_citation=6,
                            why="La sangría del índice expresa un solo criterio de jerarquía en ambos casos."),
                outputs=[dict(title="La sangría del índice permite reconocer la jerarquía de los apartados",
                              body_md="La sangría del índice muestra qué apartados dependen de otros. "
                                      "También permite reconocer los apartados del mismo nivel.",
                              sentences=[1, 2], citations=list(range(1, 8)))])


def reduced(material, specs):
    fields = {d["field_id"]: d for d in specs}
    return [{**n, "dimensions": validate_ai_dimensions(n["dimensions"], fields)} for n in material[0][1]["notes"]]


def test_type_proof_replays_once_and_only_applies_to_the_original_classifications():
    material, specs = drafts()
    calls = []
    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(phase)
        pair, = payload["possible_equivalents"]
        assert [row["idea_type"] for row in pair] == ["Síntesi", "Concepte"]
        answer = {"summary": "Resumen.", "edits": [decision()]}
        validate(answer)
        return answer
    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=specs, models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=50000, count_tokens=len)
    engine = SimpleNamespace(state={"units_prepared": 1, "hierarchical_reading": 1, "review_planning": 1},
                             reader=worker, review_claims=[], save=lambda: None)
    for _ in range(2):
        synthesize(engine, worker, reviewer, "M", "N", [], reviewed=material)
        notes = reduced(material, specs)
        original = deepcopy(notes)
        merged, = consolidate(notes, engine.state["unit_joins"], specs)
        assert merged["dimensions"] == {"kind": "Concepte", "topics": ["índice", "sangría"]}
        assert merged["classification_reason"] == decision()["reason"]["why"]
        assert merged["citations"] == notes[0]["citations"]
        assert notes == original
        notes[0]["dimensions"]["kind"] = "Concepte"
        assert len(consolidate(notes, engine.state["unit_joins"], specs)) == 2
        assert len(consolidate(original, engine.state["unit_joins"], [dict(specs[0], mode="fixed")])) == 2
    assert calls == ["source-synthesis"]


@pytest.mark.parametrize("reason", [
    "Same concept", dict(idea_type="Concepte", shared_citation=4, why="La sangría del índice explica ambos ejemplos."),
    dict(idea_type="Síntesi", shared_citation=1, why="OK"),
    dict(idea_type="Other", shared_citation=1, why="La sangría del índice explica ambos ejemplos.")])
def test_a_mismatch_requires_a_grounded_choice(reason):
    material, specs = drafts()
    pair = nominate(_candidates(material), specs)
    assert pair
    assert not review_decisions([pair], {"edits": [dict(decision(), reason=reason)]}, "es")
    assert not review_decisions([pair], {"combine": [1]}, "es")
    assert not review_decisions([pair], {"edits": [dict(decision(), questions=["A", "B"])]}, "es")
    edit = decision()
    edit["outputs"][0]["citations"].remove(4)
    assert not review_decisions([pair], {"edits": [edit]}, "es")


@pytest.mark.parametrize("change", ["locked", "fixed", "unknown", "section", "offset", "other", "pending", "unsupported"])
def test_a_shared_topic_does_not_override_independence_or_user_metadata(change):
    material, specs = drafts()
    chunk, plan = material[0]
    other = plan["notes"][1]
    if change == "locked":
        specs[0]["locked"] = True
    if change == "fixed":
        specs[0]["mode"] = "fixed"
    if change == "unknown":
        specs[0].pop("role")
    if change == "section":
        chunk["segments"][1]["locator"]["section_path"][0]["key"] = "4.2"
    if change == "offset":
        other["citations"][0]["locator"].update(char_start=1, char_end=2)
    if change == "other":
        other["dimensions"]["status"] = ["Reviewed"]
    if change == "pending":
        other["review_status"] = "pending"
    if change == "unsupported":
        other.update(title="Los títulos deben coincidir con el texto", body_md="Cada página citada corresponde al texto.")
    assert not nominate(_candidates(material), specs)
