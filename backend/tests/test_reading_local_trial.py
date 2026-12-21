"""New synthetic passages only. No weights, jobs or provider configuration required."""
import hashlib
import json
import socket

import pytest

from backend.domains.llm_wiki.origins import finalize_origin
from backend.services.reading_local_trial import _groups, _material, _review, run_trial
from backend.tests.test_llm_wiki_pdf_annotations import _TEST_QUOTE, _demo_pdf


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected network access")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def sample(text=_TEST_QUOTE):
    origin = finalize_origin(dict(kind="pdf", input_order=0, label="Book",
        segments=[dict(text=text, locator=dict(page=1))]))
    draft = dict(title="An old heading", body_md="A provisional interpretation.", quotes=[text])
    return origin, dict(passages=[dict(notes=[draft, draft])])


def proposal():
    return dict(title="Les cites del document", body="La cita ocupa diverses línies del document.",
                ids=[1], thesis=[
                    "Persistent citation highlights span multiple lines in this portable PDF fixture.",
                    "The example shows the citation in a portable PDF.",
                    "The highlighted passage runs across multiple lines in the document.",
                    "The citation remains visible across the lines of the example.",
                ])


def test_separate_audit_requests_one_targeted_retry_and_preserves_receipts(tmp_path):
    origin, raw = sample()
    pdf = _demo_pdf(tmp_path)
    prompts = []

    def ask(instruction, data):
        prompts.append(data.copy())
        if "drafts" in data:
            assert len(data["drafts"]) == 1
            return json.dumps(proposal())
        assert not {"drafts", "fix", "previous"} & data.keys()
        return json.dumps(dict(issues=["attribution"] if len(prompts) == 2 else []))

    result = run_trial(origin, pdf, hashlib.sha256(pdf.read_bytes()).hexdigest(), raw, ask)
    assert not result["issues"] and not result["automatic_approval"]
    assert prompts[2]["fix"] == ["attribution"] and len(prompts) == 4
    assert result["edition"]["edits"][0]["replaces"] == [1, 2]
    assert result["checks"]["notes"][0]["citations"][0]["quote"] == _TEST_QUOTE


def test_only_numbered_sources_can_be_cited_and_uncertainty_stays_open():
    origin, raw = sample("A botanist counted twelve specimens before the expedition")
    origin["_trial_edges"] = [dict(page=1, continuation="returned home.")]
    _, groups = _groups(origin, raw)
    material, evidence = _material(groups[0], origin, 4)
    assert material["context_only"][-1] == "returned home."
    assert all("returned home" not in row["quote"] for row in evidence.values())
    for invalid in ("not json", json.dumps(dict(proposal(), ids=[2])), json.dumps(dict(proposal(), ids=[True]))):
        review = _review(groups[0], origin, 4, lambda *_: invalid)
        assert review["issues"] and review["note"] is None and len(review["attempts"]) == 3


def test_unresolved_audit_and_source_drift_do_not_silently_pass(tmp_path):
    origin, raw = sample()
    pdf = _demo_pdf(tmp_path)
    def ask(instruction, data):
        return json.dumps(proposal() if "drafts" in data else dict(issues=["attribution uncertain"]))
    result = run_trial(origin, pdf, hashlib.sha256(pdf.read_bytes()).hexdigest(), raw, ask)
    assert "attribution uncertain" in result["issues"]
    assert len(result["reviews"][0]["attempts"]) == 2
    with pytest.raises(ValueError, match="PDF changed"):
        run_trial(origin, pdf, "wrong", raw, ask)
    raw["passages"][0]["notes"][0]["quotes"] = ["Not in source"]
    with pytest.raises(ValueError, match="primary"):
        _groups(origin, raw)


def test_blind_post_run_score_is_bound_to_frozen_note_and_page():
    from backend.domains.llm_wiki.reading_identity import canonical_hash
    from backend.services.reading_local_score import score
    note = dict(body_md="El taller va tancar a la tarda.", citations=[dict(page=3)])
    result = dict(reviews=[dict(note=note)], checks=dict(issues=[]), issues=[])
    digest = canonical_hash(result)
    refs = [dict(id="r1", page=3, idea="El taller va tancar a la tarda.", critical_error="Al matí.")]
    verdict = dict(complete=True, critical_error=False, evidence=[note["body_md"]])
    def judge(instruction, data):
        assert data["notes"] == [note["body_md"]]
        return json.dumps(verdict)
    assert score(result, digest, refs, judge)["passed"]
    assert not score(result, digest, [dict(refs[0], page=4)], judge)["passed"]
    for change in (dict(complete=False), dict(critical_error=True), dict(evidence=["Al matí."]), dict(evidence=[])):
        assert not score(result, digest, refs, lambda *_: json.dumps({**verdict, **change}))["passed"]
    result["issues"].append("pending review")
    with pytest.raises(ValueError, match="freeze"):
        score(result, digest, refs, judge)
    assert not score(result, canonical_hash(result), refs, judge)["passed"]


@pytest.mark.parametrize("next_page,expected", [(2, 1), (8, 2)])
def test_contiguous_duplicate_preserves_sources_and_gaps_are_not_context(next_page, expected):
    origin, raw = sample()
    origin["segments"].append(dict(id="other", locator=dict(page=next_page), text=_TEST_QUOTE))
    origin["_trial_edges"] = []
    raw["passages"].append(raw["passages"][0])
    _, groups = _groups(origin, raw)
    assert len(groups) == expected
    for group in groups:
        data, _ = _material(group, origin, 2)
        assert not any(data["context_only"])
    if expected == 1:
        assert groups[0]["replaces"] == [1, 2, 3, 4]
        assert [s["page"] for s in data["originals"]] == [1, 2]


def test_partial_overlap_and_detached_empty_page():
    origin, raw = sample()
    draft = raw["passages"][0]["notes"][0]
    origin["segments"].extend(dict(id=str(page), locator=dict(page=page), text=_TEST_QUOTE) for page in [8, 9])
    raw["passages"].extend([dict(notes=[]), dict(notes=[draft, dict(draft, body_md="Other idea.")])])
    _, groups = _groups(origin, raw)
    assert [[s["locator"]["page"] for s in g["segments"]] for g in groups] == [[1], [8, 9]]
    origin["segments"][1]["locator"]["page"] = 6
    with pytest.raises(ValueError, match="separate page range"):
        _groups(origin, raw)
    origin["segments"][1]["locator"]["page"] = 2
    origin["segments"][2]["locator"]["page"] = 3
    _, groups = _groups(origin, raw)
    assert len(groups) == 1 and len(groups[0]["drafts"]) == 2 and len(groups[0]["replaces"]) == 4


def test_reference_copy_is_not_evidence_even_alongside_a_real_excerpt():
    from backend.domains.llm_wiki.reading_identity import canonical_hash
    from backend.services.reading_local_score import score
    note = dict(body_md="The team met.", citations=[dict(page=3)])
    result = dict(reviews=[dict(note=note)], checks=dict(issues=[]), issues=[])
    refs = [dict(id="r1", page=3, idea="The team postponed the vote.", critical_error="They voted."),
            dict(id="r2", page=4, idea="The chair resigned.", critical_error="They stayed.")]
    def judge(instruction, data):
        return json.dumps(dict(complete=True, critical_error=False, evidence=[note["body_md"], data["idea"]]))
    scored = score(result, canonical_hash(result), refs, judge)
    assert not scored["passed"]
    assert [row["status"] for row in scored["decisions"]] == ["reference_instead_of_note", "missing_note"]
