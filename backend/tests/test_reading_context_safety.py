"""Regression cases for selective rechecks and extraction context safety."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.claim_memory import attach, offer
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.retrospective_checks import route
from backend.domains.llm_wiki.semantic_context import reading_context, relevant, retrieval_terms
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.tests.test_reading_claim_memory import _plan, _ramos, _source
from backend.tests.test_reading_pending_passages import setup


def _selection(n, field="questions", *, chapters=False):
    chunks = []
    for i in range(240):
        hit = (i % 5 == 0 and i // 5 < n) or (n == 49 and i == 239)
        text = "magnetisme" if hit else "general"
        if i == 85:
            text += " sense excepcions"
        locator = {"chapter": str(i // 60)} if chapters else {}
        chunks.append(dict(id=str(i), origin_id="book", segments=[dict(id=str(i), text=text, locator=locator)]))
    key = "semantic-extract-" + fingerprint(["123"])[:20]
    return set(route(chunks, dict(observations={key: {field: ["Què significa magnetisme?"],
                                                      "review_passages": ["218"]}}))[1])


def test_frequent_topic_keeps_remote_risk_local_anchors_and_chapter_diversity():
    sizes = []
    for n in (47, 48, 49):
        selected = _selection(n)
        assert {"85", "122", "123", "124", "218"} <= selected
        sizes.append(len(selected))
        chapters = _selection(n, chapters=True)
        assert {int(k) // 60 for k in chapters if int(k) % 5 == 0} == set(range(4))
    assert 10 < min(sizes) and max(sizes) < 60 and max(sizes) - min(sizes) < 8
    for field in ("warnings", "contradictions"):
        assert {str(i) for i in range(0, 240, 5)} <= _selection(49, field)


def _prepared(**markers):
    reader, _, _ = setup(count=2)
    reader.language = "es"
    reader.dependencies.reviewer = SimpleNamespace(identity="test")
    (first, original), (second, supporting) = _ramos()
    reader.chunks = [first, second]
    engine = SemanticReader(reader)
    earlier = _plan(original, "El índice facilita la navegación de las fichas",
                    "El índice expone la estructura conceptual del sistema y sirve para localizar fichas.")
    if markers.pop("flagged", False):
        engine.state["observations"]["early"] = {"review_passages": [original["id"]]}
    if markers.pop("partial", False):
        engine.state.setdefault("review_drafts", {})["early"] = {"review_passages": [original["id"]], "issues": {"other": "defect"}}
    earlier["notes"][0].update(markers)
    engine.state["plans"][first["id"]] = earlier
    saved = deepcopy(earlier)
    _, prepared = engine.prepare_interpretation([second], "Contexto")
    assert earlier == saved
    assert any(s["id"] == supporting["id"] for s in prepared["evidence"])
    return prepared


def test_reused_draft_once_with_evidence_and_handle():
    prepared = _prepared()
    payload = prepared["payload"]
    idea, = payload["known_ideas"]
    assert idea["id"].startswith("idea_") and not payload["related_notes"]
    assert any(s["id"] == "one:13" for s in prepared["evidence"])


@pytest.mark.parametrize("markers", [dict(review_status="pending"), dict(source_limitations=["OCR"]),
                                     dict(_review_omission="Removed"), dict(flagged=True), dict(partial=True), dict(needs_specialist=True)])
def test_uncertain_drafts_do_not_influence_either_channel(markers):
    payload = _prepared(**markers)["payload"]
    assert not payload.get("known_ideas") and not payload["related_notes"]


def test_preview_prefers_the_specific_result_and_keeps_adjacent_exceptions():
    chunk = dict(id="1", segments=[dict(id="s", text="Aquest estudi analitza el magnetisme terrestre polar.")])
    body = ("Aquest estudi analitza el context. " * 18 + "El magnetisme terrestre polar es debilita. "
            "Però això no passa a totes les latituds. Només si es compleix la condició.")
    def related(text):
        return reading_context([chunk], [chunk], {"a": dict(notes=[dict(title="Assaig", body_md=text)])},
                               len, 48000)["related_notes"]
    note, = related(body)
    assert "magnetisme terrestre polar" in note["body_md"] and "no passa" in note["body_md"]
    assert "Només si" in note["body_md"]
    qualified = "Només a l’hivern. Només per sobre dels 1000 metres. El magnetisme augmenta."
    assert qualified in related("Context. " * 50 + qualified)[0]["body_md"]
    assert not related(body + " Excepte quan " + "x" * 400 + ".")


@pytest.mark.parametrize("left,right", [("Co", "CO"), ("mW", "MW"), ("NaCl", "NACL"), ("mg", "Mg"),
                                         ("10mW", "10MW"), ("10MW", "10mW")])
def test_units_and_formulas_disambiguate_retrieval_and_reuse(left, right):
    assert retrieval_terms(left) and retrieval_terms(right)
    assert not retrieval_terms(left) & retrieval_terms(right)
    assert retrieval_terms("CO₂") == retrieval_terms("CO2")
    body = "La repetición de la observación contrasta su fiabilidad."
    first, a = _source(1, body + " " + left)
    second, b = _source(2, body + " " + right)
    older = _plan(a, body, body)
    ideas, _ = offer([first, second], [second], {first["id"]: older}, len, 7000, [])
    key = ideas[0]["id"]
    current = _plan(b, body, body, "Covered by " + key)
    plans = {first["id"]: older, second["id"]: current}
    before = deepcopy(plans)
    attach(plans, {second["id"]: current}, [first, second], [key], set())
    assert plans == before

@pytest.mark.parametrize("value", ["2e3", "1.25E-3", "2,7e+3", "2e−3", "-0.03"])
def test_scientific_notation_keeps_scale_in_retrieval(value):
    rows = [{"text": value + "MW"}, {"text": value + "mW"}]
    for row in rows:
        assert relevant(rows, row["text"], len, 1000) == [row]
        assert retrieval_terms(row["text"]) == retrieval_terms(value + " " + row["text"][-2:])
