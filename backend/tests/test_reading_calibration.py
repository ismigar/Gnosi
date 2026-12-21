"""Regression cases for local rechecks, price boundaries and scoped feedback."""
from copy import deepcopy
import json
from types import SimpleNamespace

from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.quantity_checks import discrepancies
from backend.domains.llm_wiki.related_corrections import ordered
from backend.domains.llm_wiki.retrospective_checks import route
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.services import reading_calibration as calibration
from backend.services.consolidation_cost import _simulate, marginal
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_semantic_reading import setup
from scripts.reading_fidelity import corpus


def test_local_and_remote_concerns():
    chunks = [dict(id=str(i), origin_id="book", segments=[dict(id=str(i), text="general")]) for i in range(240)]
    chunks[20]["segments"][0]["text"] = "magnetisme"
    key = "semantic-extract-" + fingerprint(["120"])[:20]
    def check(**issue):
        return route(chunks, {"observations": {key: issue}})
    assert check(questions=["Where is the index?"]) == ("local", ["119", "120", "121"])
    _, linked = check(questions=["How does this relate to magnetisme?"], review_passages=[])
    assert set(linked) == {"19", "20", "21", "119", "120", "121"}
    mode, keys = check(contradictions=["magnetisme"])
    assert mode == "structural" and set(keys) == {"19", "20", "21", "119", "120", "121"}
    assert check(warnings=["missing chapter"])[0] == "structural"
    assert len(check(warnings=["Invalidates the entire book"])[1]) == 240
    assert len(check(contradictions=["unknown"])[1]) == 240
    assert check(contradictions=["Conflicting values in this passage."], review_passages=["120"]) == ("structural", ["119", "120", "121"])


def test_numeric_paraphrases():
    flagged = []
    errors = []
    for case in corpus(True)[1]:
        quote = case["pages"][0]
        if any(c.isdigit() for c in quote):
            for target, group in [(flagged, "paraphrases"), (errors, "errors")]:
                target.extend(bool(discrepancies(dict(body_md=claim, citations=[dict(quote=quote)])))
                              for claim in case[group])
    assert len(flagged) == 7 and sum(flagged) == 4
    assert errors == [True] * 7
    source = "During winter, the board decided to spend 5 million euros."
    assert discrepancies(dict(body_md="The board decided to spend 5 million euros during winter.",
                              citations=[dict(segment_id="1", quote=source)]), [dict(id="1", text=source)])
    source = "La balança utilitza una massa de 5 mg."
    assert discrepancies(dict(body_md="La massa de balança és de 5 mg.",
                              citations=[dict(segment_id="1", quote=source)]), [dict(id="1", text=source)])
    for claim in ("La massa de calibratge és de 5 Mg.", "La massa de calibratge no és de 5 mg.",
                  "La massa de referència és de 5 mg.", "La massa de calibratge és de -5 mg."):
        assert discrepancies(dict(body_md=claim, citations=[dict(quote="El calibratge utilitza una massa de 5 mg.")]))


def test_removing_note_does_not_remove_a_call():
    reader, _, _ = setup(count=3)
    attach_reviewer(reader, None)
    engine = SemanticReader(reader)
    engine.extract(engine.overview())
    original = deepcopy(engine.state["plans"])
    next(iter(engine.state["plans"].values()))["notes"].pop()
    sample = {}
    _simulate(engine, original, sample)
    assert sample["before"] == sample["after"] == {"reader": 1, "specialist": 0}
    assert marginal(sample, {}) == 0
    sample["before"].update(reader=2, specialist=1)
    assert marginal(sample, {}) is None
    assert marginal(sample, dict(reader_frame_usd=1, joint_usd=4, joint_calls=2)) == 3


def test_related_cases_retain_individual_bindings():
    cases = [SimpleNamespace(occurrence=i, drafts=[dict(title=topic)], primary=dict(text="argument"))
             for i, topic in enumerate(["Calibratge", "Aristòtil", "Calibratge", "Aristòtil"])]
    state = {"pending_audits": dict.fromkeys(range(4))}
    assert ordered(cases, state, 2) == cases
    assert ordered(cases, dict(state, calibrated_reading=1), 2) == [cases[i] for i in [0, 2, 1, 3]]


def test_only_completed_distinct_scoped_books_advance_pilot(tmp_path, monkeypatch):
    from backend.services import agent_execution_scope, llm_wiki_storage
    scope = SimpleNamespace(user_id="user", workspace_id="workspace", vault_path=tmp_path)
    monkeypatch.setattr(agent_execution_scope, "current_scope", lambda: scope)
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: tmp_path)
    folder = tmp_path / "jobs"
    folder.mkdir()
    reader, _, _ = setup(count=3)
    attach_reviewer(reader, None)
    engine = SemanticReader(reader)
    engine.extract(engine.overview())
    key = calibration.profile(engine, scope)
    data = calibration.receipt(dict(completed=True, calibration=dict(profile=key),
                                    consolidation_economics=dict(attempts=4, merged=0),
                                    audit_strata=[dict(checked=20, defects=1, severe=1)]))
    data["reading_calibration"] = calibration.finalized(data["reading_calibration"], dict(
        outcomes=dict(audit_changes=1, audit_additions=1), settled_usd=2, estimated_net_savings_usd=None,
        usage=[dict(phase="consolidate", calls=4, settled_usd=1, unsettled=0)]), 10)
    def save(job, book, phase="done", **fields):
        row = dict(job_id=job, resource_id=book, source_table_id="t", phase=phase,
                   reviewed=True, quality_status="validated", **fields)
        (folder / f"{job}.json").write_text(json.dumps(row))
        return row
    current = save(reader.job_id, "current", "running")
    save("old", "current", **data)
    save("duplicate", "one", **data)
    save("error", "bad", "failed", **data)
    save("different", "other", reading_calibration=dict(profile="other"))
    for book in ["one", "two", "three"]:
        save("test-" + book, book, **data)
    assert len(calibration.history(folder, current, key)) == 3
    calibration.prepare(engine)
    assert engine.state["consolidation_economics"] == {"next": 3}
    assert engine.state["risk_expanded"]
    reader.dependencies.reviewer.identity = "other"
    assert calibration.profile(engine, scope) != key
    calibration.prepare(engine)
    assert engine.state["calibration"] == dict(profile=key, books=3)
