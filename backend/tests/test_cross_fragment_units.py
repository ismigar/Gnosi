from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings
from backend.domains.llm_wiki.cross_fragment_units import consolidate
from backend.domains.llm_wiki.review_synthesis import synthesize
from backend.domains.llm_wiki.semantic_contracts import review_schema
from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch
from backend.domains.llm_wiki.semantic_review_findings import include_prior_findings, isolate_findings, pending_windows


def test_scope_and_proofs_survive_a_split():
    messages = ["note_2: verify attribution", "note_2: check original"]
    item = dict(offset=12, size=5, prior_findings=messages, prior_finding_offsets={m: [13] for m in messages})
    assert pending_windows(item) == {12: 1, 13: 1, 14: 3}
    for ambiguous in ["note_2: compares note_1", "whole group", "note_1: mismatch"]:
        assert pending_windows(dict(item, prior_findings=[ambiguous], prior_finding_offsets={ambiguous: [13]})) == {12: 5}
    target = (0, 0, {}, {}, [])
    def batch(start, size):
        return include_prior_findings(ReviewBatch(start, [{}] * size, [target] * size, [], {"instruction": ""},
            review_schema(size, [], require_resolution=True, allow_requests=True), "key", False), {"parent": item})
    assert "prior_findings" not in batch(14, 3).payload
    assert list(batch(13, 1).payload["prior_findings"].values()) == [
        {"notes": [1], "finding": m.replace("note_2", "note_1")} for m in messages]
    answer = dict(assessment="Checked", changes=[], warnings=[], unresolved_issues=[], resolution_proofs=None)
    checked = []
    def check(value, child, reader):
        assert "resolution_proofs" not in value and "prior_findings" not in child.payload
        checked.append(child.offset)
    def split(value):
        return isolate_findings(value, batch(12, 5), SimpleNamespace(dimensions=[]), check, UnresolvedPriorFindings("missing"))
    assert split(dict(answer, evidence_requests=[{}])) is None
    assert split(dict(answer, warnings=["whole group"])) is None
    assert not checked
    partial = split(answer)
    assert checked == [12, 14, 15, 16]
    assert partial.objections == {1: messages}


def test_only_confirmed_pairs_fold_and_keep_their_locators():
    def note(i):
        return dict(source_segment_id=str(i), origin_id="book", title="El índice muestra la jerarquía",
                    body_md="La sangría permite representar niveles distintos del índice sin obligar a subdividir capítulos.",
                    dimensions={"topics": [str(i)]}, citations=[{"segment_id": str(i), "quote": "índice", "page": i}])
    notes = [note(1), note(2)]
    reviewed = [({"origin_id": "book"}, {"notes": [n]}) for n in notes]
    calls = []
    def ask(key, phase, payload, validate, schema, **kw):
        calls.append(phase)
        for invalid in [0, 2, 1.0, True]:
            with pytest.raises(ValueError):
                validate({"summary": "S", "combine": [invalid]})
        with pytest.raises(ValueError):
            validate({"summary": "S", "combine": [1], "covered": [1]})
        answer = {"summary": "S", "combine": [1]}
        validate(answer)
        return answer
    dims = [{"field_id": "topics", "multiple": True}]
    worker = SimpleNamespace(ask=ask, title="T", language="es", dimensions=dims, models=[])
    reviewer = SimpleNamespace(identity="r", input_budget=100000, count_tokens=len)
    engine = SimpleNamespace(state={"units_prepared": True}, reader=worker, save=lambda: None)
    for _ in range(2):
        assert synthesize(engine, worker, reviewer, "M", "N", [], reviewed=reviewed) == "S"
    assert calls == ["source-synthesis"]
    joins = engine.state["unit_joins"]
    assert consolidate(notes, [], dims) == notes
    assert len(consolidate(notes, joins, [])) == 2
    assert len(consolidate([*notes, notes[0]], joins, dims)) == 3
    assert len(consolidate([notes[0], dict(notes[1], body_md="Changed")], joins, dims)) == 2
    combined, = consolidate(notes, joins, dims)
    assert combined["dimensions"] == {"topics": ["1", "2"]}
    assert [c["page"] for c in combined["citations"]] == [1, 2]
    assert combined["body_md"] == notes[0]["body_md"]

    def legacy(key, phase, payload, validate, schema, **kw):
        calls.append(phase)
        validate({"summary": "Legacy"})
        return {"summary": "Legacy"}
    worker.ask = legacy
    assert synthesize(engine, worker, reviewer, "new", "N", []) == "Legacy"
    assert synthesize(engine, worker, reviewer, "new", "N", [], reviewed=reviewed) == "Legacy"
    assert len(calls) == 2 and not engine.state["unit_joins"]


def test_deferred_group_splits_only_on_resume():
    from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
    from backend.tests.test_semantic_review_parallel import prepared, response

    sizes = []
    def initial(request):
        result = response(request)
        if request["phase"] == "verify":
            sizes.append(len(request["notes"]))
            result["unresolved_issues"] = [f"note_{n}: unsupported attribution" for n in range(1, sizes[-1] + 1)]
        return result
    engine, gm, nm, *_ = prepared(initial, count=2, size=2)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(gm, nm)
    assert sizes and set(sizes) == {2}
    from backend.domains.llm_wiki.semantic_review import review_plans
    engine.deps.citation_issues = lambda ns, origins: [[] for _ in ns]
    offline = review_plans(engine, gm, nm, checkpoints_only=True, allow_unverified=True)
    assert [n["review_reason"] for _, plan in offline for n in plan["notes"]] == [
        "note_1: unsupported attribution", "note_2: unsupported attribution"]
    sizes.clear()
    with pytest.raises(PendingPassagesRemaining):
        engine.review(gm, nm)
    assert sizes and set(sizes) == {1}


def test_restatement_needs_explicit_coverage_and_matching_evidence():
    from backend.domains.llm_wiki.cross_fragment_units import decisions

    first = dict(source_segment_id="x", origin_id="book", dimensions={}, title="Una tesis requiere tiempo",
                 body_md="Hasta un trabajo breve requiere seis meses para reunir y ordenar la documentación.",
                 citations=[{"segment_id": "x", "quote": "breve"}, {"segment_id": "y", "quote": "seis meses"}])
    second = dict(first, source_segment_id="y", body_md="Una tesis breve también necesita seis meses.",
                  citations=[{"segment_id": "y", "quote": "seis meses"}, {"segment_id": "y", "quote": "tesis breve"}])
    def fold(other, kind):
        pair = [first, other]
        return consolidate(pair, decisions([pair], {kind: [1]}), [])
    merged, = fold(second, "covered")
    assert merged["body_md"] == first["body_md"] and len(merged["citations"]) == 3
    assert second["body_md"] in fold(second, "combine")[0]["body_md"]
    assert len(fold(dict(second, body_md="Una tesis de 60 páginas"), "covered")) == 2
    assert len(fold(dict(second, citations=[{"segment_id": "z", "quote": "seis meses"}]), "covered")) == 2


def test_disputed_pdf_recovers_prose_beyond_a_table_without_crossing_documents():
    from backend.domains.llm_wiki.review_page_planning import review_sources

    def passage(page):
        return dict(id=str(page), locator={"page": page}, text=f"original {page}", order=page, origin_label="A")
    originals = [passage(n) for n in range(54, 60)]
    chunk = dict(origin_label="A", origin_id="one", kind="pdf", segments=originals)
    target = (0, 0, {}, originals[1], originals[1:3])
    def retrieve(chunks, limit=5000, disputed=True):
        return review_sources(chunks, originals, [target], [{}], len, limit, lambda *args: [], disputed=disputed)
    assert retrieve([chunk]) == [originals[0], originals[3], originals[4]]
    assert retrieve([chunk], disputed=False) == [originals[0]]
    assert not retrieve([chunk], 40)
    assert not retrieve([chunk, dict(chunk, origin_id="other")])


def test_only_the_disputed_pdf_sibling_gets_extra_context():
    from backend.domains.llm_wiki.semantic_review_findings import disputed_pdf

    issue = "note_2: Missing continuation"
    pending = {"g": dict(offset=0, size=2, prior_findings=[issue], prior_finding_offsets={issue: [1]})}
    assert not disputed_pdf("pdf", 0, pending)
    assert disputed_pdf("pdf", 1, pending)
    assert not disputed_pdf("text", 1, pending)
