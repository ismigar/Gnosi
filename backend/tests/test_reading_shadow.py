"""Synthetic material only. Exercise a real source window, local checks and rollback."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_shadow_context import neighbors, prepare, source_window
from backend.services.reading_shadow_plan import propose
from backend.services.reading_shadow_verify import compare
from backend.tests.test_llm_wiki_pdf_annotations import _TEST_QUOTE, _demo_pdf
from backend.tests.test_reading_source_trial import draft


def inputs(tmp_path):
    pdf = _demo_pdf(tmp_path, context_repetitions=0)
    before = draft()["notes"]
    before[0]["body_md"] = _TEST_QUOTE + " and the author won an award."
    data = pdf.read_bytes()
    text = source_window(data, 1, 1)["segments"][0]["text"]
    receipt = dict(pdf_sha256=sha256(data).hexdigest(), first=1, last=1, language="en",
                   source_hash=canonical_hash([dict(page=1, text=text)]), draft=before)
    raw = dict(before[0], spans=["S1"])
    raw.pop("citations")
    flag = dict(source="S1", status="uncertain", reason="SECRET", sentence="N1S1")
    return pdf, receipt, json.dumps(dict(notes=[raw])), dict(checks=[flag])


def proposal(**overrides):
    row = dict(focus=["S1"], kind="excess", target="N1S1", proof=["S1"], edit=_TEST_QUOTE + ".")
    return json.dumps(dict(groups=[row | overrides]))


def vote(task, data):
    assert "SECRET" not in json.dumps(data)
    if "claim" in data:
        assert set(data) == {"claim", "passages", "form"}
        return json.dumps(dict(relation="supported", evidence=["E1"]))
    if "candidate" in data:
        assert "kind" not in data and "reason" not in data
        return json.dumps(dict(proof={key: ["S1"] for key in data["candidate"]}, retained=True, faithful=True))
    assert "edit" not in data and "kind" not in data and "groups" not in data
    return json.dumps(dict(kind="excess", proof=["S1"], target="N1S1", same=True))


def test_investigates_without_labels_or_writing_even_on_success(tmp_path):
    args = inputs(tmp_path)
    pdf_hash = args[1]["pdf_sha256"]
    args[-1]["checks"].append(dict(args[-1]["checks"][0]))
    requests = []

    def edit(task, data):
        requests.append(data)
        assert "SECRET" not in json.dumps(data)
        assert data["reading"][0]["thesis"] and data["reading"][0]["title"]
        return proposal()

    window = prepare(*args)
    old = deepcopy(window.draft)
    plan = propose(window, edit)
    assert len(requests) == 1 and plan[0]["flags"] == [1, 2]
    result = compare(window, plan, vote)
    assert result["issues"] == [] and result["before"] != result["after"]
    assert result["shadow"] and not result["automatic_approval"] and "edition" not in result
    assert window.draft == old and sha256(window.pdf.read_bytes()).hexdigest() == pdf_hash
    args[-1]["checks"][0]["reason"] = "different secret"
    assert propose(prepare(*args), edit) == plan and requests[0] == requests[1]


@pytest.mark.parametrize("bad", [
    dict(focus=[]), dict(target="N2S1"), dict(proof=["S2"]), dict(kind="context"),
    dict(edit=""), dict(kind="accepted"), dict(proof=["S1", "S1"]),
])
def test_bad_proposals_preserve_each_alert(tmp_path, bad):
    w = prepare(*inputs(tmp_path))
    plan = propose(w, lambda *_: proposal(**bad))
    assert plan[0]["kind"] == "open" and plan[0]["flags"] == [1]
    result = compare(w, plan, vote)
    assert result["after"] == result["before"] and "unresolved_finding" in result["issues"]


@pytest.mark.parametrize("defect", [
    "omitted", "stale", "retained", "faithful", "title", "thesis", "foreign", "merge", "malformed",
    "unknown_class", "source_as_target", "target_as_source", "numeric_vote",
])
def test_independent_veto_restores_everything(tmp_path, defect):
    w = prepare(*inputs(tmp_path))
    plan = propose(w, lambda *_: proposal())

    def veto(task, data):
        if "claim" in data:
            return vote(task, data)
        row = json.loads(vote(task, data))
        if "candidate" in data:
            if defect in ("retained", "faithful"):
                row[defect] = False
            if defect == "omitted":
                row["proof"].pop("body.1")
            if defect == "foreign":
                row["proof"]["body.1"] = ["S2"]
            if defect in ("title", "thesis"):
                row["proof"][next(k for k in row["proof"] if k.startswith(defect))] = []
            if defect == "malformed":
                return "bad output"
        elif defect == "merge":
            row["same"] = False
        elif defect == "stale":
            row["kind"] = "covered"
        elif defect == "unknown_class":
            row["kind"] = "one class"
        elif defect == "source_as_target":
            row["target"] = "S1"
        elif defect == "target_as_source":
            row["proof"] = ["S1", "N1S1"]
        elif defect == "numeric_vote":
            row["same"] = 1
        return json.dumps(row)

    result = compare(w, plan, veto)
    if defect in {"unknown_class", "source_as_target", "target_as_source", "numeric_vote"}:
        assert result["findings"][0]["issue"] == "ValueError"
    assert result["rolled_back"] and result["candidate"] != result["before"] == result["after"]
    assert not result["automatic_approval"] and result["issues"]


def test_rejects_source_or_input_drift(tmp_path):
    args = inputs(tmp_path)
    w = prepare(*args)
    with pytest.raises(ValueError, match="Incomplete"):
        compare(w, [], vote)
    args[1]["draft"][0]["body_md"] = "Changed."
    with pytest.raises(ValueError, match="Different draft"):
        prepare(*args)
    w.pdf.write_bytes(b"Changed")
    with pytest.raises(ValueError, match="Changed PDF"):
        compare(w, [], vote)


def test_neighbors_respect_pages_and_sections():
    first = dict(quote="This crosses", page=2)
    second = dict(quote="a page boundary.", page=3)
    def linked(a, b):
        return neighbors({"S1": a, "S2": b}, "document")["S1"]
    assert linked(first, second) == ["S2"]
    assert not linked(first, dict(second, page=4))
    assert not linked(first, dict(second, locator=dict(role="heading")))
    assert not linked(dict(first, locator=dict(column=1)), dict(second, locator=dict(column=2)))


@pytest.mark.parametrize(("evidence", "unfaithful"), [
    ("Marta sent a book to Guillem.", "Guillem sent a book to Marta."),
    ("El bitllet costa 8 euros.", "El bitllet costa 6 euros."),
    ("The grant is available only if it rains.", "The grant is available."),
    ("It might close.", "It will close."),
    ("The road does not close.", "The road closes."),
    ("La pluja provoca inundacions.", "Les inundacions provoquen la pluja."),
    ("The rain caused flooding.", "Flooding caused the rain."),
    ("The leak was caused by corrosion.", "The leak caused corrosion."),
    ("Sofia said the road opens at noon.", "Nora said the road opens at noon."),
])
def test_even_an_unflagged_claim_needs_matching_evidence(evidence, unfaithful):
    from backend.services.reading_claim_guard import conflict as _conflict
    assert not _conflict(evidence, [evidence])
    assert _conflict(unfaithful, [evidence])


def test_a_passive_restatement_can_preserve_direction():
    from backend.services.reading_claim_guard import conflict as _conflict
    assert not _conflict("Flooding was caused by rain.", ["Rain caused flooding."])


def test_global_review_rejects_an_unsupported_unflagged_note(tmp_path):
    args = inputs(tmp_path)
    args[-1]["checks"][0]["status"] = "faithful"
    w = prepare(*args)
    assert not w.flags

    def audit(task, data):
        if "claim" in data:
            return vote(task, data)
        row = json.loads(vote(task, data))
        row["proof"]["body.1"] = []
        return json.dumps(row)

    result = compare(w, [], audit)
    assert result["notes"][0]["blocked"] == ["body.1"]
    assert "note_verification" in result["issues"] and result["after"] == result["before"]


def test_a_duplicate_key_or_extra_sentence_cannot_install_a_repair(tmp_path):
    w = prepare(*inputs(tmp_path))
    plan = propose(w, lambda *_: '{"groups":[],"groups":[]}')
    assert plan[0]["kind"] == "open"
    plan = propose(w, lambda *_: proposal(edit="A new unsupported point. Another one."))
    result = compare(w, plan, vote)
    assert "invalid_edit" in result["issues"] and result["after"] == result["before"]


def test_core_insertion_preserves_the_original_and_needs_its_own_evidence(tmp_path):
    from backend.services.reading_shadow_plan import apply_one
    w = prepare(*inputs(tmp_path))
    text = "The citation highlights span several lines."
    plan = propose(w, lambda *_: proposal(kind="core", edit=text))
    original = w.draft[0]
    edited = apply_one(w, w.draft, plan[0])
    assert edited == [dict(original, body_md=original["body_md"] + " " + text)]

    def reject(task, data):
        if "claim" in data:
            return vote(task, data)
        response = json.loads(vote(task, data))
        if "candidate" in data:
            response["proof"]["body.2"] = []
        else:
            response["kind"] = "core"
        return json.dumps(response)

    result = compare(w, plan, reject)
    assert result["findings"][0]["agrees"]
    assert result["rolled_back"] and "unverified_change" in result["issues"]


@pytest.mark.parametrize("kind", ["useful", "context", "open"])
def test_nonessential_or_uncertain_flag_does_not_expand_a_note(tmp_path, kind):
    w = prepare(*inputs(tmp_path))
    plan = propose(w, lambda *_: proposal(kind=kind, edit=""))

    def assess(task, data):
        if "claim" in data:
            return vote(task, data)
        row = json.loads(vote(task, data))
        if "candidate" not in data:
            row["kind"] = kind
        else:
            row["faithful"] = False  # Independent concern in the original text
        return json.dumps(row)

    result = compare(w, plan, assess)
    assert result["before"] == result["candidate"] == result["after"]
    assert not result["proposed"] and not result["automatic_approval"]
    assert result["findings"][0]["agrees"] is (kind != "open")
    assert "note_verification" in result["issues"]
