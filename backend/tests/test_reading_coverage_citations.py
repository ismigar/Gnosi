"""Preserve multi-original evidence for a corrected coverage judgment across a resume."""
import json

import pytest

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.passage_repair_notes import coverage_citations
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.tests.test_reading_passage_assessment import book, reviewer
from backend.tests.test_reading_passage_repair import attach_reviewer, correction


def test_resume_can_correct_the_citations_without_rewriting_an_accurate_reason():
    phases = []
    ordinary = reviewer(phases)
    checkpoints = {}
    seen = []

    for job, parent in (("one", ""), ("two", "one"), ("three", "two")):
        reader, _, checkpoints = book("text", job, checkpoints, parent)

        def review(prompt, validate, timeout):
            request = json.loads(prompt)
            phase = request["phase"]
            if phase == "source-repair":
                answer = correction(request)
                if job == "one":
                    answer["unresolved_issues"] = ["Coverage: Verify the two passages supporting the reason."]
                else:
                    answer.update(independent_assessment=True, resolution_proofs=None)
                    if job == "three":
                        answer["coverage_quotes"] = [{"quote": request["neighbours"][0]["text"]}]
            elif phase == "source-assessment":
                citations = request["coverage_citations"]
                seen.append((request["coverage"], citations))
                resolved = len(citations) == 2
                answer = {"unresolved_issues": [], "decisions": [{
                    "findings": list(range(1, len(request["findings"]) + 1)), "note": 0,
                    "citation": 2 if resolved else 1, "reading_excerpt": request["coverage"],
                    "status": "addressed" if resolved else "unresolved",
                    "reason": "The second cited original supports the qualification." if resolved else
                              "The qualification needs a citation from the adjacent original."}]}
            else:
                return ordinary(prompt, validate, timeout)
            validate(answer)
            return encoded(answer), "reviewer"

        attach_reviewer(reader, review)
        if job != "three":
            with pytest.raises(PendingPassagesRemaining):
                reader.run()
        else:
            result, _ = reader.run()
    assert len(seen) == 2 and seen[0][0] == seen[1][0]
    assert len(seen[0][1]) == 1 and len({c["segment_id"] for c in seen[1][1]}) == 2
    assert any(row.get("citations") == seen[1][1] for row in result["coverage"])
    assert result["reviewed"] and "source-synthesis" in phases


def test_coverage_quotes_require_a_located_original():
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    primary = {"id": "p", "text": "first and shared", "location": {}}
    neighbour = {"id": "n", "text": "second and shared", "location": {}}
    def bind(quote, source_key=None):
        extra = {"quote": quote, **({"source_key": source_key} if source_key else {})}
        return coverage_citations({"evidence_quote": "first", "coverage_quotes": [extra, extra]}, primary, [primary, neighbour])
    assert bind("shared", segment_source_key(neighbour)) == [{"segment_id": "p", "quote": "first"},
                                                            {"segment_id": "n", "quote": "shared"}]
    for quote, key in (("shared", None), (" ", None), ("absent", None), ("first", segment_source_key(neighbour))):
        with pytest.raises(ValueError):
            bind(quote, key)


def test_wire_coverage_choices_retain_the_selected_original_and_reject_unknown_ids():
    from backend.domains.llm_wiki.passage_assessment import offer_assessment
    from backend.domains.llm_wiki.semantic_context import source_view
    from backend.domains.llm_wiki.semantic_contracts import TEXT, TEXTS, interpretation_schema, obj
    from backend.domains.llm_wiki.semantic_quote_selection import quote_selection

    primary = {"id": "p", "origin_label": "Essay", "locator": {"paragraph": 1}, "text": "The list continues."}
    other = {"id": "n", "origin_label": "Essay", "locator": {"paragraph": 2}, "text": "Its second item is a question."}
    schema = obj({"passages": interpretation_schema(1, [])["properties"]["passages"], "evidence_quote": TEXT,
                  "unresolved_issues": TEXTS, "resolution_proofs": {"type": "null"}})
    req = {"phase": "source-repair", "reading_engine": "semantic", "primary_passages": [source_view(primary)],
           "neighbours": [source_view(other)], "output_schema": schema, "prior_findings": {"issue": "Check both items."}}
    sel = quote_selection(offer_assessment(req, schema))
    assert sel is not None
    ids = {text: num for num, text in sel.quotes.items()}
    answer = {"passages": {"passage_1": {"notes": [], "reason": "The passage introduces a list."}},
              "resolution_proofs": None, "unresolved_issues": [], "independent_assessment": True,
              "evidence_quote_id": ids[primary["text"]], "coverage_quote_ids": [ids[other["text"]]]}
    bound = coverage_citations(json.loads(sel.restore(encoded(answer))), primary, [primary, other])
    assert bound == [{"segment_id": "p", "quote": primary["text"]}, {"segment_id": "n", "quote": other["text"]}]
    with pytest.raises(ValueError):
        sel.restore(encoded({**answer, "coverage_quote_ids": [len(sel.quotes) + 1]}))


def test_repeated_repair_can_read_list_introductions_beyond_immediate_neighbours():
    from backend.domains.llm_wiki.reading_quality import adjacent_originals
    from backend.domains.llm_wiki.review_selection import passage_key

    originals = [{"id": f"a{i}", "text": text} for i, text in enumerate((
        "An example from the speaker.", "Running header", "Table title", "First item", "Second item"))]
    chunks = [{"origin_id": "a", "segments": originals}, {"origin_id": "b", "segments": [{"id": "b", "text": "Other source"}]}]
    nearest = adjacent_originals(chunks, key=passage_key)
    wider = adjacent_originals(chunks, key=passage_key, radius=6)
    assert [s["id"] for s in nearest["a3"]] == ["a2", "a4"]
    assert [s["id"] for s in wider["a3"]] == ["a2", "a4", "a1", "a0"]
    assert wider["b"] == []


def test_paid_single_quote_proposal_survives_the_coverage_upgrade(tmp_path, monkeypatch):
    import hashlib
    from backend.domains.llm_wiki.passage_assessment import offer_assessment
    from backend.domains.llm_wiki.passage_repair_notes import compact_proposal_history, single_quote_proposal
    from backend.domains.llm_wiki.semantic_contracts import TEXT, TEXTS, interpretation_schema, obj
    from backend.services.agent_execution_scope import execution_scope
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.tests.test_agent_execution import install_workflow, runtime

    scope, snapshot = runtime.__wrapped__(monkeypatch, tmp_path)
    reviewer = ReadingRuntime(snapshot.agent_id, "test", "fake", "", 48000, snapshot, skill_id=snapshot.skill_ids[0])
    monkeypatch.setattr(reviewer, "count_tokens", lambda text, **kwargs: len(text))
    primary = {"document": "Essay", "location": {"paragraph": 1}, "text": "The figure is only referenced."}
    schema = obj({"passages": interpretation_schema(1, [])["properties"]["passages"], "evidence_quote": TEXT,
                  "unresolved_issues": TEXTS, "resolution_proofs": {"type": "null"}})
    request = offer_assessment({"phase": "source-repair", "reading_engine": "semantic", "primary_passages": [primary],
                                "neighbours": [], "prior_findings": {"issue_1": {"finding": "Check the figure.", "notes": []}},
                                "previously_rejected_proposal": {"findings": ["Check the figure."], "anchors": {}}}, schema)
    old = single_quote_proposal(request)
    assert old is not None and "coverage_quotes" not in old["output_schema"]["properties"]
    # This digest identifies the instruction that the single-quote backend actually sent.
    assert hashlib.sha256(old["instruction"].encode()).hexdigest() == "eb8c0e6cfa8b84be3742168f6a7c4e47b4888c9a9a8c5f90fb71be479abf0b7e"
    answer = {"passages": {"passage_1": {"reason": "A reference to a figure.", "notes": []}}, "resolution_proofs": None,
              "independent_assessment": True, "evidence_quote_id": 1, "unresolved_issues": []}
    calls = install_workflow(monkeypatch, [encoded(answer)])

    def validate(parsed):
        assert parsed["evidence_quote"] == primary["text"] and parsed["independent_assessment"]

    with execution_scope(scope):
        paid, _ = reviewer.generate_structured(encoded(old), validate, 60)
        recovered, _ = reviewer.recover_repair_proposal(encoded(request), validate, 60, ())
        resumed, _ = reviewer.generate_repair_proposal(encoded(request), validate, 60, ())
        compact, _ = reviewer.recover_repair_proposal(encoded(compact_proposal_history(request)), validate, 60, ())
    assert json.loads(paid) == json.loads(recovered) == json.loads(resumed) == json.loads(compact) and len(calls) == 1


@pytest.mark.parametrize("initial", [None, {"attempt": 1, "findings": ["The introduction identifies the speaker."]}])
def test_rejected_wider_proposal_keeps_its_originals_for_the_next_correction(monkeypatch, initial):
    from types import SimpleNamespace
    from backend.domains.llm_wiki import passage_repair
    from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
    from backend.domains.llm_wiki.passage_assessment import RejectedProposal
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    primary = {"id": "p", "text": "Collect the observations.", "locator": {"paragraph": 4}}
    intro = {"id": "n", "text": "Helen lists possibilities.", "locator": {"paragraph": 1}}
    review = SimpleNamespace(primary=[primary], passages=[{"notes": []}], rejected={0: "Check the speaker."})
    reader = SimpleNamespace(pdf_edges={}, pdf_body_slices={})
    evaluator = SimpleNamespace(count_tokens=len, input_budget=12000)
    received = []

    def repair(_reader, _reviewer, source, draft, sources, diagnostic, context, jobs, issue, findings,
               previous=None, *, checkpoint_only=False):
        if checkpoint_only:
            assert previous == initial
            raise ReadingCheckpointUnavailable("small context")
        received.append([s["id"] for s in sources])
        if not (previous or {}).get("repair_context"):
            raise RejectedProposal({"reason": "A promise"}, ["The list gives options."], previous or {})
        return {"reason": "Helen lists options."}

    monkeypatch.setattr(passage_repair, "repair_passage", repair)
    args = (reader, evaluator, review, 0, {"p": []}, [], (), "Check attribution", ("Check the list introduction.",))
    with pytest.raises(RejectedProposal) as failed:
        passage_repair.resolve_rejection(*args, rejected_proposal=initial, surrounding=[intro])
    assert failed.value.revision["repair_context"] == [segment_source_key(intro)]
    result, _ = passage_repair.resolve_rejection(*args, rejected_proposal=failed.value.revision, surrounding=[intro])
    assert result["reason"] == "Helen lists options." and received == [["p", "n"], ["p", "n"]]
    with pytest.raises(passage_repair.PassageReviewIssue, match="unavailable"):
        passage_repair.resolve_rejection(*args, rejected_proposal=failed.value.revision, surrounding=[])


def test_tight_window_uses_the_same_paid_recovery_wire_and_preserves_every_finding():
    from backend.domains.llm_wiki.contextual_reading import ContextualReader

    finding = "Verify the attribution of the observation to the speaker in the separate list introduction. " * 4
    target = {"coverage": True, "target": {"body": "The notebook lists one possibility."}}
    previous = {"findings": [finding], "anchors": {finding: target}, "passage": {"reason": "A possibility."}}
    request = {"prior_findings": {"issue_1": {"finding": finding, "notes": []}}, "previously_rejected_proposal": previous,
               "rejected_draft": {}, "primary_passages": ["The introduction"], "neighbours": ["The observation"]}
    cap = len(encoded(request)) - 100
    def sized(only_cache):
        return ContextualReader._sized_request(request, "source-repair", len, len, cap, None, only_cache)
    outgoing = sized(False)
    assert outgoing == sized(True) and len(outgoing) <= cap
    compact = json.loads(outgoing)
    assert compact["previously_rejected_proposal"]["anchors"] == {"issue_1": target}
    assert compact["previously_rejected_proposal"]["findings"] == ["issue_1"]
    assert compact["prior_findings"]["issue_1"]["finding"] == finding
    assert previous["findings"] == [finding] and compact["neighbours"] == request["neighbours"]


def test_oversized_new_context_trims_optional_tail_before_generation(monkeypatch):
    from types import SimpleNamespace
    from backend.domains.llm_wiki import passage_repair
    from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    primary, introduction, footer = [{"id": str(n), "text": t} for n, t in enumerate(("List", "Speaker", "Footer"))]
    reader = SimpleNamespace(pdf_edges={}, pdf_body_slices={})
    review = SimpleNamespace(primary=[primary], passages=[{"notes": []}], rejected={0: "Check the speaker."})
    evaluator = SimpleNamespace(count_tokens=len, input_budget=12000)
    offered = []
    def repair(_reader, _reviewer, source, draft, sources, *args, checkpoint_only=False):
        if checkpoint_only:
            raise ReadingCheckpointUnavailable("small context")
        offered.append([row["text"] for row in sources])
        if footer in sources:
            raise passage_repair._ProposalInputTooLarge("too large before proposal")
        return {"reason": "The speaker introduces the list."}

    monkeypatch.setattr(passage_repair, "repair_passage", repair)
    args = (reader, evaluator, review, 0, {"0": []}, [], (), "", ("Check the introduction.",))
    result, _ = passage_repair.resolve_rejection(*args, surrounding=[introduction, footer])
    assert result["reason"] and offered == [["List", "Speaker", "Footer"], ["List", "Speaker"]]
    previous = {"repair_context": [segment_source_key(introduction), segment_source_key(footer)]}
    with pytest.raises(ReadingInputTooLarge):
        passage_repair.resolve_rejection(*args, rejected_proposal=previous, surrounding=[introduction, footer])
    assert offered[-1] == ["List", "Speaker", "Footer"]
