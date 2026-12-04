"""Exercise an omission next to an unrelated newly extracted idea across three reader jobs."""
import json

import pytest

from backend.domains.llm_wiki.chunking import reading_chunks
from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.services.llm_wiki_reading_runtime import token_bound
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_semantic_reading import response, setup


SOURCE = "The survey enrolled 100 adults. Completion figures were not reported. Study sessions were held on Tuesdays."
COVERAGE = "The survey enrolled 100 adults and provides no completion figures."
FINDING = "The source does not give a completion count."


def note(title, body, quote):
    return {"title": title, "body_md": body, "quotes": [quote], "properties": {}}


def decision(number, wording, finding, reason, **additional):
    return {"note": number, "citation": 1, "findings": [finding] if finding else [], "reading_excerpt": wording,
            "status": "addressed", "reason": reason, **additional}


@pytest.mark.parametrize("use_omission,correct_scope", [(True, True), (True, False), (False, True), (False, False)])
def test_reader_binds_an_omission_or_replacement_despite_a_new_fact_with_the_same_citation(use_omission, correct_scope):
    enrollment = note("Enrollment", "The study enrolled 100 adults.", SOURCE)
    wrong = note("Completion", "Eighty participants completed.", SOURCE)
    repair = note("Outcome reporting", "The study gives no completion count.", "Completion figures were not reported.")
    schedule = note("Weekly sessions", "The sessions were held on Tuesdays.", SOURCE)
    invalid = note("Chart", "The chart gives a completion rate.", "The chart said")
    origin = finalize_origin({"kind": "text", "label": "Survey", "segments": [{"text": SOURCE, "locator": {"paragraph": 1}}]})
    checkpoints, previous = {}, ""
    def ordinary(request):
        answer = response(request)
        if request["phase"] == "interpret":
            answer["passages"][0].update(reason="Study results", notes=[enrollment, invalid])
        return answer
    final_attempt = 3 if correct_scope else 5
    for attempt in range(1, final_attempt + 1):
        reader, _, _ = setup(count=1, generate=ordinary, checkpoints=checkpoints, resume=previous)
        reader.job_id = str(attempt)
        reader.origins, reader.chunks = [origin], reading_chunks([origin], budget=1500, count=token_bound)
        phases = []
        def result(request):
            phase = request["phase"]
            phases.append(phase)
            if phase == "source-repair":
                answer = {"passages": [{"reason": COVERAGE, "notes": []}], "amendments": [],
                          "evidence_quote": SOURCE, "unresolved_issues": []}
                if not request.get("prior_findings"):
                    answer["unresolved_issues"] = ["Verify the enrollment."]
                    return answer
                answer.update(independent_assessment=True, resolution_proofs=None)
                answer["passages"][0]["notes"] = [wrong]
                if attempt == 3:
                    prior, = request["prior_reconstructions"]
                    answer["passages"][0]["notes"] = [schedule] if use_omission else [schedule, repair]
                    answer["proposal_dispositions"] = {prior: {"replacements": [] if use_omission else [2],
                                                               "reason": "The original provides no completion count."}}
                return answer
            if phase == "source-assessment":
                rows = []
                if attempt == 2:
                    rows.append(decision(1, enrollment["body_md"], 1, "The original specifies 100 adults."))
                    rows.append(decision(2, wrong["body_md"], None, FINDING, status="unresolved"))
                else:
                    prior, = request["prior_reconstructions"]
                    for i, finding in enumerate(request["findings"], 1):
                        if finding.startswith("Conflicting assessment"):
                            for n, text in enumerate([request["coverage"], *(note["body"] for note in request["proposed_notes"])]):
                                rows.append(decision(n, text, i, "This wording respects the primary's missing count.", prior_checks=[]))
                            continue
                        if FINDING not in finding:
                            rows.append(decision(1, enrollment["body_md"], i, "Enrollment is supported.", prior_checks=[]))
                            continue
                        n = (0 if use_omission else 3) if attempt == final_attempt else 2
                        wording = request["proposed_notes"][n-1]["body"] if n else request["coverage"]
                        rows.append(decision(n, wording, i, "The source reports no outcome count." if correct_scope else "It reports Tuesday sessions.",
                                             prior_checks=[{"prior": prior, "previous_excerpt": wrong["body_md"],
                                                            "disposition": "omission" if use_omission else "replacement"}]))
                return {"decisions": rows, "unresolved_issues": []}
            audit = {"assessment": "The source supports this reading.", "evidence_quote": SOURCE, "changes": [], "unresolved_issues": []}
            if phase == "source-audit-batch":
                return {"audits": [audit for _ in request["notes"]]}
            if phase == "source-audit":
                return audit
            assert phase == "source-synthesis"
            return {"summary": COVERAGE}
        def generate(prompt, validate, timeout):
            answer = result(json.loads(prompt))
            validate(answer)
            return json.dumps(answer), "offline"
        attach_reviewer(reader, generate)
        if attempt < final_attempt:
            with pytest.raises(PendingPassagesRemaining):
                reader.run()
            assert "source-synthesis" not in phases
            if attempt >= 4:
                assert "source-repair" not in phases
        else:
            output, _ = reader.run()
            assert output["reviewed"] and "source-synthesis" in phases
            if attempt >= 4:
                assert "source-repair" not in phases
            assert [item["reason"] for item in output["coverage"]] == [COVERAGE]
            assert schedule["body_md"] in [item["body_md"] for item in output["notes"]]
        previous = reader.job_id
