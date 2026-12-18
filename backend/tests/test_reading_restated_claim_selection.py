"""Offline replay of editorial nominations and reviewer-approved consolidation."""
from types import SimpleNamespace

from backend.domains.llm_wiki import review_synthesis
from backend.domains.llm_wiki.cross_fragment_units import _candidates, _quotes, consolidate, proposals
from backend.domains.llm_wiki.editorial_similarity import related_claims


def _note(page, title, body, quote, section):
    return (
        {"origin_id": "book", "segments": [{"id": str(page), "locator": {"section": section}}]},
        {"notes": [{
            "origin_id": "book", "source_segment_id": str(page), "dimensions": {},
            "title": title, "body_md": body, "managed_key": f"key-{page}",
            "citations": [{"segment_id": str(page), "quote": quote,
                           "locator": {"page": page, "char_start": 20, "char_end": 20 + len(quote)}}],
        }]},
    )


def _index_notes():
    first = _note(13, "Los índices ofrecen una visión panorámica y aceleran la localización de notas clave",
                  "Un índice o tabla de contenido permite localizar con rapidez temas específicos y fichas importantes. "
                  "Al reflejar la estructura conceptual subyacente, también ofrece una visión panorámica del contenido disponible.",
                  "La presencia de un índice facilita la rápida localización de temas específicos o fichas-clave.", "Organización")
    second = _note(29, "Los índices ofrecen una visión panorámica y aceleran la navegación conceptual",
                   "Un índice funciona como una guía visual del sistema: permite percibir su estructura conceptual global "
                   "y desplazarse con mayor eficiencia hasta las notas pertinentes.",
                   "Funcionan como guías visuales, proporcionando una visión panorámica de la estructura conceptual "
                   "subyacente y facilitando la navegación eficiente dentro del sistema.", "Índices y mapas")
    neighbor = _note(30, "Los índices muestran una visión panorámica de la jerarquía conceptual",
                     "Un índice funciona como una guía visual del sistema, pero no sustituye un mapa que muestre "
                     "la relación jerárquica de los conceptos.",
                     "Un mapa permite representar relaciones jerárquicas.", "Índices y mapas")
    neighbor[1]["notes"][0]["citations"].extend(second[1]["notes"][0]["citations"])
    return [first, second, neighbor]


def _pages(pairs):
    return [[note["source_segment_id"] for note in pair] for pair in pairs]


def test_distant_restatement_is_offered_despite_a_nearer_citation_overlap():
    material = _index_notes()
    assert _pages(proposals(material, [], repeated_titles=False)) == [["29", "30"]]
    assert _pages(proposals(material, [], repeated_titles=True)) == [["13", "29"]]
    disconnected = _note(29, "Los índices ofrecen una visión panorámica y aceleran la navegación conceptual",
                         "Conviene registrar el nombre del archivo y copiar los folios de la edición.",
                         "Las referencias anotan nombre y folios.", "Índices y mapas")
    candidates = _candidates([material[0], disconnected])
    assert not related_claims(candidates, set(), [_quotes(note) for _, note in candidates], repeated_titles=True)


def _engine(answer):
    requests = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        requests.append((phase, payload))
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=120000, count_tokens=len)
    engine = SimpleNamespace(
        state={"units_prepared": True, "hierarchical_reading": True, "review_pair_hints": []},
        review_claims=[], reader=worker, save=lambda: None,
    )
    return engine, worker, reviewer, requests


def test_reviewer_approved_restatement_keeps_both_original_locators():
    material = _index_notes()
    notes = [plan["notes"][0] for _, plan in material]
    edit = {
        "pair": 1, "questions": ["¿Cómo facilita un índice la orientación dentro de las notas?"],
        "action": "same_claim", "reason": "Ambos pasajes explican la misma función del índice.",
        "outputs": [{
            "title": notes[0]["title"],
            "body_md": ("Un índice funciona como guía visual del sistema: muestra su estructura conceptual global "
                        "y ofrece una visión panorámica del contenido disponible. "
                        "Actúa como tabla de contenido para que el lector pueda localizar con rapidez temas específicos "
                        "y fichas importantes y desplazarse con mayor eficiencia hasta las notas pertinentes."),
            "sentences": [1, 2, 3], "citations": [1, 2],
        }],
    }
    engine, worker, reviewer, requests = _engine({"summary": "S", "edits": [edit]})
    for _ in range(2):
        assert review_synthesis.synthesize(engine, worker, reviewer, "M", "N", [], reviewed=material) == "S"
    assert [phase for phase, _ in requests] == ["source-synthesis"]
    assert engine.state["independent_synthesis"]["repeated_titles"] is True
    merged, neighbor = consolidate(notes, engine.state["unit_joins"], [])
    assert [c["locator"]["page"] for c in merged["citations"]] == [13, 29]
    assert merged["citations"] == notes[0]["citations"] + notes[1]["citations"]
    assert neighbor["source_segment_id"] == "30"


def test_replay_does_not_replace_pre_change_review_answer(monkeypatch):
    material = _index_notes()
    engine, worker, reviewer, requests = _engine({"summary": "S", "edits": []})
    nominations = review_synthesis._nominations

    def before_change(*args, **kwargs):
        return nominations(*args, repeated_titles=False)

    with monkeypatch.context() as legacy:
        legacy.setattr(review_synthesis, "_nominations", before_change)
        assert review_synthesis.synthesize(engine, worker, reviewer, "M", "N", [], reviewed=material) == "S"
    engine.state["independent_synthesis"].pop("repeated_titles")
    assert review_synthesis.synthesize(engine, worker, reviewer, "M", "N", [], reviewed=material) == "S"
    assert [phase for phase, _ in requests] == ["source-synthesis"]


def test_independent_capture_reference_and_permanent_idea_remain_separate():
    reviewed = [
        _note(42, "La captura provisional registra una idea para retomarla",
              "Anota una pista mínima al momento y procésala después.", "Una pista basta para la captura.", "Captura"),
        _note(43, "La nota bibliográfica conserva la referencia y el contexto",
              "Guarda lo relevante con palabras propias y conserva la referencia.", "Conserva el contexto de la fuente.", "Bibliografía"),
        _note(45, "La nota permanente desarrolla una idea propia para reutilizarla",
              "Redacta una afirmación que pueda sostenerse fuera de la lectura original.", "Desarrolla una idea y enlázala.", "Elaboración"),
    ]
    engine, worker, reviewer, _ = _engine({"summary": "S"})
    review_synthesis.synthesize(engine, worker, reviewer, "M", "N", [], reviewed=reviewed)
    notes = [plan["notes"][0] for _, plan in reviewed]
    assert consolidate(notes, engine.state["unit_joins"], []) == notes


def test_a_rewrite_cannot_remove_a_qualification_from_a_second_note():
    from backend.domains.llm_wiki.cross_fragment_units import review_decisions

    examples = [
        _note(72, "Las afirmaciones centrales requieren fuentes de primera mano",
              "Las afirmaciones centrales del trabajo deben apoyarse en fuentes de primera mano.",
              "Para el objeto de estudio debemos acudir directamente a las fuentes.", "Fuentes"),
        _note(73, "La consulta de primera mano depende de qué se investiga",
              "Si el dato es el objeto directo, hay que consultar fuentes de primera mano. "
              "Para un antecedente fiable no hace falta volver al documento original.",
              "El hecho de fondo puede acreditarse con una historia fiable.", "Fuentes"),
    ]
    notes = [plan["notes"][0] for _, plan in examples]
    response = {"edits": [{
        "pair": 1, "questions": ["¿Cuándo se requieren fuentes de primera mano?"],
        "action": "same_claim", "reason": "Ambas notas hablan de fuentes directas.",
        "outputs": [{
            "title": notes[0]["title"],
            "body_md": "Las afirmaciones centrales y el objeto de estudio requieren fuentes de primera mano.",
            "sentences": [1, 2, 3], "citations": [1, 2],
        }],
    }]}
    joins = review_decisions([notes], response, "es")
    assert not joins
    assert consolidate(notes, joins, []) == notes


def test_distant_phrase_surfaces_same_function_with_different_titles():
    material = [
        _note(13, "Los índices orientan la navegación y ofrecen una visión conceptual",
              "Un índice o tabla facilita el acceso a fichas clave en una caja física o digital. "
              "Además, muestra la estructura conceptual subyacente y ofrece una vista panorámica.",
              "El índice permite localizar fichas clave.", "Organización"),
        _note(29, "Los índices y mapas visuales mejoran el acceso y la comprensión",
              "Los índices funcionan como guías visuales: ofrecen una vista panorámica de la estructura conceptual "
              "subyacente y facilitan la navegación y el acceso a fichas clave.",
              "Ofrecen una visión de conjunto y facilitan la navegación.", "Mapas"),
        _note(30, "Los índices pueden adoptar la forma de diagramas o listas",
              "Elige un formato según cómo se relacionan los temas y cuán extensos son. "
              "El soporte elegido modifica cómo se representan esas conexiones.",
              "Se puede elegir entre una lista y un diagrama.", "Mapas"),
    ]
    material[2][1]["notes"][0]["citations"].extend(material[1][1]["notes"][0]["citations"])
    assert ["13", "29"] not in _pages(proposals(material, [], repeated_titles=True))
    assert _pages(proposals(material, [], repeated_titles=True, phrase_pairs=True))[0] == ["13", "29"]
    response = {
        "summary": "S",
        "edits": [{
            "pair": 1, "questions": ["¿Para qué sirve un índice?"],
            "action": "same_claim", "reason": "Ambos pasajes describen la misma orientación.",
            "outputs": [{
                "title": material[0][1]["notes"][0]["title"],
                "body_md": ("Un índice o tabla facilita el acceso a fichas clave "
                            "en una caja física o digital. Como guía visual, el índice muestra la "
                            "estructura conceptual subyacente: esas guías visuales ofrecen una vista panorámica y facilitan la navegación."),
                "sentences": [1, 2, 3], "citations": [1, 2],
            }],
        }],
    }
    engine, worker, reviewer, requests = _engine(response)
    review_synthesis.synthesize(engine, worker, reviewer, "M", "N", [], reviewed=material)
    notes = [plan["notes"][0] for _, plan in material]
    merged, neighbor = consolidate(notes, engine.state["unit_joins"], [])
    assert [citation["locator"]["page"] for citation in merged["citations"]] == [13, 29]
    assert neighbor["source_segment_id"] == "30"
    assert "different words" in requests[0][1]["instruction"]


def test_refresh_validates_binding_and_preserves_every_paid_passage_receipt():
    from copy import deepcopy

    import pytest
    from backend.domains.llm_wiki.contextual_reading import fingerprint

    answer = {"summary": "S"}
    state = {"completed": True, "units_prepared": True, "hierarchical_reading": 1,
             "independent_revision": "reviewer", "independent_reviews": {"passage": {"answer": "old"}},
             "reviewed_groups": {"batch": {"answer": "old"}}, "plans": {"chunk": {"notes": []}},
             "unit_joins": [["a", "b", "pending"]],
             "independent_synthesis": {"key": "receipt", "answer": answer, "positions": [0],
                                       "binding": fingerprint(["receipt", [0], answer])}}
    intact = deepcopy(state)
    assert not review_synthesis.refresh_restated_claim_review(state, "different")
    assert state == intact
    bad = deepcopy(state)
    bad["independent_synthesis"]["positions"] = [1]
    with pytest.raises(ValueError, match="cached editorial pair"):
        review_synthesis.refresh_restated_claim_review(bad, "reviewer")
    assert review_synthesis.refresh_restated_claim_review(state, "reviewer")
    assert "independent_synthesis" not in state and not state["unit_joins"]
    assert all(state[field] == intact[field] for field in ("plans", "reviewed_groups", "independent_reviews"))
    assert not review_synthesis.refresh_restated_claim_review(state, "reviewer")


def _cross_page_notes():
    title = "Revisar la pertinencia de los metadatos facilita recuperar información"
    first = _note(46, title,
                  "Al revisar, determine si las palabras clave y las fechas siguen siendo pertinentes.",
                  "Evalúe la pertinencia de los metadatos asignados a cada ficha.", "Mantenimiento")
    second = _note(47, title,
                   "Al revisar, compruebe si las palabras clave y las fechas siguen siendo pertinentes.",
                   "Así se recupera la información de forma eficiente.", "Mantenimiento")
    for entry, other in [(first, second), (second, first)]:
        entry[1]["notes"][0]["citations"].append(other[1]["notes"][0]["citations"][0])
    return first, second


def test_same_title_and_cross_page_evidence_are_offered_but_not_merged_without_review():
    from backend.domains.llm_wiki.cross_fragment_units import offer
    first, second = _cross_page_notes()
    notes = [part[1]["notes"][0] for part in (first, second)]
    pairs = proposals([first, second], [], repeated_evidence=True)
    assert pairs[0][0]["_same_source_spans"]
    assert "continuation as a second claim" in offer({"instruction": ""}, pairs)["instruction"]
    assert consolidate(notes, [], []) == notes
    second[1]["notes"][0]["citations"][0] = dict(second[1]["notes"][0]["citations"][0], locator={"page": 48})
    assert not any(pair[0].get("_same_source_spans") for pair in
                   proposals([first, second], [], repeated_evidence=True))


def test_reviewed_same_title_consolidation_keeps_citations_and_existing_title_links():
    from backend.domains.llm_wiki.cross_fragment_units import review_decisions
    first, second = _cross_page_notes()
    notes = [part[1]["notes"][0] for part in (first, second)]
    link = _note(48, "Registrar descubrimientos sin perder su origen",
                 f"Vea [[{notes[0]['title']}]].", "Conserve el rastro de los descubrimientos.", "Mantenimiento")
    linked = link[1]["notes"][0]
    pairs = proposals([first, second, link], [], repeated_evidence=True)
    edit = {"pair": 1, "questions": ["¿Qué metadatos conviene revisar?"],
            "action": "same_claim", "reason": "Ambas notas proponen la misma comprobación.",
            "outputs": [{"title": notes[0]["title"],
                         "body_md": "Al revisar, compruebe si las palabras clave y las fechas siguen siendo pertinentes para recuperar la información.",
                         "sentences": [1, 2], "citations": [1, 2, 3, 4]}]}
    joins = review_decisions(pairs, {"edits": [edit]}, "es")
    assert len(joins) == 1
    assert len(consolidate([*notes, linked], joins, [])) == 3  # old receipt semantics
    merged, reference = consolidate([*notes, linked], joins, [], retained_title_links=True)
    assert {c["locator"]["page"] for c in merged["citations"]} == {46, 47}
    assert reference["body_md"] == linked["body_md"]
    explicit = {**linked, "body_md": f"Vea [[{notes[0]['title']}|otro-id]]."}
    assert len(consolidate([*notes, explicit], joins, [], retained_title_links=True)) == 3


def test_fresh_policy_binds_repeated_evidence_nominations_to_synthesis_receipt():
    first, second = _cross_page_notes()
    engine, worker, reviewer, requests = _engine({"summary": "S"})
    engine.state["claim_memory"] = 3
    for _ in range(2):
        review_synthesis.synthesize(engine, worker, reviewer, "M", "N", [], reviewed=[first, second])
    assert len(requests) == 1
    assert engine.state["independent_synthesis"]["repeated_evidence"] is True
    assert "continuation as a second claim" in requests[0][1]["instruction"]


def test_audit_receives_an_anchored_answer_for_its_literal_page_continuation():
    from backend.domains.llm_wiki.audit_groups import _retained_context
    left = {"id": "p46", "locator": {"page": 46, "paragraph": 5}, "text": "¿Son pertinentes las palabras clave"}
    right = {"id": "p47", "locator": {"page": 47, "paragraph": 1}, "text": "y las fechas de cada ficha?"}
    note = {"source_segment_id": "p46", "title": "Revise los metadatos de cada ficha",
            "body_md": "Revise si siguen siendo pertinentes las palabras clave y las fechas.",
            "citations": [{"segment_id": "p47", "quote": right["text"], "source_locator": right["locator"]}]}
    plan = {"coverage": [{"segment_id": "p47", "unit_anchor": ["a", "p46", left["locator"]]}]}
    reviewed = {"a": ({"origin_id": "r", "segments": [left]}, {"notes": [note]})}
    context, support = _retained_context(right, "r", plan, reviewed)
    assert note["body_md"] in context and support == [left]
    assert _retained_context(right, "other", plan, reviewed) == ("", [])
    assert _retained_context({**right, "locator": {"page": 70}}, "r", plan, reviewed) == ("", [])
    reviewed["a"][1]["notes"].append({**note, "title": "Un posible segundo anclaje"})
    assert _retained_context(right, "r", plan, reviewed) == ("", [])


def test_same_spans_nomination_handles_longer_and_shorter_literal_quotes():
    first, second = _cross_page_notes()
    quote = second[1]["notes"][0]["citations"][0]
    second[1]["notes"][0]["citations"][0] = {**quote, "quote": "Durante la revisión. " + quote["quote"]}
    pairs = proposals([first, second], [], repeated_evidence=True)
    assert pairs[0][0]["_same_source_spans"]
