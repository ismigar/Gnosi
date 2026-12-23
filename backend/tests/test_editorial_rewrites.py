"""Offline behavior of the optional editing portion of the final independent review."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.cross_fragment_units import consolidate, decisions, proposals
from backend.domains.llm_wiki.review_synthesis import synthesize


def note(i, title, body):
    return dict(title=title, body_md=body, source_segment_id=str(i), origin_id="book", dimensions={},
                managed_key=f"key-{i}", citations=[dict(segment_id=str(i), quote=body, locator={"page": i})])


def example():
    return [
        note(1, "El ejemplo de las ediciones", "Según Efron, solo la edición de 1970 incluye el anexo."),
        note(52, "La función de la edición determina el detalle bibliográfico",
             "El detalle bibliográfico depende del uso de la edición y de su anexo."),
    ]


def edit():
    return dict(pair=1, action="same_claim", reason="La edición concreta identifica el texto de estudio.",
                outputs=[dict(title="El uso de una fuente determina el detalle bibliográfico",
                              body_md="El detalle bibliográfico depende del uso de la fuente. "
                                      "Para estudiar el anexo hay que identificar la edición porque, según Efron, "
                                      "solo la de 1970 lo incluye.",
                              sentences=[1, 2], citations=[1, 2])])


def review(pair, answer, *, budget=50000, findings=None):
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(payload)
        if key.startswith("review-map-"):
            return {"summary": "Reviewed."}
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=budget, count_tokens=len)
    engine = SimpleNamespace(state={"units_prepared": True}, reader=worker, save=lambda: None)
    reviewed = [({"origin_id": "book"}, {"notes": pair})]
    for _ in range(2):
        synthesize(engine, worker, reviewer, "M", "N", findings or [], reviewed=reviewed)
    return calls, engine.state["unit_joins"]


def test_reviewer_rewrites_earlier_example_with_principle_and_reuses_bound_checkpoint():
    pair = example()
    original = deepcopy(pair)
    calls, joins = review(pair, {"summary": "S", "edits": [edit()]})
    request, = calls
    assert request["possible_equivalents"][0][0]["citations"][0]["quote"] == pair[0]["body_md"]
    merged, = consolidate(pair, joins, [])
    assert merged["title"] == edit()["outputs"][0]["title"]
    assert merged["body_md"] == edit()["outputs"][0]["body_md"]
    assert merged["citations"] == pair[0]["citations"] + pair[1]["citations"]
    assert merged["managed_key"] == "key-1"
    assert pair == original

    # A renamed target with an inbound link or a changed quotation must be left alone.
    reference = note(3, "Otra cuestión", f'Ver [[{pair[0]["title"]}|referencia]].')
    assert len(consolidate([*pair, reference], joins, [])) == 3
    pair[1]["citations"][0]["quote"] = "Una cita distinta."
    assert len(consolidate(pair, joins, [])) == 2


def test_retrieval_across_distant_sections_shared_quotation_and_same_chunk():
    pair = example()
    distant = [({"origin_id": "book", "section": "Intro"}, {"notes": pair[:1]}),
               ({"origin_id": "book", "section": "Appendix"}, {"notes": pair[1:]})]
    assert proposals(distant, []) == [pair]
    other = note(2, "Un indicio", "Datos distintos.")
    other["citations"].extend(pair[0]["citations"])
    assert proposals([({"origin_id": "book"}, {"notes": [pair[0], other]})], []) == [[pair[0], other]]
    assert not proposals([(distant[0][0], distant[0][1]), ({"origin_id": "other"}, distant[1][1])], [])
    other["review_status"] = "pending"
    assert not proposals([({"origin_id": "book"}, {"notes": [pair[0], other]})], [])


def test_two_independent_criteria_keep_primary_citations_and_only_the_example_moves():
    first = note(1, "El índice reproduce los títulos",
                 "El índice debe reproducir los títulos exactos. Por ejemplo, la sangría distingue niveles.")
    second = note(2, "La jerarquía del índice", "El índice refleja la jerarquía visual de los niveles.")
    first["citations"][0]["quote"] = "El índice debe reproducir los títulos exactos."
    first["citations"].append(dict(segment_id="3", quote="Por ejemplo, la sangría distingue niveles.",
                                    locator={"page": 3, "char_start": 40, "char_end": 110}))
    pair = [first, second]
    moved = dict(pair=1, action="redistribute_examples", reason="La sangría explica la jerarquía, no la exactitud.",
                 outputs=[dict(title=first["title"], body_md="El índice reproduce los títulos exactos.",
                               sentences=[1], citations=[1]),
                          dict(title="El índice muestra la jerarquía de los apartados",
                               body_md="El índice muestra la jerarquía visual porque la sangría distingue los niveles.",
                               sentences=[2, 3], citations=[2, 3])])
    _, joins = review(pair, {"summary": "S", "edits": [moved]})
    left, right = consolidate(pair, joins, [])
    assert "sangría" not in left["body_md"] and "sangría" in right["body_md"]
    assert left["citations"] == first["citations"][:1]
    assert right["citations"] == [first["citations"][1], second["citations"][0]]
    assert [left["managed_key"], right["managed_key"]] == ["key-1", "key-2"]
    twice = deepcopy(moved)
    twice["outputs"][0]["body_md"] = first["body_md"]
    twice["outputs"][1]["body_md"] = second["body_md"] + " Por ejemplo, la sangría distingue niveles."
    assert not review(pair, {"summary": "S", "edits": [twice]})[1]
    wrong_voice = deepcopy(moved)
    wrong_voice["outputs"][1]["title"] = "Efron defiende la jerarquía del índice"
    wrong_pair = [{**first, "title": "Efron defiende la exactitud del índice"}, second]
    assert not review(wrong_pair, {"summary": "S", "edits": [wrong_voice]})[1]
    moved["outputs"][0].update(body_md=first["body_md"], sentences=[1, 2], citations=[1, 2])
    assert not review(pair, {"summary": "S", "edits": [moved]})[1]
    for response in [{"summary": "S"}, {"summary": "S", "edits": []}, {"summary": "S", "combine": [1]}]:
        assert not review(pair, response)[1]


@pytest.mark.parametrize("change", ["uncited", "dropped", "qualification", "attribution", "invented",
                                    "append", "unresolved", "incomplete", "link"])
def test_incomplete_or_unsafe_rewrites_leave_both_notes_untouched(change):
    pair, candidate = example(), edit()
    result = candidate["outputs"][0]
    if change == "uncited":
        result["citations"] = [1]
    elif change == "dropped":
        result["sentences"] = [1]
    elif change == "append":
        result["body_md"] = "\n\n".join(n["body_md"] for n in pair)
    elif change == "link":
        pair[1]["body_md"] += " [[Edición]]."
        result["sentences"].append(3)
    else:
        old, replacement = {"qualification": ("solo", ""), "attribution": ("Efron", "Otro"),
                            "invented": ("1970", "1971"), "unresolved": ("incluye", "incluye note_3"),
                            "incomplete": ("incluye.", "incluye. El fragmento está truncado.")}[change]
        result["body_md"] = result["body_md"].replace(old, replacement)
    assert not decisions([pair], {"edits": [candidate]}, language="es")


def test_review_prioritizes_complete_evidence_over_edits_and_reuses_reduction():
    material = [dict(quote="A" * 550, corrections=[{"reason": f"change-{n}"}]) for n in range(10)]
    calls, joins = review(example(), {"summary": "S"}, budget=2200, findings=material)
    assert not joins and "possible_equivalents" not in calls[-1]
    assert [row for request in calls for row in request.get("material", [])] == [{"source_map": "M"}, {"notes_map": "N"}, *material]


def test_overlapping_edit_is_ambiguous():
    with pytest.raises(ValueError):
        review(example(), {"summary": "S", "edits": [edit()], "combine": [1]})


def test_rewrite_survives_real_reduction_and_is_bound_to_sliced_evidence():
    from backend.domains.llm_wiki.planning import validate_ai_dimensions, validate_and_reduce_plans
    pair = example()
    chunks, originals = [], []
    for index, n in enumerate(pair, 1):
        segment = {"id": n["source_segment_id"], "text": n["body_md"], "locator": {"page": index}}
        originals.append(segment)
        locator = {**segment["locator"], "char_start": 0, "char_end": len(segment["text"])}
        n["citations"] = [dict(segment_id=segment["id"], quote=segment["text"], source_locator=locator)]
        del n["origin_id"], n["managed_key"]
        chunks.append(({"origin_id": "book", "segments": [{**segment, "locator": locator}]}, {"notes": [n]}))
    _, joins = review(pair, {"summary": "S", "edits": [edit()]})
    origins = [{"origin_id": "book", "snapshot_id": "edition", "segments": originals}]
    reduced, warnings = validate_and_reduce_plans(chunks, origins, [], normalized_text=str,
                                                   validate_dimensions=validate_ai_dimensions)
    assert not warnings
    combined, = consolidate(reduced, joins, [])
    assert [c["locator"] for c in combined["citations"]] == [n["citations"][0]["source_locator"] for n in pair]
    assert all(c["snapshot_id"] == "edition" for c in combined["citations"])
    reduced[0]["citations"][0]["locator"] = {"page": 1, "char_start": 1, "char_end": 71}
    assert len(consolidate(reduced, joins, [])) == 2


def test_protected_coverage_and_conflicting_classifications_are_excluded():
    pair = example()
    plan = {"notes": pair, "coverage": [{"segment_id": "1", "reason": "Supporting example"}]}
    assert not proposals([({"origin_id": "book"}, plan)], [])
    pair[0]["dimensions"]["kind"] = ["A"]
    pair[1]["dimensions"]["kind"] = ["B"]
    assert not proposals([({"origin_id": "book"}, {"notes": pair})], [{"field_id": "kind"}])


def test_adjacent_example_can_precede_principle_without_repeating_its_words():
    pair = [note(1, "El caso de Efron", "La versión ampliada sustituye el texto original."),
            note(2, "Los datos bibliográficos dependen del propósito", "El uso determina el detalle de una ficha.")]
    chapter = "Referencias y fuentes"
    segments = [{"id": n["source_segment_id"], "locator": {"section": chapter}} for n in pair]
    options = proposals([({"origin_id": "book", "segments": segments}, {"notes": pair})], [])
    assert len(options) == 1
    from backend.domains.llm_wiki.cross_fragment_units import offer
    shown = offer({"instruction": ""}, options)["possible_equivalents"][0]
    assert [row["section"] for row in shown] == [[chapter], [chapter]]


def test_attribution_supplied_only_in_the_title_cannot_disappear():
    pair, candidate = example(), edit()
    pair[0]["title"] = "La observación de Efron"
    pair[0]["body_md"] = "Solo la edición de 1970 incluye el anexo."
    out = candidate["outputs"][0]
    out["body_md"] = out["body_md"].replace(", según Efron,", "")
    assert not decisions([pair], {"edits": [candidate]}, language="es")


@pytest.mark.parametrize("title,body", [
    ("Efron y las ediciones", "Solo la edición de 1970 incluye el anexo."),
    ("El ejemplo de las ediciones", "Efron advierte que solo la edición de 1970 incluye el anexo."),
])
def test_initial_author_must_survive_review(title, body):
    pair, candidate = example(), edit()
    pair[0] = note(1, title, body)
    out = candidate["outputs"][0]
    out["body_md"] = out["body_md"].replace(", según Efron,", "")
    assert not review(pair, {"summary": "S", "edits": [candidate]})[1]


def test_priority_for_a_shared_named_example_under_a_bounded_review():
    def material(i, name, illustration):
        row = note(i, "La prueba de una teoría", f"{'El ejemplo de' if illustration else 'El estudio de'} {name} explica la teoría.")
        row["citations"] = [{"segment_id": str(i // 2), "quote": "La prueba de una teoría."}]
        return row

    same = [material(2, "Martínez", True), material(3, "Martínez", False)]
    unrelated = [material(4, "Schmidt", True), material(5, "Wagner", False)]
    assert proposals([({"origin_id": "book"}, {"notes": same + unrelated})], [])[0] == same


def test_keep_largest_fitting_ranked_prefix_and_reuse_one_synthesis(monkeypatch):
    from backend.domains.llm_wiki import cross_fragment_units

    pairs = [example() for _ in range(8)]
    for i, pair in enumerate(pairs):
        pair[0]["title"] = f"Claim {i}"
        pair[1]["citations"][0]["quote"] = "x" * 4200
    monkeypatch.setattr(cross_fragment_units, "proposals", lambda *_: pairs)
    calls, _ = review(example(), {"summary": "S"}, budget=200000)
    assert len(calls) == 1
    assert [p[0]["title"] for p in calls[0]["possible_equivalents"]] == [f"Claim {i}" for i in range(5)]


def test_repeated_quote_reference_preserves_handles_and_distinguishes_locators():
    from backend.domains.llm_wiki.cross_fragment_units import offer
    pair = example()
    repeated = deepcopy(pair[0]["citations"][0])
    pair[1]["citations"].extend([repeated, {**repeated, "locator": {"page": 99}}])
    block, = offer({"instruction": ""}, [pair])["possible_equivalents"]
    _, ref, distinct = block[1]["citations"]
    assert ref == {"number": 3, "same_quote_as": 1, "primary": False}
    assert distinct["quote"] == repeated["quote"]
    assert pair[1]["citations"][1]["quote"] == repeated["quote"]


def test_efron_reject_topic_only_title_or_body_that_just_echoes_title():
    from backend.domains.llm_wiki.reading_units import isolation_issues
    weak = edit()
    weak["outputs"][0]["title"] = "Ejemplo de Efron"
    assert not review(example(), {"summary": "S", "edits": [weak]})[1]
    title = "La funció d’una font determina el grau de detall bibliogràfic necessari"
    assert isolation_issues(note(1, title, title + "."), rewrite=True)
    assert not isolation_issues(note(1, title, "Les edicions de l'estudi d'Efron importen si se n'estudia l'evolució."))


def test_rewrite_cannot_strengthen_title_while_retaining_citations():
    from backend.domains.llm_wiki.editorial_rewrites import approved

    pair, change = example(), edit()
    output = change["outputs"][0]
    output["title"] = pair[1]["title"]
    assert approved(pair, change, "es")
    output["title"] = output["title"].replace("determina", "siempre determina")
    assert not approved(pair, change, "es")
