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
