"""Regression cases for autonomous review, saved choice catalogs and independent comparison."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.cross_fragment_units import proposals, signature
from backend.domains.llm_wiki.editorial_titles import reviewed_title
from backend.domains.llm_wiki.reading_action_contracts import validate_note_dimensions
from backend.domains.llm_wiki.reading_units import check_units, isolation_issues
from backend.domains.llm_wiki.review_claims import confirmed_pairs, request_claims
from backend.domains.llm_wiki.review_prefix import _closed_slots
from backend.domains.llm_wiki.review_synthesis import synthesize
from backend.domains.llm_wiki.semantic_contracts import fields, review_schema
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.tests.test_autonomous_editorial_review import correction, request
from backend.tests.test_editorial_rewrites import note


@pytest.mark.parametrize("pointer", [
    "Su alcance queda matizado en el pasaje siguiente por la lengua y la disciplina.",
    "Las excepciones se tratan en la sección siguiente, donde se estudian en detalle.",
    "Las excepciones se tratan en la siguiente sección.",
    "Las excepciones están en la sección siguiente.",
    "Las referencias deben incluir la fecha de publicación. En la sección siguiente se explican las excepciones.",
    "Las excepciones se explican en las secciones siguientes.",
    "Las excepciones se tratan en los apartados anteriores.",
    "A l’apartat següent s’expliquen les excepcions.",
    "En la sección anterior, se indica cuándo se omite la fecha.",
    "For the exceptions, refer to the previous note.",
    "For exceptions refer to the previous note.",
    "Las excepciones se explican más adelante.",
    "Les excepcions s’expliquen més endavant.",
    "The exceptions are explained below.",
    "The exceptions will be explained later.",
    "The exceptions will be explained in detail later.",
    "The exceptions will be discussed in the following chapter.",
    "The following section will explain the exceptions.",
    "In the next chapter the exceptions will be covered.",
    "The exceptions will be outlined in greater detail below.",
    "The next chapter will detail exactly when to omit the reference.",
    "Las excepciones serán explicadas en el siguiente apartado.",
    "Les excepcions seran explicades a la secció següent.",
    "La sección siguiente explica con más detalle todas las excepciones.",
    "La section suivante expliquera en détail les exceptions.",
    "Les exceptions seront examinées plus en détail ci-dessous.",
    "Se usa ibidem cuando la nota anterior indica a qué obra se refiere la cita. Véase la nota siguiente.",
    "Use ibidem when the previous note specifies the work. The next chapter discusses the exceptions.",
    "Refer to the previous note for exceptions.",
    "In the previous section the exceptions are explained.",
    "Dans la section suivante, les exceptions sont expliquées.",
    "Les excepcions són a la secció següent.",
    "The exceptions are in the next section.",
    "Les exceptions sont dans la section suivante.",
    "Las excepciones se tratan en la sección siguiente: allí se estudian en detalle.",
    "Las excepciones se tratan en la siguiente sección: se estudian en detalle.",
    "Las excepciones se tratan en la sección siguiente: allí se tratan con mayor detalle.",
    "La referencia exige fecha. El apartado anterior precisa cuándo puede omitirse.",
    "La referencia exige fecha. El apartado anterior señala cuándo puede omitirse.",
    "La referencia exige fecha. El apartado anterior enumera qué excepciones hay.",
    "La referencia debe incluir una fecha de publicación. El apartado anterior enumera las excepciones.",
    "La referencia exige fecha, pero el apartado anterior enumera las excepciones.",
    "Véase la página siguiente del libro para las excepciones.",
    "Vegeu la pàgina següent del llibre per a les excepcions.",
    "See the next page of the book for the exceptions.",
    "El apartado anterior señala cuándo puede omitirse: cuando se cumplan las condiciones allí indicadas.",
    "El capítol següent explica quines són les excepcions.",
    "The next section explains when to omit the date.",
    "Les excepcions s’expliquen a l’apartat següent: s’hi expliquen en detall.",
    "The exceptions are listed in the following section: they are discussed in depth.",
    "Les exceptions sont traitées dans la section suivante: elles sont étudiées en détail.",
    "Les excepcions s’expliquen a la secció següent.",
    "Les excepcions s’expliquen a l’apartat següent.",
    "Les excepcions s'expliquen a l'apartat següent.",
    "Véase la página siguiente.",
    "Vegeu la nota anterior per a les excepcions.",
    "The exceptions are explained in the following paragraph.",
    "Les conditions sont précisées dans le passage suivant.",
])
def test_review_targets_dependency_in_later_sentence_even_if_model_leaves_it_unchanged(pointer):
    draft = dict(title="Translation depends on the research question",
                 body_md="Use the original to study the author's language. " + pointer)
    payload = dict(notes=[dict(note=draft)], instruction="Check", autonomous_units=True)
    legacy = deepcopy(payload)
    request_claims(payload, review_schema(1, []))
    assert "[1]" in payload["instruction"]
    siblings = [draft, dict(title="A clear claim", body_md="Keep this note intact.")]
    check_units(SimpleNamespace(payload=payload), siblings)
    assert siblings[0]["review_status"] == "pending" and siblings[0]["body_md"] == draft["body_md"]
    assert "review_status" not in siblings[1] and "review_status" not in draft
    check_units(SimpleNamespace(payload=legacy), [draft])
    assert not isolation_issues(dict(draft, body_md="Use the original for a study of style. "
                                     "A translation can suffice for a secondary historical detail."))


@pytest.mark.parametrize("body", [
    "El punto que continúa en la página siguiente indica que se puede consignar el traductor.",
    "La página siguiente de un índice puede conservar la numeración.",
    "Ibidem només és adequat quan es manté la font de la nota precedent.",
    "Amb ibidem es repeteix punt per punt la nota anterior.",
    "Ibidem remet a la nota anterior quan se cita la mateixa obra.",
    "Ibidem significa «véase la nota anterior» cuando se cita la misma obra.",
    "Ibidem significa «vegeu la nota anterior» quan se cita la mateixa obra.",
    "Ibidem es adecuado si la misma obra se citó en la nota anterior.",
    "Ibidem es adecuado si la misma obra se indica en la nota anterior.",
    "Use ibidem when the same work is listed in the previous note.",
    "Ibidem is used to refer to the previous note when citing the same work.",
    "Abbreviations can refer to the previous note if the source is unchanged.",
    "Ibidem permet de consulter la note précédente pour retrouver le titre de la même œuvre.",
    "Ibidem es adecuado si la nota anterior contiene la referencia a la misma obra.",
    "Ibidem és adequat si la nota anterior conté la referència a la mateixa obra.",
    "Use ibidem when the previous note contains a citation to the same work.",
    "Se usa ibidem cuando la nota anterior indica a qué obra se refiere la cita.",
    "Es fa servir ibidem quan la nota anterior indica a quina obra es refereix la citació.",
    "Use ibidem when the previous note specifies exactly which work is being cited.",
    "La locution ibidem convient si la note précédente précise à quel ouvrage se rapporte la citation.",
    "The following chapter will explain the exception: the date can be omitted for an undated source.",
    "The following section will explain that a translation suffices for secondary references.",
    "The following section will explain in detail that a translation is enough for secondary references.",
    "Les exceptions seront expliquées dans la section suivante : une traduction suffit pour une citation secondaire.",
    "On emploie ibidem si la note précédente contient la référence au même ouvrage.",
    "Se puede abreviar una cita del autor indicado en la nota anterior.",
    "El autor explica que se usa ibidem si se citó la misma obra en la nota anterior.",
    "Ibidem refers to the same work as in the previous footnote.",
    "Una referencia abreviada puede depender de una nota anterior que aparece muchas páginas antes.",
    "El sistema autor-fecha evita renumerar todas las notas posteriores.",
    "Las tablas de las páginas siguientes funcionan como instrumentos de consulta.",
    "Hay que comprobar el año en los créditos. Tras la portada, en la página siguiente, figura el año.",
    "El copyright permite verificar el año. Se consulta en la página siguiente, donde figura el copyright.",
    "El texto explica la regla en el pasaje siguiente: una traducción basta para localizar un dato secundario.",
    "En el pasaje siguiente se explica que una traducción basta para localizar un dato secundario.",
    "En la sección siguiente se explica que basta la traducción.",
    "En la sección siguiente se explica que basta con consultar la traducción.",
    "En el siguiente apartado se explica que la edición de 1941 incluye una tabla.",
    "El apartado anterior explica que basta la traducción.",
    "El apartado anterior explica que si se estudia al autor hay que leer los originales.",
    "La referencia exige fecha. El apartado anterior precisa cuándo puede omitirse: si la fuente no tiene fecha de publicación.",
    "La referencia exige fecha. El apartado anterior señala que puede omitirse si no hay fecha de publicación.",
    "A l’apartat següent s’explica que una traducció basta per localitzar una dada secundària.",
])
def test_meaningful_references_with_the_explanation_are_preserved(body):
    assert not isolation_issues(dict(title="Las referencias dependen del uso", body_md=body))


def test_internal_predicate_needs_selected_evidence_and_support_and_cannot_turn_into_a_case_label():
    proof = dict(text="La sigla y la numeración localizan pasajes en los textos de Peirce",
                 claim="localizan pasajes", why="La recopilación permite identificar el pasaje de Peirce.", cite=17)
    body = "La sigla identifica la recopilación y el número sitúa el pasaje."
    draft = ["Una sigla puede identificar una recopilación"]
    assert reviewed_title(proof, draft, body, [17]) == proof["text"]
    for heading in ("En cada caso, " + proof["text"], proof["text"] + " en cada caso",
                    "En el ejemplo de Peirce, la sigla y la numeración localizan pasajes",
                    "El ejemplo de Peirce y su sigla localizan pasajes en el volumen"):
        qualified = dict(proof, text=heading)
        assert reviewed_title(qualified, draft, body, [17]) == heading
        assert reviewed_title(qualified, draft, body, [18]) is None
        assert reviewed_title(dict(qualified, why=""), draft, body, [17]) is None
    for change in (dict(cite=4), dict(claim="localizan pasa"), dict(why=""),
                   dict(text=proof["text"].replace("localizan", "no localizan")),
                   dict(text="El caso de los pasajes de Peirce", claim="los pasajes")):
        assert reviewed_title({**proof, **change}, draft, body, [17]) is None
    ordinary = "En una cita secundaria puede bastar la traducción consultada"
    assert reviewed_title(ordinary, draft, "En este caso la traducción basta.", [17]) == ordinary
    assert reviewed_title("En 1974 basta la traducción", draft, body, [17]) is None
    assert reviewed_title("L’exemple - Efron", draft, body, [17]) is None


def test_leading_preposition_and_supported_topic_are_not_a_case_predicate():
    body = "En este ejemplo las referencias bibliográficas incluyen la fecha de impresión de Peirce."
    old = ["La referencia depende del objetivo de la cita"]
    assert reviewed_title("En el ejemplo de las referencias bibliográficas", old, body, [1]) is None
    for label in ("Por ejemplo, las referencias bibliográficas", "Per exemple, les referències bibliogràfiques",
                  "For example, the bibliographic references", "Par exemple, les références bibliographiques"):
        assert reviewed_title(label, old, body, [1]) is None
    proof = dict(text="El caso de las referencias bibliográficas", claim="referencias bibliográficas",
                 cite=1, why="La cita concreta de Peirce indica diferencias entre referencias bibliográficas.")
    assert reviewed_title(proof, old, body, [1]) is None
    for label in ("El caso", "El ejemplo"):
        topic = dict(proof, text=f"{label} de las distintas ediciones de Efron", claim="ediciones de Efron",
                     why="La edición de Efron determina si el anexo está presente.")
        support = "Hay que identificar la edición estudiada al comparar las distintas ediciones de Efron."
        assert reviewed_title(topic, old, support, [1]) is None
        verb = "muestra por qué identificar la edición estudiada"
        justified = dict(topic, text=f"{label} de Efron {verb} en una bibliografía", claim=verb)
        assert reviewed_title(justified, old, support, [1]) == justified["text"]
        predicate = "distingue la edición estudiada"
        alt = dict(topic, text=f"{label} de Efron {predicate}", claim=predicate)
        assert reviewed_title(alt, old, support, [1]) == alt["text"]
    claim = "ajuden a identificar edicions"
    title = "Els exemples de citació " + claim
    assert reviewed_title(dict(proof, text=title, claim=claim, why="El títol explica com identificar edicions."),
                          old, "Els exemples mostren les edicions que cal identificar.", [1]) == title


@pytest.mark.parametrize("heading", ["En este ejemplo, las referencias bibliográficas",
                                     "Como ejemplo, las referencias bibliográficas",
                                     "Las referencias bibliográficas en el caso de las ediciones",
                                     "En cada caso, las referencias bibliográficas",
                                     "Las referencias bibliográficas, por ejemplo"])
def test_example_label_cannot_replace_both_titles_in_a_merge(heading):
    from backend.domains.llm_wiki.cross_fragment_units import review_decisions
    from backend.tests.test_editorial_rewrites import edit, example
    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    change["outputs"][0]["title"] = heading
    assert not review_decisions([example()], {"edits": [change]}, "es")


@pytest.mark.parametrize("heading", ["Por ejemplo, el detalle bibliográfico",
                                     "En este ejemplo, el detalle bibliográfico",
                                     "En este caso, el detalle bibliográfico",
                                     "Por ejemplo, detalle bibliográfico",
                                     "Ejemplo: detalle bibliográfico",
                                     "El caso de Efron: detalle bibliográfico",
                                     "El ejemplo de Efron – el detalle bibliográfico",
                                     "En el ejemplo de Efron, el detalle bibliográfico",
                                     "El ejemplo de Efron y el detalle bibliográfico",
                                     "El ejemplo de Efron sobre el detalle bibliográfico",
                                     "El ejemplo de Efron y su detalle bibliográfico",
                                     "El detalle bibliográfico, por ejemplo",
                                     "El detalle bibliográfico, en este caso"])
def test_citing_a_topic_without_stating_the_claim_cannot_replace_either_title(heading):
    from backend.domains.llm_wiki.cross_fragment_units import review_decisions
    from backend.tests.test_editorial_rewrites import edit, example

    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    proof = dict(text=heading, claim="detalle bibliográfico", cite=2,
                 why="La cita ilustra cómo varía el detalle bibliográfico según la edición.")
    change["outputs"][0]["title"] = proof
    assert not review_decisions([example()], {"edits": [change]}, "es")
    proof.update(text="En este ejemplo, el uso de la obra determina el detalle bibliográfico",
                 claim="determina el detalle bibliográfico")
    assert review_decisions([example()], {"edits": [change]}, "es")


@pytest.mark.parametrize("heading", ["En cada caso, el uso de una fuente determina el detalle bibliográfico",
                                     "En cualquier caso, el uso de una fuente determina el detalle bibliográfico",
                                     "El uso de una fuente determina el detalle bibliográfico en cada caso"])
def test_general_case_qualifier_preserves_the_claim(heading):
    from backend.domains.llm_wiki.cross_fragment_units import review_decisions
    from backend.tests.test_editorial_rewrites import edit, example
    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    change["outputs"][0]["title"] = heading
    approved, = review_decisions([example()], {"edits": [change]}, "es")
    assert approved[3]["outputs"][0]["title"] == heading


def saved_dimensions():
    return [dict(field_id="topic", name="Topic", type="relation", multiple=True,
                 choices={"property_1_1": "Rule", "property_1_2": "Example"}),
            dict(field_id="tags", name="Tags", type="multi_select", multiple=True,
                 choices={"B1": "Writing", "B2": "Sources"}),
            dict(field_id="kind", name="Idea", type="select", role="idea_type", multiple=False,
                 choices={"C1": "Concept", "C2": "Method"})]


def test_three_saved_fields_round_trip_from_code_maps_to_scoped_codes_to_stored_labels():
    dims = saved_dimensions()
    original = deepcopy(dims)
    req = request()
    req.update(properties=fields(dims), output_schema=review_schema(3, dims))
    for entry in req["notes"]:
        entry["note"]["properties"]["property_3"] = ["Concept"]
    selection = quote_selection(req)
    assert [set(spec["choices"]) for spec in json.loads(selection.input)["properties"]] == [
        {"A1", "A2"}, {"B1", "B2"}, {"C1", "C2"}]
    changes = correction(selection)
    for change in changes["changes"].values():
        change["properties"]["property_3"] = ["C2"]
    restored = json.loads(selection.restore(json.dumps(changes)))
    values = restored["changes"][0]["replacement"]["properties"]
    assert values == {"property_1": ["Rule"], "property_2": ["Sources"], "property_3": ["Method"]}
    stored = {spec["field_id"]: values[f"property_{i}"] for i, spec in enumerate(dims, 1)}
    validate_note_dimensions(dict(notes=[dict(dimensions=stored, classification_reason="A procedure.")]), dims)
    for wrong in (["C1", "C2"], ["B2"], ["Unknown"], None):
        invalid = deepcopy(changes)
        properties = invalid["changes"]["note_1"]["properties"]
        if wrong is None:
            del properties["property_3"]
        else:
            properties["property_3"] = wrong
        with pytest.raises(ValueError):
            selection.restore(json.dumps(invalid))
    assert dims == original


@pytest.mark.parametrize("bad", [{}, {"A1": ""}, {"A1": "A", "A2": "A"}, {"A1": ["text"]}])
def test_malformed_history_does_not_open_a_field_or_override_current_labels(bad):
    spec = dict(saved_dimensions()[0], choices=bad)
    with pytest.raises(ValueError):
        fields([spec])
    assert fields([{**spec, "allowed_labels": ["Current"]}])[0]["allowed_labels"] == ["Current"]


def test_historical_classification_reconciles_only_with_the_matching_canonical_values():
    from backend.domains.llm_wiki.cross_fragment_units import _candidates, consolidate, review_decisions
    from backend.domains.llm_wiki.editorial_classification import nominate
    from backend.tests.test_editorial_classification import decision, drafts, reduced
    plans, specs = drafts()
    specs[0]["choices"] = dict(zip(("C1", "C2"), specs[0].pop("allowed_labels"), strict=True))
    pair = nominate(_candidates(plans), specs)
    joins = review_decisions([pair], {"edits": [decision()]}, "es")
    notes = reduced(plans, specs)
    merged, = consolidate(notes, joins, specs)
    assert merged["dimensions"]["kind"] == "Concepte"
    del specs[0]["by_label"]
    assert consolidate(notes, joins, specs) == [dict(n, position=i) for i, n in enumerate(notes, 1)]


def material():
    notes = [
        note(1, "La cantidad de información bibliográfica depende del papel de la obra",
             "En el caso de una edición histórica importa la fecha. El detalle depende de su uso."),
        note(2, "Verificar una edición requiere contrastar varias fuentes",
             "Los datos de una edición se comprueban en fuentes independientes."),
        note(3, "El papel de la fuente determina el detalle bibliográfico necesario",
             "La información que hace falta depende del tipo de investigación y del papel de la obra."),
    ]
    notes[1]["citations"].extend(notes[0]["citations"])
    path = [dict(key="section", title="References")]
    segments = [dict(id=str(i), locator=dict(section_path=path)) for i in range(1, 4)]
    return [(dict(origin_id="book", segments=segments), dict(notes=notes))], notes


def test_explicit_pair_survives_a_competing_distant_date_check():
    plans, notes = material()
    notes[2]["title"] = "El papel de la obra determina la información bibliográfica necesaria"
    other = note(4, "La información bibliográfica de la obra exige verificar la fecha de una edición histórica",
                 "En el caso de una edición histórica importa verificar en otras fuentes el año de publicación.")
    plans.append((dict(origin_id="book", segments=[dict(id="4", locator=dict(section_path=[
        dict(key="verification", title="Verification")]))]), dict(notes=[other])))
    claims = [(signature(notes[0]), signature(notes[2]))]
    assert [signature(n) for n in proposals(plans, [])[0]] == [signature(notes[0]), signature(other)]
    offered = [tuple(map(signature, pair)) for pair in proposals(plans, [], claims=claims)]
    assert claims[0] in offered
    assert (signature(notes[0]), signature(other)) not in offered


@pytest.mark.parametrize("opening,qualifier", [("", ""), ("Por ejemplo, ", ""), ("", "En cada caso, "),
                                               ("", "En cualquier caso, ")])
def test_local_fallback_recognizes_a_worked_example_by_title_and_a_shared_detail(opening, qualifier):
    from backend.tests.test_editorial_rewrites import edit, example

    left, right = example()
    left["title"] = "El caso de Efron muestra por qué identificar la edición estudiada"
    left["body_md"] = opening + left["body_md"]
    right["body_md"] = qualifier + right["body_md"]
    check = note(2, "Verificar una fecha exige contrastar varias fuentes",
                 "El año de publicación de una edición se comprueba en fuentes independientes.")
    check["citations"].extend(left["citations"])
    plans, notes = material()
    plans[0][0]["segments"][2]["id"] = right["source_segment_id"]
    notes[:] = [left, check, right]
    assert tuple(map(signature, proposals(plans, [])[0])) == (signature(left), signature(check))
    assert tuple(map(signature, proposals(plans, [], claims=[])[0])) == (signature(left), signature(right))
    right["title"] = edit()["outputs"][0]["title"]
    assert tuple(map(signature, proposals(plans, [], claims=[])[0])) == (signature(left), signature(right))
    for heading in ("En cada caso, el uso de una fuente determina el detalle bibliográfico",
                    "El uso de una fuente determina el detalle bibliográfico en cada caso"):
        right["title"] = heading
        for label in ("El caso de Efron muestra por qué identificar la versión estudiada",
                      "El caso de Efron muestra cómo el anexo determina qué edición estudiar"):
            left["title"] = label
            assert tuple(map(signature, proposals(plans, [], claims=[])[0])) == (signature(left), signature(right))
    right["body_md"] = "La necesidad de documentar cada edición depende del uso de la fuente."
    assert tuple(map(signature, proposals(plans, [], claims=[])[0])) == (signature(left), signature(check))


@pytest.mark.parametrize("hints", [[], ["1+3"]])
def test_grouped_pdf_keeps_nominations_out_of_the_independent_verdict(hints):
    from backend.domains.llm_wiki.disputed_review import finish, proposal
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, validate_answer
    from backend.domains.llm_wiki.semantic_review_findings import include_prior_findings
    from backend.tests.test_disputed_review import verdict

    plans, notes = material()
    targets = []
    for i, (n, src) in enumerate(zip(notes, plans[0][0]["segments"], strict=True)):
        segment = dict(src, text=n["body_md"])
        targets.append((0, i, n, segment, [segment]))
    entries = [dict(note=n) for n in notes]
    payload = dict(notes=entries, instruction="Check", autonomous_units=True, unit_candidates=[[1, 3]])
    schema = review_schema(3, [], require_resolution=True, allow_requests=True)
    request_claims(payload, schema)
    batch = ReviewBatch(0, entries, targets, [], payload, schema, "pending", True, parts=(1, 2))
    original_batch = batch
    finding = dict(offset=0, size=1, prior_findings=["note_1: Check the claim."])
    batch = include_prior_findings(batch, {"pending": finding})
    excerpt = "El uso de la obra determina qué fecha citar"
    replacement = dict(title=notes[0]["title"], body_md=excerpt + ".", properties={}, quotes=[notes[0]["body_md"]])
    deferral = dict(title=notes[1]["title"], body_md="Las excepciones están en la sección siguiente.",
                    properties={}, quotes=[notes[1]["body_md"]])
    answer = dict(assessment="Revised.", changes=[dict(note=1, replacement=replacement), dict(note=2, replacement=deferral)],
                  warnings=[], unresolved_issues=[], evidence_requests=[], same_claims=hints)
    calls = []

    def ask(key, phase, data, validate, schema, **kwargs):
        calls.append(phase)
        assert "same_claims" not in data and data["proposed_notes"][0]["body"] == excerpt + "."
        result = verdict(findings=[1], reading_excerpt=excerpt, reason="El uso de la obra determina la fecha que se cita.")
        validate(result)
        return result

    reader = SimpleNamespace(ask=ask, dimensions=[], language="es", dependencies=SimpleNamespace(citation_issues=None))
    validate_answer(answer, proposal(batch), reader)
    result = finish(reader, SimpleNamespace(identity="reviewer"), batch, answer, None)
    assert result["same_claims"] == hints and result["resolution_proofs"]["decisions"]
    from backend.domains.llm_wiki.semantic_review_execution import restore_review_result, store_result
    reader.models, reader.warnings, reader.chunks = [], [], []
    engine = SimpleNamespace(reader=reader, deps=SimpleNamespace(reviewer=SimpleNamespace(identity="reviewer")),
                             state={"step": 0, "reviewed_groups": {}, "review_pair_hints": {}}, save=lambda: None)
    store_result(engine, batch, (result, [], []))
    for request_batch in (batch, original_batch):
        fixed, retained, other = restore_review_result(engine, request_batch)[1]
        assert fixed["body_md"] == replacement["body_md"]
        assert retained["review_status"] == "pending" and retained["body_md"] == notes[1]["body_md"]
        assert other == notes[2]
    assert calls == ["source-assessment"]


@pytest.mark.parametrize("fresh", [False, True])
def test_cached_wire_and_field_repair_use_the_title_rules_of_the_paid_request(fresh):
    req = request()
    body = "La edición de Efron determina el detalle bibliográfico para identificar el anexo."
    req["notes"][0]["primary"]["text"] = body
    req["notes"][0]["note"]["quotes"] = [body]
    original = req["notes"][0]["note"]["title"]
    if fresh:
        req["instruction"] = "Review."
        request_claims(req, req["output_schema"])
    selection = quote_selection(req)
    raw = correction(selection)
    changed = raw["changes"]["note_1"]
    title = "La edición determina el detalle bibliográfico en el caso de Efron"
    changed.update(body=body, title=dict(text=title, claim="determina el detalle bibliográfico",
                                        cite=changed["own"][0], why="La edición de Efron identifica el anexo."))
    expected = title if fresh else original
    validated = json.loads(selection.restore(json.dumps(raw)))
    assert validated["changes"][0]["replacement"]["title"] == expected
    changed["properties"]["property_1"] = ["B1"]
    repair = selection.repair_categories(json.dumps(raw))
    assert json.loads(repair.input)["fields"]["field_1"]["title"] == expected
    repaired = selection.restore(repair.restore(json.dumps({"field_1": ["A1"]})))
    assert json.loads(repaired) == validated


@pytest.mark.parametrize("fresh", [False, True])
def test_replaying_a_receipt_retains_the_original_title_decision(fresh):
    from backend.tests.test_editorial_rewrites import edit, example
    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    change["outputs"][0]["title"] = dict(
        text="La edición determina el detalle bibliográfico en el caso de Efron",
        claim="determina el detalle bibliográfico", cite=1,
        why="La edición de Efron determina si el anexo está presente.")
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(phase)
        answer = {"summary": "Resumen", "edits": [change]}
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=50000, count_tokens=len)
    state = {"units_prepared": True, "hierarchical_reading": 1}
    if fresh:
        state["review_pair_hints"] = {}
    engine = SimpleNamespace(state=state, reader=worker, review_claims=[], save=lambda: None)
    for _ in range(2):
        synthesize(engine, worker, reviewer, "M", "N", [], reviewed=[({"origin_id": "book"}, {"notes": example()})])
        assert len(state["unit_joins"]) == int(fresh)
    assert calls == ["source-synthesis"]


def test_principle_and_case_are_offered_independently_of_shared_quotes():
    plans, notes = material()
    for _ in range(2):
        pairs = proposals(plans, [], claims=[])
        assert [n["source_segment_id"] for n in pairs[0]] == ["1", "3"]
        notes[2]["citations"].extend(notes[0]["citations"])
    assert notes[1]["title"].startswith("Verificar") and len(notes) == 3


def test_nomination_is_scoped_to_eligible_drafts_and_never_approves_a_merge():
    plans, notes = material()
    payload = dict(notes=[dict(note=n) for n in notes], instruction="Independent", unit_candidates=[[1, 2], [1, 3]])
    schema = review_schema(3, [], require_resolution=True, allow_requests=True)
    request_claims(payload, schema)
    batch = SimpleNamespace(payload=payload, targets=[(0,), (0,), (0,)])
    hints = confirmed_pairs(batch, ["1+3", "2+3", "4+1"], notes, plans)
    assert hints == [(signature(notes[0]), signature(notes[2]))]
    assert not confirmed_pairs(batch, ["1+3"], [notes[0], notes[1], {"_review_omission": "Excluded"}], plans)
    # No lexical connection is required when the reviewer has explicitly identified the pair.
    notes[2]["title"] = "La finalidad decide cuánto citar"
    notes[2]["body_md"] = "Las referencias se adaptan al uso."
    hints = confirmed_pairs(batch, ["1+3"], notes, plans)
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(phase)
        answer = {"summary": "En el caso de una edición histórica importa la fecha."}
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=100000, count_tokens=len)
    engine = SimpleNamespace(state={"units_prepared": True, "hierarchical_reading": 1, "review_pair_hints": {}},
                             review_claims=hints, reader=worker, save=lambda: None)
    for _ in range(2):
        synthesize(engine, worker, reviewer, "M", "N", [], reviewed=plans)
        assert not engine.state["unit_joins"]
    assert calls == ["source-synthesis"]
    assert [n["source_segment_id"] for n in proposals(plans, [], claims=hints)[0]] == ["1", "3"]
    notes[2]["dimensions"]["kind"] = ["Incompatible"]
    assert all("3" not in [n["source_segment_id"] for n in pair]
               for pair in proposals(plans, [{"field_id": "kind"}], claims=hints))


@pytest.mark.parametrize("include", [True, False])
def test_interrupted_response_preserves_unrelated_complete_slots_without_applying_pair_decisions(include):
    req = request()
    req.update(instruction="Check", unit_candidates=[[2, 3]])
    req["output_schema"] = review_schema(3, req["properties"], require_resolution=True, allow_requests=True)
    request_claims(req, req["output_schema"])
    selection = quote_selection(req)
    common = dict(assessment="Read", warnings=[], unresolved_issues=[], source_limitations=[], evidence_requests=[])
    complete = correction(selection)["changes"]
    raw = json.dumps({**common, **({"same_claims": ["2+3"]} if include else {}), "changes": complete})
    recovered, slots = _closed_slots(raw.split('"note_2"')[0], selection)
    assert recovered == common and slots == {"note_1": complete["note_1"]}


def test_cross_batch_reordering_cannot_drop_a_second_fitting_rule_and_example():
    from backend.domains.llm_wiki.review_synthesis import _select_pairs

    def pair(i, text):
        return [note(i, f"Claim {i}", text), note(i + 1, f"Comparison {i}", text)]

    first, second = pair(1, "A long explanation. " * 18), pair(3, "Specific demonstration. " * 16)
    first[0]["_question_pair"] = second[0]["_question_pair"] = True
    short = pair(5, "Brief example.")
    source = {"instruction": ""}
    chosen, payload = _select_pairs(source, [first, second, short], [first, short, second], True,
                                    SimpleNamespace(count_tokens=len),
                                    lambda phase, body: len(body["possible_equivalents"]) <= 2)
    assert chosen == [0, 1]
    assert "_question_pair" not in json.dumps(payload)
