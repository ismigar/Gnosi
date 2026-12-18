"""Semantic review keeps source bindings and asks for independently useful ideas."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.cross_fragment_units import consolidate, offer, proposals
from backend.domains.llm_wiki.reading_units import check_units
from backend.domains.llm_wiki.review_categories import category_repair
from backend.domains.llm_wiki.review_synthesis import synthesize
from backend.domains.llm_wiki.semantic_contracts import fields, review_schema, validate_schema
from backend.domains.llm_wiki.semantic_quote_contracts import source_key
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.tests.test_editorial_rewrites import edit, example, note


def request(n=3):
    dims = [dict(name="Type", field_id="type", type="select", allowed_labels=["Rule", "Example"], role="idea_type"),
            dict(name="Subject", field_id="subject", type="select", allowed_labels=["Writing", "Sources"])]
    entries = []
    for i in range(n):
        primary = dict(document="Source", text=f"Material {i}. More evidence. Separate example. Extra detail.",
                       location=dict(page=i+1, paragraph=3, section="Methods",
                                     section_path=[dict(key="c", title="Research"), dict(key="m", title="Methods")], char_start=6))
        draft = dict(title=f"Source {i} is useful when it clarifies the question", body_md="A draft.",
                     classification_reason="A rule.", quotes=[primary["text"]],
                     properties={"property_1": ["Rule"], "property_2": ["Writing"]})
        entries.append(dict(primary=primary, note=draft, support=[]))
    return dict(phase="verify", reading_engine="semantic", notes=entries, autonomous_units=True,
                output_schema=review_schema(n, dims), properties=fields(dims))


def correction(selection):
    return dict(assessment="Checked", warnings=[],
                changes={f"note_{n}": dict(title=None, body="Explain the principle through the case.",
                                            why="Evidence supports it.", own=[ids[0]], also=[],
                                            properties={"property_1": ["A1"], "property_2": ["B2"]})
                         for n, ids in enumerate(selection.primary_ids, 1)})


def test_draft_title_retention_is_per_slot_and_repairs_keep_the_same_evidence():
    req = request()
    saved = deepcopy(req)
    selection = quote_selection(req)
    answer = correction(selection)
    answer["changes"]["note_2"]["title"] = "A revised title with a narrower scope"
    raw = json.dumps(answer)
    amendment = selection.review_repair(raw, ValueError("Check the last note"))
    patch = correction(selection)
    patch["changes"]["note_2"] = None
    patch["changes"]["note_3"]["also"] = [selection.primary_ids[0][0]]
    fixed = amendment.restore(json.dumps(patch))
    restored = json.loads(selection.restore(fixed))
    validate_schema(restored, req["output_schema"])
    a, b, c = [row["replacement"] for row in restored["changes"]]
    assert a["title"] == req["notes"][0]["note"]["title"]
    assert b["title"] == answer["changes"]["note_2"]["title"]
    assert c["title"] == req["notes"][2]["note"]["title"]
    assert c["properties"] == {"property_1": ["Rule"], "property_2": ["Sources"]}
    assert c["quotes"] == ["Material 2.", "Material 0."]
    assert c["quote_source_keys"] == [source_key(req["notes"][i]["primary"]) for i in (2, 0)]
    assert req == saved


def test_compact_repair_rejects_foreign_labels_and_wrong_or_unlinked_evidence():
    req = request()
    req["pdf_page_pairs"] = [[1, 2]]
    selection = quote_selection(req)
    answer = correction(selection)
    first = answer["changes"]["note_1"]
    first["properties"]["property_1"] = ["B1"]
    raw = json.dumps(answer)
    with pytest.raises(ValueError):
        selection.restore(raw)
    repair = category_repair(raw, selection.schema, selection.categories, selection.review_titles)
    task = json.loads(repair.input)["fields"]["field_1"]
    assert task["title"] == req["notes"][0]["note"]["title"] and task["body_md"] == first["body"]
    assert task["reason"] == first["why"]
    updated = repair.restore(json.dumps({"field_1": ["A2"]}))
    assert json.loads(selection.restore(updated))["changes"][0]["replacement"]["properties"]["property_1"] == ["Example"]
    first["properties"]["property_1"] = ["A1"]
    for fields_ in ({"own": [selection.primary_ids[1][0]]}, {"also": [999]}, {"body_md": "extra"}, {"title": ""}):
        with pytest.raises(ValueError):
            selection.restore(json.dumps({**answer, "changes": {**answer["changes"], "note_1": {**first, **fields_}}}))


def test_packed_sources_preserve_exact_excerpts_retained_quotes_distinct_documents_and_locations():
    req = request(5)
    req["notes"][0]["primary"].update(document="Other")
    req["notes"][0]["primary"]["location"]["section"] = "Original spelling"
    first = req["notes"][0]["primary"]
    req["pdf_quote_sources"] = [(source_key(e["primary"]), source_key(e["primary"])) for e in req["notes"]]
    req["verified_pdf_excerpts"] = {source_key(first): {"0": [(0, 8)], "retained": [(0, 10)]}}
    selection = quote_selection(req)
    wire = json.loads(selection.input)
    entry = wire["source_quotes"][0]
    assert entry[:4] == [1, 1, 3, "s1"]
    assert entry[4][0] == {"text": "Material 0.", "verified_excerpts": [{"quote_id": 1, "text": "Material"}]}
    assert entry[4][1] == [2, " More evidence."]
    assert entry[5] == {"char_start": 6, "section": "Original spelling"}
    assert entry[6]["document"] == "Other"
    retained, = entry[6]["retained_quotes"]
    assert wire["source_quotes"][1][6]["document"] == "Source"
    assert wire["section_paths"]["s1"] == first["location"]["section_path"]
    answer = correction(selection)
    answer["changes"]["note_1"]["own"] = [retained["quote_id"]]
    record = json.loads(selection.restore(json.dumps(answer)))["changes"][0]["replacement"]
    assert record["quotes"] == ["Material 0"] and record["quote_source_keys"] == [source_key(first)]


def test_one_note_without_short_field_names_can_also_keep_a_supported_title():
    req = request(1)
    selection = quote_selection(req)
    change = dict(title=None, body_md="Explanation", classification_reason="Rule", primary_quote_ids=[1],
                  context_quote_ids=[], properties={"property_1": ["A1"], "property_2": ["B2"]})
    raw = json.dumps(dict(assessment="OK", warnings=[], changes={"note_1": change}))
    assert json.loads(selection.restore(raw))["changes"][0]["replacement"]["title"] == req["notes"][0]["note"]["title"]


def test_new_section_without_shared_citations_is_nominated_even_under_local_competition():
    left = note(1, "A provisional outline lets you start where evidence is strongest",
                "Separate drafting order from presentation order using a provisional outline.")
    right = note(90, "Write the strongest chapter first",
                 "A provisional outline guides presentation order separately from drafting order.")
    distractors = [note(i, "Bibliographic catalogue", "The catalogue indexes every edition.") for i in range(2, 70)]

    def group(n, section):
        path = [dict(key=section, title="Discussion")]
        return dict(origin_id="book", segments=[dict(id=n["source_segment_id"], locator=dict(section_path=path))]), dict(notes=[n])

    material = [group(left, "a"), *(group(d, "a") for d in distractors), group(right, "b")]
    offered = proposals(material, [])
    assert [n["title"] for n in offered[0]] == [left["title"], right["title"]]
    right["dimensions"]["kind"] = ["different"]
    assert not any(n["title"] == right["title"] for pair in proposals(material, [{"field_id": "kind"}]) for n in pair)
    right["dimensions"].clear()
    material[-1][0]["origin_id"] = right["origin_id"] = "other"
    assert not any(n["title"] == right["title"] for pair in proposals(material, []) for n in pair)


def test_group_review_cannot_shortcut_the_independent_decision():
    from backend.tests.test_reading_units import BODY, TITLE, example as batch_example
    batch = batch_example()
    merged = dict(title=TITLE, body_md=BODY, citations=[t[2]["citations"][0] for t in batch.targets])
    answer = [merged, {"_review_omission": "JOIN 1"}]
    check_units(batch, answer)
    batch.defer_joins = True
    with pytest.raises(ValueError):
        check_units(batch, answer)


def evaluate(items, answer, budget=100000):
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(payload)
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=budget, count_tokens=len)
    engine = SimpleNamespace(state={"units_prepared": True, "hierarchical_reading": 1}, reader=worker, review_claims=[], save=lambda: None)
    for _ in range(2):
        synthesize(engine, worker, reviewer, "M", "N", [], reviewed=[({"origin_id": "book"}, {"notes": items})])
        result = consolidate(items, engine.state["unit_joins"], [])
    assert len(calls) == 1
    return calls[0], result


def test_decision_scope_must_match_the_rewrite():
    pair = example()
    proposal = edit()
    with pytest.raises(ValueError):
        evaluate(pair, dict(summary="S", edits=[proposal]))
    proposal["questions"] = ["¿Qué ediciones identificar?", "¿Dónde colocar el índice?"]
    _, separate = evaluate(pair, dict(summary="S", edits=[proposal]))
    assert len(separate) == 2
    proposal["questions"] = ["¿Cómo influye el uso de la obra en el detalle bibliográfico?"]
    _, combined = evaluate(pair, dict(summary="S", edits=[proposal]))
    assert len(combined) == 1 and combined[0]["citations"] == pair[0]["citations"] + pair[1]["citations"]


def test_budget_skips_oversize_pair_and_resumes_against_the_actual_pair(monkeypatch):
    from backend.domains.llm_wiki import cross_fragment_units
    big = [note(3, "First claim", "First claim carries " + "x" * 5500),
           note(4, "Second claim", "Second claim carries " + "x" * 5500)]
    pair = example()
    monkeypatch.setattr(cross_fragment_units, "proposals", lambda *_, **_options: [big, pair])
    answer = dict(summary="S", edits=[dict(edit(), questions=["¿Cuánto detalle requiere la referencia?"])])
    sent, final = evaluate([*big, *pair], answer, budget=5500)
    assert sent["possible_equivalents"][0][0]["title"] == pair[0]["title"]
    assert [n["title"] for n in final] == [big[0]["title"], big[1]["title"], edit()["outputs"][0]["title"]]


def test_shorter_pairs_keep_section_and_all_primary_and_context_handles():
    pair = example()
    for entry in pair:
        entry["_section"] = ["Chapter", "Subchapter"]
    repeated = pair[0]["citations"][0]
    pair[1]["citations"].extend([deepcopy(repeated), {**repeated, "locator": {"page": 99}}])
    original = deepcopy(pair)
    packed = offer({"instruction": ""}, [pair] * 4, questions=True)
    for left, right in packed["possible_equivalents"]:
        assert left["section"] == pair[0]["_section"] and right["section"] == 1
        assert left["sentences"] == ["1 " + pair[0]["body_md"]]
        assert right["sentences"] == ["2 " + pair[1]["body_md"]]
        assert left["citations"] == [[1, repeated["quote"]]]
        assert right["citations"][1:] == [[3, 1, 0], [4, repeated["quote"], 0]]
    assert original == pair


@pytest.mark.parametrize("heading", ["El cas d’Efron", "L'exemple d’Efron", "El caso de Efron", "Efron",
                                     "The case of Efron", "Le cas d'Efron", "Un exemple d'Efron",
                                     "El cas Efron", "El caso Efron", "An example of Efron",
                                     "El ejemplo de las ediciones", "L’exemple de les edicions",
                                     "El ejemplo de una edición", "El ejemplo de las ediciones anteriores",
                                     "El ejemplo de 1970", "El ejemplo de la edición de 1970",
                                     "El caso de las ediciones de Efron", "L’exemple de l’edició de 1970",
                                     "El caso de las ediciones de Efron (1970)", "L’exemple d’Efron (1970)",
                                     "El caso de las ediciones anteriores a 1970",
                                     "El ejemplo de las ediciones de Efron y de las traducciones",
                                     "El caso - Efron", "L’exemple - Efron", "El caso - las ediciones de Efron",
                                     "El caso de las ediciones de Efron anteriores a 1970",
                                     "El caso de las ediciones españolas anteriores a 1970",
                                     "El ensayo anterior de Croce resulta útil por su enfoque teórico"])
def test_case_label_cannot_displace_a_supported_claim(heading):
    selection = quote_selection(request())
    answer = correction(selection)
    changed = answer["changes"]["note_2"]
    changed["title"] = heading
    restored = json.loads(selection.restore(json.dumps(answer)))
    replacement = restored["changes"][1]["replacement"]
    assert replacement["title"] == request()["notes"][1]["note"]["title"]
    assert replacement["body_md"] == changed["body"] and replacement["quotes"] == ["Material 1."]


@pytest.mark.parametrize("retain", [True, False])
@pytest.mark.parametrize("title", [
    "Els exemples permeten distingir una regla d’una excepció",
    "Els exemples de citació ajuden a identificar edicions",
    "Los ejemplos de citas sirven para identificar ediciones",
    "El cas d’Efron obliga a identificar l’edició estudiada",
    "El ejemplo de 1970 permite identificar el anexo",
    "L’exemple d’Efron (1970) ajuda a distingir dues edicions",
    "El caso de Efron (1970) aclara qué edición hay que citar",
    "Examples clarify the limits of a rule",
])
def test_the_examples_themselves_can_be_the_subject_of_a_supported_claim(title, retain):
    req = request()
    req["notes"][1]["note"]["title"] = title
    selection = quote_selection(req)
    answer = correction(selection)
    answer["changes"]["note_2"]["title"] = None if retain else title
    restored = json.loads(selection.restore(json.dumps(answer)))
    assert restored["changes"][1]["replacement"]["title"] == title


@pytest.mark.parametrize("body", [
    "El detalle bibliográfico no depende del uso de la fuente. Según Efron, solo la edición de 1970 incluye el anexo.",
    "Según Efron, solo la edición de 1970 incluye el anexo.",
    "Según Efron, solo la edición de 1970 incluye el anexo bibliográfico.",
    "Según Efron, solo la edición de 1970 incluye el anexo con el detalle bibliográfico.",
    "Según Efron, solo la edición de 1970 incluye el anexo. Este es el detalle bibliográfico.",
])
def test_listing_every_id_does_not_authorize_an_inversion_or_an_example_without_the_principle(body):
    proposal = dict(edit(), questions=["¿Cuánto detalle requiere la referencia?"])
    proposal["outputs"][0]["body_md"] = body
    pair = example()
    _, result = evaluate(pair, dict(summary="S", edits=[proposal]))
    assert result == pair


def checkpoint_case():
    notes = [note(i, f"Claim {(i-1)//2} governs the decision", "Evidence supports this particular decision.")
             for i in range(1, 5)]
    reviewed = [({"origin_id": "book"}, {"notes": notes})]
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(phase)
        answer = {"summary": "S", "combine": [1]}
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=100000, count_tokens=len)
    engine = SimpleNamespace(state={"units_prepared": True, "hierarchical_reading": 1}, reader=worker, review_claims=[], save=lambda: None)

    def run():
        synthesize(engine, worker, reviewer, "M", "N", [], reviewed=reviewed)
        return consolidate(notes, engine.state["unit_joins"], [])

    return engine.state, run, calls, reviewed


@pytest.mark.parametrize("damage", [[1, 0], [1, 1], [True, False], [-1, 0], [0, 2], [1], None])
def test_corrupt_pair_bindings_never_reassign_an_approval_or_repeat_a_request(damage):
    state, run, calls, _ = checkpoint_case()
    original = run()
    assert len(original) == 3 and run() == original
    saved = state["independent_synthesis"]
    if damage is None:
        del saved["positions"]
    else:
        saved["positions"] = damage
        saved["offered"] = len(damage)
    with pytest.raises(ValueError, match="cached editorial"):
        run()
    assert calls == ["source-synthesis"] and state["unit_joins"] == []


@pytest.mark.parametrize("hierarchical", [False, True])
def test_verified_prefix_from_before_selected_pairs_is_still_reused(hierarchical):
    state, run, calls, _ = checkpoint_case()
    state["hierarchical_reading"] = hierarchical
    # Saved by the prefix-based implementation at 2b70f651a for checkpoint_case().
    state["independent_synthesis"] = {"key": "d68c670b389940b0ad360e9a70aaf0ea2204bc0edd7936b5bda5687e1d4966f3",
                                      "answer": {"summary": "S", "combine": [1]}, "offered": 2}
    selected = run()
    assert not calls and len(selected) == 3
    assert {c["segment_id"] for c in selected[-1]["citations"]} == {"3", "4"}


@pytest.mark.parametrize("negative_example", [True, False])
def test_negation_in_example_does_not_authorize_negation_in_principle(negative_example):
    pair = example()
    case = "Según Efron, la edición de 1970 no incluye el anexo."
    pair[0] = note(1, pair[0]["title"], case)
    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    if not negative_example:
        case = "Según Efron, la edición de 1970 incluye también el anexo."
    change["outputs"][0]["body_md"] = "El detalle bibliográfico no depende del uso de la fuente. " + case
    assert evaluate(pair, dict(summary="S", edits=[change]))[1] == pair


@pytest.mark.parametrize("damage", ["key", "missing", "answer"])
def test_verify_integrity_before_looking_up_current_inputs(damage):
    state, run, calls, _ = checkpoint_case()
    run()
    saved = state["independent_synthesis"]
    if damage == "missing":
        del saved["key"]
    elif damage == "key":
        saved["key"] = "0" * 64
    else:
        saved["answer"]["summary"] = "Unverified"
    with pytest.raises(ValueError, match="cached editorial"):
        run()
    assert state["unit_joins"] == [] and calls == ["source-synthesis"]


def test_new_source_still_receives_a_new_decision():
    _, run, calls, material = checkpoint_case()
    run()
    for entry in material[0][1]["notes"]:
        entry["citations"][0]["locator"]["page"] += 1
    run()
    assert calls == ["source-synthesis", "source-synthesis"]


def test_new_heading_rule_does_not_reopen_previously_accepted_groups():
    from backend.tests.test_semantic_reading import response, setup

    def legacy(request):
        result = response(request)
        if request["phase"] == "interpret":
            result["passages"][0]["notes"][0]["title"] = "El cas d’Efron"
        return result

    reader, _, checkpoints = setup(count=2, generate=legacy)
    reader.run()
    resumed, calls, _ = setup(count=2, checkpoints=checkpoints, resume="new", generate=legacy)
    assert resumed.run()[0]["reviewed"]
    assert calls == []


@pytest.mark.parametrize("heading", ["El ejemplo de las ediciones", "El ejemplo de 1970",
                                     "El ejemplo de la edición de 1970", "El caso de las ediciones de Efron",
                                     "L’exemple de l’edició de 1970", "L’exemple d’Efron (1970)",
                                     "El caso de las ediciones de Efron (1970)",
                                     "El caso de las ediciones anteriores a 1970", "El caso - Efron",
                                     "L’exemple - Efron", "El caso - las ediciones de Efron",
                                     "El caso de las ediciones de Efron anteriores a 1970",
                                     "El caso de las ediciones españolas anteriores a 1970"])
def test_merged_title_must_express_the_principle_even_when_the_body_explains_it(heading):
    pair = example()
    proposal = dict(edit(), questions=["¿Cuánto detalle requiere la referencia?"])
    proposal["outputs"][0]["title"] = heading
    assert evaluate(pair, dict(summary="S", edits=[proposal]))[1] == pair


@pytest.mark.parametrize("raw_only", [False, True])
def test_existing_verified_join_survives_upgrade_without_another_request(monkeypatch, raw_only):
    from backend.domains.llm_wiki import reading_units
    from backend.tests.test_reading_units import BODY, CASE, RULE, TITLE, _audit, attach_reviewer, response, setup

    def legacy(request):
        result = response(request)
        if request["phase"] == "interpret":
            result["passages"][0]["notes"] = [
                dict(title=t, body_md=b, quotes=[b], properties={})
                for t, b in [("El detall bibliogràfic d’una font", RULE), ("Un exemple de detall bibliogràfic", CASE)]
            ]
        if request["phase"] == "verify":
            result["changes"] = [
                dict(note=1, replacement=dict(title=TITLE, body_md=BODY, quotes=[RULE, CASE], properties={})),
                dict(note=2, omit_reason="JOIN 1"),
            ]
        return result

    def run(saved=None):
        reader, calls, checkpoints = setup(count=1, generate=legacy if saved is None else response,
                                           checkpoints=saved, resume="" if saved is None else "new")
        attach_reviewer(reader, _audit)
        reader.language = "Catalan"
        reader.chunks[0]["segments"][0]["text"] = BODY
        reader.origins[0]["segments"][0]["text"] = BODY
        merged, = reader.run()[0]["notes"]
        assert merged["title"] == TITLE and {c["quote"] for c in merged["citations"]} == {RULE, CASE}
        return checkpoints, [c["phase"] for c in calls]

    # Recreate an older approval, when the group reviewer could still perform a validated JOIN.
    with monkeypatch.context() as previous:
        previous.setattr(reading_units, "check_units", lambda batch, notes: check_units(batch.for_replay(), notes))
        checkpoints, calls = run()
    assert calls.count("verify") == 1
    if raw_only:
        checkpoints["new", "semantic-state"]["reviewed_groups"].clear()
    assert "verify" not in run(checkpoints)[1]


@pytest.mark.parametrize("reversed_claims", [
    "El detalle bibliográfico no depende del uso de la edición y de su anexo. Hace falta enumerar todas las ediciones.",
    "El detalle bibliográfico no depende del uso de la fuente. Hace falta enumerar todas sus ediciones.",
    "El detalle bibliográfico no depende del uso de la edición y del anexo, y hace falta enumerar todas las ediciones.",
])
def test_one_negative_qualification_cannot_reverse_a_positive_rule_in_the_same_draft(reversed_claims):
    pair = example()
    pair[1] = note(52, pair[1]["title"], "El detalle bibliográfico depende del uso de la edición y de su anexo. "
                                          "No hace falta enumerar todas las ediciones.")
    proposal = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    output = proposal["outputs"][0]
    case = " Según Efron, solo la edición de 1970 incluye el anexo."
    output.update(sentences=[1, 2, 3], body_md=reversed_claims + case)
    assert evaluate(pair, dict(summary="S", edits=[proposal]))[1] == pair
    output["body_md"] = ("El detalle bibliográfico depende del uso de la edición y del anexo. "
                         "No hace falta enumerar todas las ediciones." + case)
    merged, = evaluate(pair, dict(summary="S", edits=[proposal]))[1]
    assert merged["body_md"] == output["body_md"]


@pytest.mark.parametrize("title,claim", [
    ("El cas d’Efron mostra per què cal identificar l’edició estudiada", "mostra per què cal identificar l’edició estudiada"),
    ("Una edició anterior pot documentar els canvis en l’obra d’Efron", "pot documentar els canvis en l’obra d’Efron"),
])
def test_review_justifies_a_specific_title_in_its_own_slot_including_classification_repair(title, claim):
    req = request()
    body = "Identificar l’edició estudiada permet documentar els canvis en l’obra d’Efron."
    req["notes"][1]["primary"]["text"] = body
    req["notes"][1]["note"]["quotes"] = [body]
    selection = quote_selection(req)
    changes = correction(selection)
    changed = changes["changes"]["note_2"]
    proof = dict(text=title, claim=claim, why="El canvi identifica què aporta comparar les edicions d’Efron.",
                 cite=changed["own"][0])
    changed.update(title=proof, body=body)
    encoded = json.dumps(changes)
    amended = selection.review_repair(encoded, ValueError("Check another change"))
    correction_patch = dict(changes, changes={key: None for key in changes["changes"]})
    decoded = json.loads(selection.restore(amended.restore(json.dumps(correction_patch))))
    replacement = decoded["changes"][1]["replacement"]
    assert replacement["title"] == title and replacement["quotes"] == [body]
    assert proof["why"] not in json.dumps(replacement, ensure_ascii=False)
    for bad in (dict(why=""), dict(why=" "), dict(why=title), dict(claim=""), dict(cite=0),
                dict(cite=selection.primary_ids[0][0]),
                dict(claim="pot afirmar qualsevol cosa"), dict(claim="d’Efron")):
        changed["title"] = {**proof, **bad}
        restored = json.loads(selection.restore(json.dumps(changes)))["changes"][1]["replacement"]
        assert restored["title"] == req["notes"][1]["note"]["title"] and restored["body_md"] == body
    changed["title"] = proof
    changed["properties"]["property_1"] = ["B1"]
    repair = category_repair(json.dumps(changes), selection.schema, selection.categories, selection.review_titles)
    assert json.loads(repair.input)["fields"]["field_1"]["title"] == title
    repaired = selection.restore(repair.restore(json.dumps({"field_1": ["A1"]})))
    assert json.loads(repaired)["changes"][1]["replacement"] == replacement


def test_synthesis_requires_a_bound_title_reason_without_charging_another_review():
    pair = example()
    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    output = change["outputs"][0]
    proof = dict(text="El caso de Efron muestra por qué identificar la edición estudiada",
                 claim="muestra por qué identificar la edición estudiada",
                 why="La edición de Efron determina si el anexo está presente.", cite=1)
    for unsafe in (proof["text"], dict(proof, cite=3), dict(proof, why="OK"),
                   dict(proof, text="El caso de las ediciones de Efron", claim="de las ediciones de Efron")):
        output["title"] = unsafe
        assert evaluate(pair, dict(summary="S", edits=[change]))[1] == pair
    output["title"] = proof
    merged, = evaluate(pair, dict(summary="S", edits=[change]))[1]
    assert merged["title"] == proof["text"] and output["title"] == proof
    assert merged["citations"] == pair[0]["citations"] + pair[1]["citations"]

def test_compact_reviewer_accepts_the_same_classification_reason_under_both_names():
    from backend.services.agent_execution import _validate_output

    req = request(15)
    selection = quote_selection(req)
    original = correction(selection)
    answer = deepcopy(original)
    answer["changes"]["note_4"]["classification_reason"] = answer["changes"]["note_4"]["why"]
    # Reproduction: the unmodified strict transport rejects the extra key.
    with pytest.raises(ValueError, match="classification_reason"):
        validate_schema(answer, selection.schema)

    raw = json.dumps(answer)
    assert json.loads(_validate_output(raw, selection.schema)) == original
    assert selection.restore(raw) == selection.restore(json.dumps(original))
    canonical = json.loads(selection.restore(raw))
    validate_schema(canonical, req["output_schema"])
    assert canonical["changes"][3]["replacement"]["quotes"] == ["Material 3."]


@pytest.mark.parametrize("kind", ["conflicting_reason", "conflicting_quote", "extra", "foreign_label", "invalid_quote"])
def test_compact_reviewer_still_rejects_conflicting_or_ungrounded_changes(kind):
    from backend.services.agent_execution import _validate_output

    selection = quote_selection(request())
    answer = correction(selection)
    row = answer["changes"]["note_1"]
    row["classification_reason"] = row["why"]
    if kind == "conflicting_reason":
        row["classification_reason"] = "Different rationale"
    elif kind == "conflicting_quote":
        row["primary_quote_ids"] = [selection.primary_ids[1][0]]
    elif kind == "extra":
        row["unrecognized"] = "Do not swallow this"
    elif kind == "foreign_label":
        row["properties"]["property_1"] = ["B1"]
    else:
        row["own"] = [selection.primary_ids[1][0]]
    raw = json.dumps(answer)
    from jsonschema import ValidationError

    with pytest.raises(ValidationError):
        _validate_output(raw, selection.schema)
    with pytest.raises(ValueError):
        selection.restore(raw)


def test_compact_reviewer_accepts_an_unambiguous_long_name_only_if_its_alias_is_allowed():
    from backend.services.agent_execution import _validate_output

    selection = quote_selection(request())
    answer = correction(selection)
    answer["changes"]["note_1"]["classification_reason"] = answer["changes"]["note_1"].pop("why")
    canonical = json.loads(selection.restore(_validate_output(json.dumps(answer), selection.schema)))
    assert canonical["changes"][0]["replacement"]["classification_reason"] == "Evidence supports it."

    # The format adapter must not affect unrelated skill schemas with a changes object.
    schema = {"type": "object", "$defs": {}, "properties": {"changes": {"type": "object"}}}
    assert json.loads(_validate_output(json.dumps(answer), schema)) == answer


@pytest.mark.parametrize("inner", [9, 8, "9", 9.0, True, None])
def test_review_transport_only_removes_exact_integer_identity_of_its_outer_slot(inner):
    from backend.services.agent_execution import _validate_output
    from jsonschema import ValidationError

    req = request(14)
    req["instruction"] = (
        "Return only changed notes with their one-based position; unchanged notes are retained by the application.")
    selection = quote_selection(req)
    instruction = json.loads(selection.input)["instruction"]
    assert "one-based position" not in instruction
    assert "Never put a note or position property inside a slot" in instruction
    original = correction(selection)
    answer = deepcopy(original)
    answer["changes"]["note_9"]["note"] = inner
    raw = json.dumps(answer)
    if type(inner) is int and inner == 9:
        assert json.loads(_validate_output(raw, selection.schema)) == original
        assert selection.restore(raw) == selection.restore(json.dumps(original))
    else:
        with pytest.raises(ValidationError):
            _validate_output(raw, selection.schema)
        with pytest.raises(ValueError):
            selection.restore(raw)


def test_wrong_slot_identity_or_foreign_quote_only_reopens_the_bad_slots():
    from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
    from backend.domains.llm_wiki.review_prefix import MalformedReview
    from backend.tests.test_semantic_review_parallel import prepared
    from backend.tests.test_semantic_reading import response, setup

    def generate(req):
        if req["phase"] != "verify":
            return response(req)
        selection = quote_selection(req)
        assert selection is not None
        changes = {name: None for name in selection.schema["properties"]["changes"]["required"]}
        compact = len(selection.review_titles) >= 3
        body, own, also = ("body", "own", "also") if compact else ("body_md", "primary_quote_ids", "context_quote_ids")
        def correction_at(index, quotes):
            draft = req["notes"][index]["note"]
            return {"title": None if selection.review_titles else draft["title"], body: draft["body_md"],
                    "properties": {}, own: quotes, also: []}
        changes["note_1"] = correction_at(0, selection.primary_ids[0])
        changes["note_2"] = {**correction_at(1, selection.primary_ids[1]), "note": 1}
        changes["note_4"] = correction_at(3, selection.primary_ids[0])
        answer = {"assessment": "Read the originals", "warnings": [], "unresolved_issues": [],
                  "source_limitations": [], "evidence_requests": [], "changes": changes}
        raise MalformedReview("Invalid review slots", selection, (json.dumps(answer),))

    engine, gm, nm, _, checkpoints = prepared(generate, count=4, size=4)
    with pytest.raises(PendingPassagesRemaining) as exc:
        engine.review(gm, nm)
    assert exc.value.count == 2
    state = checkpoints["new", "semantic-state"]
    assert state["reviewed_ranges"] == {"0": 1, "2": 1}
    assert sorted(group["offset"] for group in state["pending_review_groups"].values()) == [1, 3]


    assert any(group["changes"] and group["changes"][0]["replacement"]["quotes"]
               for group in state["reviewed_groups"].values())
    resumed, calls, _ = setup(count=4, checkpoints=checkpoints, resume="new")
    result, _ = resumed.run()
    assert len(result["notes"]) == 4
    assert [len(req["notes"]) for req in calls if req["phase"] == "verify"] == [1, 1]


def test_transport_recovery_does_not_ignore_group_level_evidence_requests():
    from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
    from backend.domains.llm_wiki.review_prefix import MalformedReview
    from backend.tests.test_semantic_review_parallel import prepared
    from backend.tests.test_semantic_reading import response

    def generate(req):
        if req["phase"] != "verify":
            return response(req)
        selection = quote_selection(req)
        assert selection is not None
        changes = {name: None for name in selection.schema["properties"]["changes"]["required"]}
        changes["note_2"] = {"note": 1}
        answer = {"assessment": "Context is missing", "warnings": [], "unresolved_issues": [],
                  "source_limitations": [], "evidence_requests": [{"query": "More evidence", "pages": []}],
                  "changes": changes}
        raise MalformedReview("Invalid review slot", selection, (json.dumps(answer),))

    engine, gm, nm, _, checkpoints = prepared(generate, count=3, size=3)
    with pytest.raises(PendingPassagesRemaining) as exc:
        engine.review(gm, nm)
    assert exc.value.count == 3
    assert not checkpoints["new", "semantic-state"].get("reviewed_ranges")
