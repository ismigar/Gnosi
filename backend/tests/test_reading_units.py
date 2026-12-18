"""One self-contained answer with every original, or distinct independently applicable ideas."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.reading_units import candidates, check_units, isolation_issues, prepare_units
from backend.domains.llm_wiki.review_categories import category_repair
from backend.domains.llm_wiki.review_selection import selected_passages
from backend.domains.llm_wiki.semantic_contracts import fields, review_schema
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_resource_reading_improvements import _audit
from backend.tests.test_semantic_reading import response, setup

TITLE = "La funció de la font determina el detall bibliogràfic necessari"
RULE = "El detall bibliogràfic depèn de la funció de la font en la recerca."
CASE = "Per exemple, estudiar les edicions d’una obra exigeix identificar cada edició utilitzada."
BODY = RULE + " " + CASE + " Les diferències entre edicions són precisament les dades que cal poder comparar."


def example():
    draft = [{"title": "El detall bibliogràfic d’una font", "body_md": RULE},
             {"title": "Un exemple de detall bibliogràfic", "body_md": CASE}]
    targets = [(0, i, {**note, "citations": [{"segment_id": str(i), "quote": note["body_md"]}]},
                {"locator": {"section": "Fonts"}}, []) for i, note in enumerate(draft)]
    pairs = candidates([{"note": n} for n in draft], targets)
    return SimpleNamespace(payload={"autonomous_units": True, "unit_candidates": pairs}, targets=targets)


def test_same_claim_and_example_require_a_rewritten_explanation_and_both_originals():
    batch = example()
    merged = {"title": TITLE, "body_md": BODY, "citations": [t[2]["citations"][0] for t in batch.targets]}
    answer = [merged, {"_review_omission": "JOIN 1"}]
    check_units(batch, answer)
    for bad in ({"title": "Exemple"}, {"body_md": RULE}, {"body_md": RULE + " "}, {"citations": merged["citations"][:1]}):
        with pytest.raises(ValueError):
            check_units(batch, [{**merged, **bad}, answer[1]])
    with pytest.raises(ValueError):
        check_units(batch, [merged, {"_review_omission": "JOIN 2"}])
    with pytest.raises(ValueError):
        check_units(batch, [merged, {"_review_omission": "Consolidated: " + TITLE}])
    with pytest.raises(ValueError):
        check_units(batch, [{**merged, "body_md": "La funció de cada font en la recerca determina el detall bibliogràfic necessari."}, answer[1]])
    with pytest.raises(ValueError):
        check_units(batch, [merged, {"_review_omission": "L’exemple ja s’ha inclòs a la nota 1."}])
    with pytest.raises(ValueError):
        check_units(batch, [merged, {"_review_omission": "EXCLUDE: L’exemple ja s’ha inclòs a la nota 1."}])
    assert isolation_issues({"title": TITLE, "body_md": "Com hem vist abans, això és important."})


def test_independent_index_criteria_and_different_sections_stay_separate():
    batch = example()
    entries = [{"note": {"title": "L’índex ha de reproduir els títols del text", "body_md": "Comprova la correspondència."}},
               {"note": {"title": "L’alineació revela la jerarquia de l’índex", "body_md": "Sagna els subapartats."}}]
    assert not candidates(entries, batch.targets)
    batch.targets[1][3]["locator"]["section"] = "Una altra obra"
    assert not candidates([{"note": t[2]} for t in batch.targets], batch.targets)


def test_review_only_transports_scoped_category_keys_and_repairs_only_bad_field():
    dims = [{"name": "Àrea", "type": "relation", "field_id": "area", "allowed_labels": ["Escriptura", "Llengua"]}]
    note = {"title": TITLE, "body_md": BODY, "properties": {"property_1": ["Escriptura"]}, "quotes": [RULE]}
    request = {"reading_engine": "semantic", "phase": "verify", "output_schema": review_schema(1, dims),
               "properties": fields(dims), "notes": [{"note": note, "primary": {"text": RULE}, "support": []}]}
    original = deepcopy(request)
    selection = quote_selection(request)
    wire = json.loads(selection.input)
    assert wire["notes"][0]["note"]["properties"]["property_1"] == ["property_1_1"]
    replacement = {"title": TITLE, "body_md": BODY, "primary_quote_ids": [1], "context_quote_ids": [],
                   "properties": {"property_1": ["Escritura"]}}
    answer = {"assessment": "Comprovat", "warnings": [], "changes": {"note_1": replacement}}
    raw = json.dumps(answer)
    with pytest.raises(ValueError):
        selection.restore(raw)
    repair = category_repair(raw, selection.schema, selection.categories)
    assert "source_quotes" not in repair.input
    fixed = repair.restore(json.dumps({"field_1": ["property_1_1"]}))
    result = json.loads(selection.restore(fixed))["changes"][0]["replacement"]
    assert result["properties"] == note["properties"] and result["body_md"] == BODY and result["quotes"] == [RULE]
    assert request == original
    replacement["primary_quote_ids"] = [999]
    assert not category_repair(json.dumps(answer), selection.schema, selection.categories)


def test_unsubstantiated_absorption_escalates_and_exact_repetitions_are_removed_before_review(monkeypatch):
    reader, _, _ = setup(count=2)
    a, b = reader.chunks
    first, second = a["segments"][0], b["segments"][0]
    draft = {"source_segment_id": first["id"], "body_md": RULE, "citations": [{"segment_id": first["id"]}]}
    state = {"autonomous_units": 1, "plans": {
        a["id"]: {"notes": [draft, deepcopy(draft)], "coverage": []},
        b["id"]: {"notes": [], "coverage": [{"segment_id": second["id"], "reason": "Covered by passage_1"}]}}}
    prepare_units(state, reader.chunks)
    monkeypatch.setattr("backend.domains.llm_wiki.review_selection.sample_passages", lambda *a, **k: set())
    assert selected_passages(reader.chunks, state) == {second["id"]}
    assert state["plans"][a["id"]]["notes"] == [draft]


def test_balanced_reading_consolidates_a_principle_and_its_example_before_review():
    def generate(req):
        value = response(req)
        if req["phase"] == "interpret":
            first, second = value["passages"]
            first["notes"] = [{"title": TITLE, "body_md": BODY, "quotes": [RULE, CASE], "properties": {}}]
            second.update(notes=[], reason="Covered by passage_1")
        return value
    reader, calls, _ = setup(count=2, generate=generate)
    reader.language = "ca"
    attach_reviewer(reader, _audit)
    for i, text in enumerate([RULE, CASE]):
        reader.chunks[i]["segments"][0]["text"] = text
        reader.origins[0]["segments"][i]["text"] = text
    engine = SemanticReader(reader)
    result, _ = engine.run()
    assert engine.state["unit_audits"] == []
    assert len(result["notes"]) == 1 and len(result["coverage"]) == 2
    assert {q["quote"] for q in result["notes"][0]["citations"]} == {RULE, CASE}
    assert [len(c["notes"]) for c in calls if c["phase"] == "verify"] == [1]


def test_interrupted_pair_never_commits_just_the_rewritten_half():
    from backend.domains.llm_wiki.review_prefix import InterruptedReview, recover_review
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch
    from backend.domains.llm_wiki.semantic_context import source_view
    reader, _, _ = setup(count=2)
    entries, targets = [], []
    for i, chunk in enumerate(reader.chunks):
        source = chunk["segments"][0]
        note = {"title": TITLE, "body_md": RULE, "quotes": [source["text"]], "properties": {}}
        entries.append({"note": note, "primary": source_view(source), "support": []})
        targets.append((0, i, note, source, [source]))
    schema = review_schema(2, [], require_resolution=True, allow_requests=True)
    selection = quote_selection({"phase": "verify", "reading_engine": "semantic",
                                 "notes": entries, "output_schema": schema})
    merged = {"title": TITLE, "body_md": BODY, "properties": {},
              "primary_quote_ids": selection.primary_ids[0], "context_quote_ids": selection.primary_ids[1]}
    error = InterruptedReview(json.dumps({"assessment": "Checked", "warnings": [], "unresolved_issues": [],
        "source_limitations": [], "evidence_requests": [], "changes": {"note_1": merged, "note_2": {"omit_reason": "JOIN 1"}}})[:-4])
    error.selection = selection
    batch = ReviewBatch(0, entries, targets, [], {"unit_candidates": [[1, 2]]}, schema, "pair", False)
    recover_review(error, batch, reader)
    assert error.recovered is None


def test_repeated_heading_paths_are_losslessly_shared_and_keep_exact_quote_locations():
    from backend.domains.llm_wiki.semantic_quote_contracts import share_review_sections
    path = [{"title": "Long heading " * 18, "identity": "a"}]
    original = [{"location": {"page": i, "section_path": path}, "quotes": [{"quote_id": i, "text": str(i)}]}
                for i in range(1, 5)]
    payload = {"source_quotes": deepcopy(original), "instruction": "Review."}
    before = len(json.dumps(payload))
    share_review_sections(payload)
    assert len(json.dumps(payload)) < before
    for source in payload["source_quotes"]:
        location = source["location"]
        location["section_path"] = payload["section_paths"][location.pop("section_path_ref")]
    assert payload["source_quotes"] == original
