"""Offline recovery proposals and bounded provider attempts using synthetic receipts."""
import json

import pytest

from backend.domains.llm_wiki.local_evidence import continuation, recover
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.tests.test_reading_pending_passages import _reader, _review_handler
from backend.tests.test_resource_reading_improvements import _audit, attach_reviewer, setup


def test_context_is_bounded_to_first_complete_sentence():
    assert continuation(8, "Why do", "we read? Next.") == "we read?"
    assert continuation(8, "Finished.", "more.") == ""
    assert continuation(8, "Partial", "Section Two") == ""
    assert continuation(8, "Partial", "x" * 800 + ".") == ""


def test_relink_requires_one_local_numeric_match():
    source = "The engine weighs 50 kg."
    other = "This is a machine."
    answer = dict(summary=source, support=[dict(sentence=1, finding=1)])
    result = recover(answer, [other], {8: other+" "+source}, [])
    assert result["changes"][0]["kind"] == "relink" and result["needs_review"]
    for wrong in ("The engine weighs 5 kg.", "The engine weighs 50 mg.", "The parcel weighs 50 kg.", "The engine weighs 50 kg when"):
        assert recover(answer, [other], {8: other+" "+wrong}, [])["unresolved"] == [1]
    with pytest.raises(ValueError, match="ambiguous"):
        recover(answer, [other], {7: other, 8: other}, [])


def test_literal_recovery_is_a_proposal_only():
    quote = "El tráfico y la demanda de infraestructura aumentan."
    answer = dict(summary="El trànsit i la demanda d’infraestructura disminueixen.",
                  support=[dict(sentence=1, finding=1)])
    result = recover(answer, [quote], {7: quote}, [])
    assert result["needs_review"] and result["changes"][0]["kind"] == "literal"
    assert result["candidate"] == "«" + quote[:-1] + "»."
    assert result["changes"][0]["quote"] == quote and not result["unresolved"]
    assert answer["summary"] == result["changes"][0]["original"]


def test_stalled_repairs_do_not_repay():
    saved = None
    visits = []
    for i in range(5):
        reader, _, saved = _reader(saved, str(i) if i else "", count=2)
        reader.job_id = str(i+1)
        attach_reviewer(reader, _review_handler(visits, lambda _: ["Missing evidence" if i % 2 else "No supporting evidence"]))
        before = len(visits)
        with pytest.raises(PendingPassagesRemaining):
            reader.run()
        if i == 4:
            assert before == len(visits) and before > 0


@pytest.mark.parametrize("immediate", [True, False])
def test_invalid_claim_retry_ceiling(immediate):
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingResultInvalid

    saved = None
    attempts = []

    def fail(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] != "source-synthesis":
            return _audit(prompt, validate, timeout)
        if "disputed_sentence" in request:
            attempts.append(1)
        if immediate:
            validate({"summary": "Revenue was 123456 EUR."})
        return json.dumps({"summary": "Revenue was 123456 EUR."}), "mock"

    for i in range(4):
        reader, _, saved = setup(count=3, checkpoints=saved, resume=str(i) if i else "")
        reader.job_id = str(i+1)
        attach_reviewer(reader, fail)
        with pytest.raises((ReadingResultInvalid, ValueError), match="Unresolved synthesis claim"):
            reader.run()
    assert len(attempts) == 2


def test_trial_checks_original_pdf_offline_and_leaves_job_intact(tmp_path, monkeypatch):
    import hashlib
    import socket
    from backend.domains.llm_wiki.reading_identity import canonical_hash
    from backend.services.reading_comparison import prepare
    from backend.services.reading_offline_trial import recheck
    from backend.tests.test_reading_comparison import bank, freeze
    from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf

    monkeypatch.setattr(socket.socket, "connect", lambda *args: pytest.fail("Network access"))
    pdf = _demo_pdf(tmp_path)
    sample = bank()
    quote = "Persistent citation highlights span multiple lines"
    book = sample["books"][0]
    book.update(sha=hashlib.sha256(pdf.read_bytes()).hexdigest(), pages={"1": quote})
    book["expected"][0].update(page=1, anchor=quote)
    raw, digest = freeze(sample)
    _, sources = prepare(raw, digest)
    folder = tmp_path / "A-L01"
    folder.mkdir()
    state = dict(identity_parts={}, identity=canonical_hash({}), plans={}, review_drafts={
        "held": dict(evidence=sources["L01"]["segments"], issues={"0": {"locator": {"page": 1}}})})
    (folder / "semantic-state.json").write_text(json.dumps(state))
    path = folder / "semantic-extract-test.json"
    path.write_text(json.dumps(dict(answer=dict(passages=[dict(notes=[dict(quotes=[quote])])]))))
    before = {p: p.read_bytes() for p in folder.iterdir()}
    report = recheck(raw, digest, pdf, folder)
    assert report["draft_quote_pages"] == [[1]] and report["pending_passages"] == [{"page": 1}]
    assert report["needs_review"] and report["synthesis"] is None
    assert {p: p.read_bytes() for p in folder.iterdir()} == before
    pdf.write_bytes(b"changed")
    with pytest.raises(ValueError, match="PDF changed"):
        recheck(raw, digest, pdf, folder)


def test_trial_tail_only_follows_its_bound_review_passage():
    from backend.domains.llm_wiki.local_evidence import review_context
    edge = dict(page=8, text="Why do", continuation="we read?")
    origin = dict(_trial_edges=[edge])
    source = dict(location=dict(page=8), text="Why do")
    request = dict(phase="source-audit", support=[source])
    prompt = review_context(request, [origin], [])
    assert prompt["context_only"] == [dict(after_page=8, continuation="we read?")]
    assert prompt["support"] == [source] and "context_only" not in request
    for other in (dict(phase="extract"), dict(support=[dict(source, text="Different")]),
                  dict(support=[dict(source, location=dict(page=7))])):
        assert "context_only" not in review_context({**request, **other}, [origin], [])
    assert review_context(request, [origin, origin], []) is request


def test_native_control_requires_exact_glyph_and_unambiguous_word():
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, control_hyphen_span
    def index(text):
        return PageTextIndex(text, tuple(range(5, 5+len(text))))
    quote = "re\x02sult"
    native = "re\ufffesult"
    assert control_hyphen_span(index(native), quote, lambda pos: pos == 7) == (5, 7)
    assert not control_hyphen_span(index(native), quote, lambda pos: False)
    for text in (native+native, native+"re-sult", "re-sult", "result"):
        assert not control_hyphen_span(index(text), quote, lambda pos: True)
    assert not control_hyphen_span(index("5\ufffe6"), "5\x026", lambda pos: True)


def test_expand_preserves_bound_occurrence_and_rejects_bad_correction():
    from backend.services.reading_offline_trial import _expand, _corrections
    pages = {1: "Rain in June.", 2: "Snow in March."}
    assert _expand("in", {1: "Cold in June.", 2: pages[2]}, {2}) == (2, pages[2])
    for bound in (set(), {1}, {1, 2}):
        with pytest.raises(ValueError):
            _expand("in", pages, bound)
    replacement = dict(quotes=["Snow"], quote_segment_ids=["one"], body_md="Snow")
    state = dict(independent_reviews={"a": dict(answer=dict(changes=[dict(replacement=replacement)]))})
    with pytest.raises(ValueError, match="binding"):
        _corrections(state, {"one": 1}, pages, lambda _: 2)


def test_exact_relink_before_repair_does_not_change_paid_answer():
    from backend.domains.llm_wiki.synthesis_grounding import grounded, relink_exact
    claim = "The engine weighs 50 kg."
    answer = dict(summary=claim, support=[dict(sentence=1, finding=1)])
    findings = [dict(quote="The fuel weighs 30 kg."), dict(quote=claim)]
    fixed = grounded(answer, findings, None, None, None)
    assert fixed["support"][0]["finding"] == 2 and answer["support"][0]["finding"] == 1
    assert relink_exact(answer, findings + findings) == answer
    assert relink_exact(answer, findings[:1]) == answer


def test_synthesis_reuses_bound_expansion_and_rejects_empty_replacements():
    from backend.services.reading_offline_trial import _corrections, _synthesis
    from backend.domains.llm_wiki.local_evidence import _unique_page
    pages = {1: "Cold in June.", 2: "Snow in March."}
    saved = dict(quote="in", segment_id="two")
    note = dict(citations=[saved], body_md="Snow in March.")
    reviews = {k: dict(answer=dict(evidence_quote=v)) for k, v in pages.items()}
    state = dict(plans={"one": dict(notes=[note])}, independent_reviews=reviews)
    def locate(quote):
        return _unique_page(quote, pages)
    result = _synthesis(state, dict(summary=pages[2]), pages, locate, [], {"two": 2})
    assert not result["unresolved"] and saved["quote"] == "in"
    reviews[1]["answer"]["changes"] = [dict(replacement=dict(quotes=[], quote_segment_ids=[], body_md="Missing"))]
    with pytest.raises(ValueError, match="Missing correction evidence"):
        _corrections(state, {"two": 2}, pages, locate)
