"""Uncertain editorial changes must not delete, certify or repurchase a note."""
from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import writing
from backend.domains.llm_wiki.cross_fragment_units import consolidate
from backend.domains.llm_wiki.editorial_pending import pending
from backend.domains.llm_wiki.review_claims import request_claims
from backend.domains.llm_wiki.review_synthesis import synthesize
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.tests.test_autonomous_editorial_review import correction, request
from backend.tests.test_editorial_rewrites import edit, example
from backend.tests.test_llm_wiki_writing_open_metadata_contract import _dependencies
from backend.tests.test_semantic_reading import response, setup


def _uncertain(request, pointer):
    answer = response(request)
    if request["phase"] == "verify":
        answer["changes"] = [
            dict(note=1, replacement=dict(request["notes"][0]["note"], title="A speculative change", body_md=pointer)),
            dict(note=2, replacement=dict(request["notes"][1]["note"], body_md="Experience contradicts innate knowledge.")),
        ]
    return answer


@pytest.mark.parametrize("pointer", ["Las excepciones están en la sección siguiente.",
                                     "The exceptions will be explained in the next section.",
                                     "The following section will explain in detail the exceptions.",
                                     "The next section will discuss in detail when to omit the date.",
                                     "Les exceptions seront expliquées dans la section suivante.",
                                     "Les exceptions seront expliquées plus en détail dans la section suivante."])
def test_unresolved_pointer_keeps_one_draft_and_writes_its_notice_without_retry(tmp_path, pointer):
    reader, calls, checkpoints = setup(count=3, generate=lambda req: _uncertain(req, pointer))
    plan, _ = reader.run()
    assert [c["phase"] for c in calls].count("verify") == 1
    state = checkpoints["new", "semantic-state"]
    assert state["completed"] and not state.get("pending_review_groups")
    first, second, third = plan["notes"]
    original = state["plans"][str(reader.chunks[0]["id"])]["notes"][0]
    assert pending(first) and all(first[k] == v for k, v in original.items())
    assert second["body_md"] == "Experience contradicts innate knowledge."
    assert not pending(second) and not pending(third)
    replay, calls, _ = setup(count=3, checkpoints=checkpoints, resume="new", generate=lambda _: pytest.fail("retry"))
    assert replay.run()[0] == plan and not calls

    for i, n in enumerate(plan["notes"]):
        n["managed_key"] = str(i + 1)
    pages = []
    deps = replace(_dependencies(tmp_path), save_page_md=lambda path, meta, body: pages.append((meta, body)))
    warnings = writing.editorial_warnings(plan["notes"], "Catalan")
    assert len(warnings) == 1 and first["title"] in warnings[0]
    saved = writing.apply_plan(plan, "source", "Book", "brain", dependencies=deps)
    assert saved["pending_review_titles"] == [original["title"]] and len(pages) == 3
    assert [meta["llm_wiki_review_status"] for meta, _ in pages] == ["pending", "validated", "validated"]
    meta, text = pages[0]
    assert "Pendent de revisió" in text and original["body_md"] in text
    assert meta["llm_wiki_review_reason"] in text and "passatge" in text
    assert "Pendent de revisió" not in pages[1][1]


def test_title_decline_is_application_owned_and_differs_from_intentional_retention():
    req = request()
    req["instruction"] = "Review."
    request_claims(req, req["output_schema"])
    selection = quote_selection(req)
    assert "_declined_title" not in json.dumps(selection.schema)
    raw = correction(selection)
    raw["changes"]["note_1"]["title"] = "El ejemplo de Efron"
    first, second, _ = json.loads(selection.restore(json.dumps(raw)))["changes"]
    assert first["replacement"]["_declined_title"] is True
    assert first["replacement"]["title"] == req["notes"][0]["note"]["title"]
    assert "_declined_title" not in second["replacement"]
    raw["changes"]["note_1"]["_declined_title"] = True
    with pytest.raises(ValueError):
        selection.restore(json.dumps(raw))


def test_legacy_paid_verify_survives_interruption_before_group_storage(monkeypatch):
    from backend.domains.llm_wiki import semantic_review_execution as execution
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

    reader, calls, checkpoints = setup(count=3)
    engine = SemanticReader(reader)
    engine.state.pop("review_pair_hints")

    def interrupt(*args):
        raise RuntimeError("Simulated interruption after receipt")

    with monkeypatch.context() as patch:
        patch.setattr(execution, "store_result", interrupt)
        with pytest.raises(RuntimeError, match="after receipt"):
            engine.run()
    request, = [c for c in calls if c["phase"] == "verify"]
    assert "_declined_title" not in json.dumps(request) and not request.get("standalone_review")
    resumed, calls, _ = setup(count=3, checkpoints=deepcopy(checkpoints), resume="new",
                              generate=lambda _: pytest.fail("repurchased a stored answer"))
    assert len(resumed.run()[0]["notes"]) == 3 and not calls


@pytest.mark.parametrize("label,support,expected", [
    ("Classical authors", "The collection indicates a scholarly tendency.", True),
    ("Classical authors", "This collection documents classical authors.", False),
    ("Art", "This article addresses a scholarly tendency.", True),
    ("IA", "This collection contains material on machine learning.", True),
    ("PDF", "The source identifies itself as a PDF.", False),
])
def test_extra_tag_requires_support_and_keeps_original_evidence(label, support, expected):
    from backend.domains.llm_wiki.editorial_pending import retain_originals

    original = dict(title="Collections can signal a scholarly tendency", body_md="A collection can indicate a school.",
                    dimensions={"tags": ["Method"]}, citations=[{"quote": "The collection is optional."}])
    proposed = dict(original, dimensions={"tags": ["Method", label]}, classification_reason=support,
                    body_md="A collection is optional when identifying a book.")
    batch = SimpleNamespace(payload={"standalone_review": True}, entries=[{}], targets=[(0, 0, original)])
    dims = [{"field_id": "tags", "type": "multi_select"}]
    notes = [proposed]
    retain_originals(batch, {}, notes, dims)
    assert pending(notes[0]) is expected
    kept = original if expected else proposed
    assert all(notes[0][k] == v for k, v in kept.items())
    # A proposal which fixed a required evidence defect cannot be rolled back to the defective draft.
    batch.entries[0]["validation_issues"] = ["A source locator needed correction"]
    notes = [proposed]
    retain_originals(batch, {}, notes, dims)
    assert notes[0]["body_md"] == proposed["body_md"]


@pytest.mark.parametrize("heading,claim", [
    ("En el ejemplo de Efron, el detalle bibliográfico", "detalle bibliográfico"),
    ("El ejemplo de Efron y el detalle bibliográfico", "detalle bibliográfico"),
    ("El ejemplo de Efron y su detalle bibliográfico", "y su detalle bibliográfico"),
    ("El ejemplo de Efron sobre el detalle bibliográfico", "sobre el detalle bibliográfico"),
    ("El ejemplo de Efron con mayor detalle bibliográfico", "detalle bibliográfico"),
    ("El ejemplo de Efron sobre el necesario detalle bibliográfico", "detalle bibliográfico"),
    ("El ejemplo de Efron sobre el necesario detalle bibliográfico", "necesario detalle bibliográfico"),
    ("El ejemplo de Efron con mayor detalle bibliográfico que exige la edición",
     "detalle bibliográfico que exige la edición"),
    ("El ejemplo de Efron según la edición de 1970", "según la edición de 1970"),
    ("El ejemplo de Efron según el detalle bibliográfico", "según el detalle bibliográfico"),
    ("El ejemplo de Efron ante la edición de 1970", "ante la edición de 1970"),
])
def test_uncertain_synthesis_keeps_both_originals_through_receipt_replay(heading, claim):
    change = dict(edit(), questions=["¿Qué determina el detalle bibliográfico?"])
    change["outputs"][0]["title"] = dict(text=heading, claim=claim, cite=2,
                                         why="La cita ilustra cómo varía el detalle bibliográfico según la edición.")
    calls = []

    def ask(key, phase, payload, validate, schema, **kwargs):
        calls.append(phase)
        answer = {"summary": "Resumen", "edits": [change]}
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=[], models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=50000, count_tokens=len)
    state = {"units_prepared": True, "hierarchical_reading": 1, "review_pair_hints": {}}
    engine = SimpleNamespace(state=state, reader=worker, review_claims=[], save=lambda: None)
    originals = example()
    snapshot = deepcopy(originals)
    for _ in range(2):
        synthesize(engine, worker, reviewer, "M", "N", [], reviewed=[({"origin_id": "book"}, {"notes": originals})])
        notes = consolidate(originals, state["unit_joins"], [])
        assert len(notes) == 2 and all(pending(n) for n in notes)
        assert all(n[k] == v for n, old in zip(notes, snapshot, strict=True) for k, v in old.items() if k != "position")
        assert originals == snapshot
    assert calls == ["source-synthesis"]
