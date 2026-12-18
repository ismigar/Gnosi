"""Document-level triage is source-bound, explicit and resumable."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

from backend.domains.llm_wiki.cross_fragment_units import consolidate, offer, proposals, review_decisions
from backend.domains.llm_wiki.document_editorial import exact_redundancy
from backend.domains.llm_wiki.review_synthesis import _remaining_editorial
from backend.services.reading_budget import ReadingBudgetError


def _note(page, title, body, quote, section):
    chunk = {"id": f"chunk-{page}", "origin_id": "book",
             "segments": [{"id": str(page), "locator": {"page": page, "section": section}}]}
    note = {"origin_id": "book", "source_segment_id": str(page), "title": title, "body_md": body,
            "dimensions": {}, "managed_key": f"note-{page}", "source_document_key": "edition",
            "citations": [{"segment_id": str(page), "origin_id": "book", "snapshot_id": "snapshot",
                           "quote": quote, "locator": {"page": page, "paragraph": 1}}]}
    return chunk, {"notes": [note]}


def _index():
    return [
        _note(13, "Los índices orientan la navegación y muestran la estructura conceptual",
              "El índice permite localizar fichas clave y muestra una visión panorámica de la estructura conceptual.",
              "El índice orienta la navegación y refleja la estructura conceptual.", "Organización"),
        _note(29, "Un índice ofrece una visión panorámica para navegar por la estructura conceptual",
              "La visión panorámica de la estructura conceptual que muestra el índice permite localizar fichas clave.",
              "Los índices orientan dentro de la estructura conceptual.", "Índices"),
        _note(30, "Un mapa jerárquico sirve para mostrar niveles de subdivisión",
              "Se puede elegir un mapa libre cuando interesan las conexiones transversales.",
              "Un mapa puede ser jerárquico o libre.", "Formatos"),
    ]


def _rewrite(pair, number=1):
    return {"pair": number, "action": "same_claim", "reason": "Ambos pasajes explican la misma orientación.",
            "questions": ["¿Para qué sirve un índice?"],
            "outputs": [{"title": pair[0]["title"],
                         "body_md": "El índice muestra la estructura conceptual y ofrece una visión panorámica "
                                    "para localizar fichas clave.",
                         "sentences": [1, 2], "citations": [1, 2]}]}


def test_cross_section_restatement_needs_an_explicit_editorial_disposition_and_all_citations():
    reviewed = _index()
    notes = [p["notes"][0] for _, p in reviewed]
    pairs = proposals(reviewed, [], document_editorial=True)
    assert [n["source_segment_id"] for n in pairs[0]] == ["13", "29"]
    payload = offer({"instruction": ""}, pairs, questions=True)
    assert "editorial_choices" in payload["output_schema"]["properties"]
    assert "do not replace them with a generic statement" in payload["instruction"]
    edit = _rewrite(pairs[0])
    assert not review_decisions(pairs, {"edits": [edit]}, "es")
    assert not review_decisions(pairs, {"edits": [edit], "editorial_choices": [
        {"pair": 1, "disposition": "independent"}]}, "es")
    answer = {"edits": [edit], "editorial_choices": [{"pair": 1, "disposition": "redundant"}]}
    decisions = review_decisions(pairs, answer, "es")
    assert len(decisions) == 1
    merged, format_choice = consolidate(notes, decisions, [])
    assert [c["locator"]["page"] for c in merged["citations"]] == [13, 29]
    assert format_choice["source_segment_id"] == "30"
    bad = deepcopy(answer)
    bad["edits"][0]["outputs"][0]["citations"] = [1]
    assert not review_decisions(pairs, bad, "es")


def test_offline_exact_fold_keeps_all_locator_evidence_and_respects_distinct_notes():
    reviewed = _index()
    left, right, independent = [p["notes"][0] for _, p in reviewed]
    copy = {**right, "title": left["title"], "body_md": left["body_md"]}
    originals = [left, copy, independent]
    before = deepcopy(originals)
    result, count = exact_redundancy(originals)
    assert count == 1 and len(result) == 2 and originals == before
    assert {q["locator"]["page"] for q in result[0]["citations"]} == {13, 29}
    assert exact_redundancy([left, {**copy, "review_status": "pending"}])[1] == 0
    assert exact_redundancy([left, {**copy, "body_md": "Solo si se cumple esa condición."}])[1] == 0
    assert exact_redundancy([left, {**copy, "source_document_key": "other edition"}])[1] == 0
    assert exact_redundancy([left, {**copy, "dimensions": {"type": "another claim"}}])[1] == 0


def test_unoffered_editorial_candidates_are_checkpointed_without_rereading(monkeypatch):
    pairs = proposals(_index(), [], document_editorial=True)
    requests = {}

    def ask(key, phase, payload, validate, schema, **options):
        assert phase == "source-synthesis" and "primary_passages" not in payload
        if key not in requests:
            requests[key] = {"summary": "Contraste", "edits": [_rewrite(pairs[0])],
                             "editorial_choices": [{"pair": 1, "disposition": "support"}]}
        answer = requests[key]
        validate(answer)
        return answer

    worker = SimpleNamespace(ask=ask, job_id="id", title="Book", language="es", models=[])
    reviewer = SimpleNamespace(identity="reviewer", input_budget=120000, count_tokens=len)
    engine = SimpleNamespace(reader=SimpleNamespace(warnings=[], models=[]))
    monkeypatch.setattr("backend.domains.llm_wiki.review_synthesis.fits_review", lambda *_args: True)
    first = _remaining_editorial(engine, worker, reviewer, pairs, [])
    assert first and first == _remaining_editorial(engine, worker, reviewer, pairs, [])
    assert len(requests) == 1
    unused = Mock(side_effect=ReadingBudgetError("reading_budget_exhausted"))
    worker.ask = unused
    assert _remaining_editorial(engine, worker, reviewer, pairs, [0]) == []
    unused.assert_not_called()
    assert _remaining_editorial(engine, worker, reviewer, pairs, []) == []
    assert len(engine.reader.warnings) == 1 and "were kept" in engine.reader.warnings[0]
