"""Synthetic transports exercise real PDF extraction, evidence and edition checks."""
import json
import socket

import pytest

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_source_trial import _run
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf, _TEST_QUOTE


@pytest.fixture
def pdf(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Unexpected network")
    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    return _demo_pdf(tmp_path)


def draft():
    lines = [_TEST_QUOTE + ".", "The example shows the citation in a portable PDF.",
             "The highlighted passage runs across multiple lines in the document.",
             "The citation remains visible across the lines of the example."]
    return dict(notes=[dict(title="Persistent citation highlights", body_md=lines[0], thesis=lines,
                            citations=[dict(page=1, quote=_TEST_QUOTE)])])


def review(status="faithful"):
    return dict(checks=[dict(page=1, quote=_TEST_QUOTE, note=1, status=status,
                             evidence=_TEST_QUOTE, reason="Private review rationale")])


def simulate(pdf, replies, verdict=None):
    seen = []

    def ask(prompt, data):
        seen.append(data)
        return json.dumps(replies.pop(0))

    def verify(prompt, data):
        assert set(data) == {"source", "notes", "original"}
        assert "Private review rationale" not in json.dumps(data)
        seen.append(data)
        return json.dumps(verdict or review())

    result = _run(pdf, 1, 1, "en", ask, verify)
    assert not replies and not result["automatic_approval"]
    sealed = dict(result)
    assert sealed.pop("seal") == canonical_hash(sealed)
    return result, seen


def test_hidden_answer_mutation_does_not_change_requests_or_sealed_edition(pdf, monkeypatch):
    def run(label):
        (pdf.parent / "references.json").write_text(label)
        monkeypatch.setenv("EXPECTED_ANSWER", label)
        return simulate(pdf, [draft(), review()])
    result, seen = run("secret-one")
    assert result["status"] == "candidate", result.get("issue")
    assert set(seen[0]) == {"language", "source"}
    assert "secret-one" not in json.dumps(seen)
    assert run("secret-two") == (result, seen)


@pytest.mark.parametrize("verdict", ["faithful", "contradiction", "uncertain"])
def test_scoped_repair_and_independent_veto(pdf, verdict):
    initial = draft()
    initial["notes"][0]["title"] = "Misleading title"
    result, _ = simulate(pdf, [initial, review("contradiction"), draft(), review()], review(verdict))
    assert [t["role"] for t in result["trace"]] == ["read", "review", "edit", "review", "verify"]
    assert result["draft"] == initial["notes"]
    if verdict == "faithful":
        assert result["edition"]["edits"][0]["title"] == "Persistent citation highlights"
    else:
        assert result["rolled_back"] and "edition" not in result


def test_two_round_limit(pdf):
    data = [draft(), review("omission")]
    for title in ("First change", "Second change"):
        edit = draft()
        edit["notes"][0]["title"] = title
        data.extend([edit, review("omission")])
    result, _ = simulate(pdf, data)
    assert result["repairs"] == 2 and result["rolled_back"] and "edition" not in result


@pytest.mark.parametrize("defect", ["invented", "metadata", "ambiguous", "uncertain", "evidence", "optional"])
def test_abstain_without_publication(pdf, defect):
    start, check = draft(), review()
    replies = [start]
    if defect == "metadata":
        start["labels"] = ["expected"]
    elif defect in {"invented", "ambiguous"}:
        start["notes"][0]["citations"][0]["quote"] = "invented" if defect == "invented" else "Ordinary"
    else:
        replies.append(check)
        check["checks"][0].update({"evidence": "unknown"} if defect == "evidence" else {"status": defect})
    result, _ = simulate(pdf, replies)
    assert result["status"] == "abstained" and "edition" not in result


def test_bad_pdf_and_unusable_synthesis_abstain(pdf):
    invalid = draft()
    invalid["notes"][0]["thesis"] = ["Short."] * 4
    result, _ = simulate(pdf, [invalid, review()])
    assert "edition" not in result and "thesis" in result["issue"]
    pdf.write_bytes(b"not a book")
    result, seen = simulate(pdf, [])
    assert not seen and result["status"] == "abstained"


def test_source_changed_during_verification(pdf):
    replies = [draft(), review()]

    def swap(prompt, data):
        pdf.write_bytes(b"different book")
        return json.dumps(review())

    result = _run(pdf, 1, 1, "en", lambda *_: json.dumps(replies.pop(0)), swap)
    assert "edition" not in result and "Source changed" in result["issue"]


def test_private_entrypoint_uses_fresh_contexts(pdf, monkeypatch):
    from contextlib import contextmanager
    import sys

    from backend.services import reading_source_run as cli

    replies = [draft(), review(), review()]

    @contextmanager
    def fresh(*args):
        reply = replies.pop(0)
        yield lambda *_: json.dumps(reply)

    output = pdf.with_suffix(".json")
    monkeypatch.setattr(cli, "local_model", fresh)
    monkeypatch.setattr(cli.os, "umask", lambda *_: None)
    monkeypatch.setattr(sys, "addaudithook", lambda hook: None)
    monkeypatch.setattr(sys, "argv", ["trial", "python", "weights", str(pdf), str(output),
                                      "1", "1", "--language", "en"])
    cli.main()
    assert not replies and json.loads(output.read_text())["result"]["status"] == "candidate"
    with pytest.raises(FileExistsError):
        cli.main()


@pytest.mark.parametrize("role", ["review", "verify"])
@pytest.mark.parametrize("start", [None, 1, 2])
def test_cross_note_evidence_requires_a_distinct_existing_note(pdf, role, start):
    invalid = review("elsewhere")
    if start is not None:
        invalid["checks"][0]["from_note"] = start
    result, _ = simulate(pdf, [draft(), invalid if role == "review" else review()], invalid)
    assert result["trace"][-1]["role"] == role
    assert result["status"] == "abstained" and "edition" not in result


def test_cross_note_evidence_binds_to_the_actual_target():
    from backend.services.reading_source_trial import _audit

    notes = draft()["notes"] + draft()["notes"]
    notes[1]["body_md"] = "Another supported sentence."
    data = review()
    data["checks"].append(dict(review("elsewhere")["checks"][0], from_note=1, note=2,
                               evidence=notes[1]["body_md"]))
    assert _audit(data, {1: _TEST_QUOTE}, notes) == []
    data["checks"][1]["evidence"] = notes[0]["body_md"]
    with pytest.raises(ValueError, match="Unbound"):
        _audit(data, {1: _TEST_QUOTE}, notes)


def test_local_conflict_reaches_editor_but_never_skips_revalidation(pdf):
    check = dict(checks=[dict(review()["checks"][0], evidence="Persistent citation highlights")])
    initial = draft()
    initial["notes"][0]["body_md"] = "Persistent citation highlights span 700 lines in this portable PDF fixture."
    result, calls = simulate(pdf, [initial, check, draft(), check])
    assert calls[2]["findings"][0]["status"] == "local_check"
    assert result["status"] == "candidate" and result["repairs"] == 1
    assert [t["role"] for t in result["trace"]] == ["read", "review", "edit", "review", "verify"]
    bad = draft()
    bad["notes"][0]["body_md"] = "Persistent citation highlights span 900 lines in this portable PDF fixture."
    result, _ = simulate(pdf, [initial, check, bad, check, initial, check])
    assert result["rolled_back"] and "edition" not in result


def test_changed_selection_never_reaches_transport(pdf):
    def no_call(*args):
        pytest.fail("No source may be sent")
    with pytest.raises(ValueError, match="outside selection"):
        _run(pdf, 1, 1, "ca", no_call, no_call, expected_pdf="different")
