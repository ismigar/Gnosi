from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_groups import passage_coverage
from backend.domains.llm_wiki.claim_memory import attach, offer
from backend.domains.llm_wiki.reading_granularity import granularity_instruction
from backend.domains.llm_wiki.reading_units import unit_audits
from backend.domains.llm_wiki.review_selection import passage_key
from backend.domains.llm_wiki.semantic_contracts import bind_interpretation
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.tests.test_reading_pending_passages import setup


def _source(page, text, origin="one"):
    original = {"id": f"{origin}:{page}", "locator": {"page": page, "paragraph": 1}, "text": text}
    chunk = {"id": f"chunk-{origin}-{page}", "origin_id": origin, "origin_label": origin,
             "kind": "pdf", "segments": [original], "context_segments": []}
    return chunk, original


def _plan(segment, title, body, reason="Interpretación", quote=None):
    key = segment["id"]
    return {
        "notes": [{"title": title, "body_md": body, "source_segment_id": key,
                   "dimensions": {}, "citations": [{"segment_id": key, "quote": quote or segment["text"]}]}],
        "coverage": [{"segment_id": key, "reason": reason}], "evidence_segments": [segment], "warnings": [],
    }


def _ramos():
    return (
        _source(13, "El índice permite localizar fichas relevantes y orienta la navegación conceptual."),
        _source(29, "Un índice presenta la estructura conceptual y facilita la navegación por las fichas."),
    )


def test_draft_entry_reuses_the_existing_idea_and_keeps_citations_from_both_pages():
    reader, _, _ = setup(count=2)
    reader.title = "Método de fichas"
    reader.language = "es"
    reader.dependencies.reviewer = SimpleNamespace(identity="test")
    (first, original), (second, supporting) = _ramos()
    reader.chunks = [first, second]
    engine = SemanticReader(reader)
    title = "El índice facilita la navegación de las fichas"
    body = "El índice expone la estructura conceptual del sistema y sirve para localizar fichas."
    earlier = _plan(original, title, body)
    engine.state["plans"][first["id"]] = earlier
    key, prepared = engine.prepare_interpretation([second], "Contexto")
    idea, = prepared["payload"]["known_ideas"]
    reason = "Covered by " + idea["id"]
    answer = {"themes": [], "questions": [], "contradictions": [], "warnings": [],
              "passages": [{"reason": reason, "notes": [{"title": title, "body_md": body,
                                                         "quotes": [supporting["text"]], "properties": {}}],
                            "needs_specialist": False}]}
    plans = bind_interpretation(answer, [second], prepared["evidence"], [], flag_review=True)
    later = plans[second["id"]]
    engine.accept_interpretation(key, prepared, [second], answer)
    draft = engine.state["review_drafts"][key]
    assert draft["claim_candidates"] == [idea["id"]]
    engine.accept_draft(key, [second], draft, plans, answer, {})
    assert not later["notes"]
    assert earlier["notes"][0]["citations"] == [
        {"segment_id": original["id"], "quote": original["text"]},
        {"segment_id": supporting["id"], "quote": supporting["text"]},
    ]
    assert later["coverage"][0]["unit_anchor"] == [first["id"], original["id"], original["locator"]]
    assert "Verify whether" in passage_coverage(later, supporting)[1]
    assert unit_audits(engine.state["plans"], [first, second]) == [passage_key(supporting)]


@pytest.mark.parametrize("difference", ["scope", "number", "name", "prose", "origin", "unoffered", "invalid_quote", "uncertain"])
def test_dense_text_retains_independent_criteria_and_fails_closed(difference):
    title = "La repetición de una observación permite contrastar su fiabilidad"
    body = "La repetición de la observación contrasta su fiabilidad bajo condiciones comparables."
    left, first = _source(4, body)
    continuation = {
        "scope": "La repetición de la observación contrasta su fiabilidad solo si las condiciones son comparables.",
        "number": "La repetición de la observación contrasta su fiabilidad tras 16 mediciones comparables.",
        "name": "La repetición de la observación contrasta su fiabilidad según Ana Ferrer.",
    }.get(difference, "La observación se repite en condiciones comparables para contrastar su fiabilidad.")
    right, second = _source(25, continuation, origin="other" if difference == "origin" else "one")
    older = _plan(first, title, body)
    candidates, _ = offer([left, right], [right], {left["id"]: older}, len, 7000, [])
    if difference == "origin":
        assert not candidates
    key = candidates[0]["id"] if candidates else "idea_" + "a" * 20
    current = _plan(second, title, "La muestra debe mantenerse estable." if difference == "prose" else body,
                    "Covered by " + key, "No consta en el original." if difference == "invalid_quote" else None)
    all_plans = {left["id"]: older, right["id"]: current}
    before = deepcopy(all_plans)
    attach(all_plans, {right["id"]: current}, [left, right], [] if difference == "unoffered" else [key],
           {second["id"]} if difference == "uncertain" else set())
    assert all_plans == before


def test_new_granularities_dont_impose_any_per_page_or_passage_quota():
    for mode in ("essential", "balanced", "exhaustive"):
        instruction = granularity_instruction(mode, claim_memory=True)
        assert "%" not in instruction and "at most" not in instruction


def test_literal_original_recovers_previously_translated_draft_without_a_title_match():
    left, first = _source(13, "El índice ofrece una panorámica de la estructura conceptual subyacente del contenido.")
    right, second = _source(29, "El índice permite ver la estructura conceptual subyacente y facilita la navegación.")
    earlier = _plan(first, "The catalogue gives an overview of the collection",
                    "It helps readers find relevant cards and see how their contents are related.")
    books = {left["id"]: earlier}
    assert offer([left, right], [right], books, len, 7000, [])[0] == []
    offered, evidence = offer([left, right], [right], books, len, 7000, [], original_quotes=True)
    assert [n["location"]["page"] for n in offered] == [13]
    assert [s["id"] for s in evidence] == [first["id"]]
    earlier["notes"][0]["citations"][0]["quote"] = second["text"]
    assert offer([left, right], [right], books, len, 7000, [], original_quotes=True)[0] == []


def test_spanish_metadata_locks_draft_prose_before_the_next_batch(monkeypatch):
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.note_language import mismatched_fields

    reader, _, _ = setup(count=2)
    reader.title = "Método de fichas"
    reader.language = "ES"
    reader.dependencies.reviewer = SimpleNamespace(identity="test")
    (first, original), (second, _) = _ramos()
    reader.chunks = [first, second]
    engine = SemanticReader(reader)
    key, request = engine.prepare_interpretation([first], "Contexto en castellano")
    assert "in Spanish (es)" in request["payload"]["instruction"]
    assert "Keep all literal quotations in their original wording" in request["payload"]["instruction"]
    note = {"title": "Els índexs orienten la navegació i ofereixen una visió de la xarxa",
            "body_md": "Aquesta eina ofereix una visió de la xarxa i permet recuperar les fitxes.",
            "quotes": [original["text"]], "properties": {}}
    response = {"themes": [], "questions": [], "contradictions": [], "warnings": [],
                "passages": [{"reason": "Función del índice", "notes": [note], "needs_specialist": False}]}
    plans = bind_interpretation(response, [first], request["evidence"], [], flag_review=True)
    calls = []

    def translate(self, key, phase, payload, validate, schema):
        calls.append(phase)
        assert "Spanish" in payload["instruction"]
        corrected = {"title": "Los índices orientan la navegación y ofrecen una visión de la red",
                     "body_md": "El índice ofrece una visión de la estructura conceptual y sirve para recuperar fichas."}
        validate(corrected)
        return corrected

    monkeypatch.setattr(ContextualReader, "ask", translate)
    engine.accept_interpretation(key, request, [first], response)
    engine.accept_draft(key, [first], engine.state["review_drafts"][key], plans, response, {})
    note, = engine.state["plans"][first["id"]]["notes"]
    assert not mismatched_fields(note, "es")
    assert calls == ["source-language"]
    assert note["citations"] == [{"segment_id": original["id"], "quote": original["text"]}]
    _, next_request = engine.prepare_interpretation([second], "Contexto en castellano")
    reused, = next_request["payload"]["known_ideas"]
    assert reused["title"] == note["title"]
