"""Known semantic mutations must fail even when their literal citations survive."""
from copy import deepcopy
import json
import sys

import pytest

from backend.domains.llm_wiki.chunking import reading_chunks
from backend.services.llm_wiki_reading_runtime import token_bound
from backend.tests.test_semantic_reading import response, setup
from scripts.reading_fidelity import compare, corpus, evaluate, main, reference


@pytest.mark.parametrize("index,case", list(enumerate(corpus()[1])), ids=lambda case: case["id"] if isinstance(case, dict) else None)
def test_known_meaning_changes_do_not_pass_on_good_quotes(index, case):
    baseline, candidate = reference(), reference()
    for error in case["errors"]:
        candidate["notes"][index]["body_md"] = error
        result = compare(baseline, candidate)
        assert not result["quality_passed"]
        assert result["lost_ideas"] == result["candidate"]["errors"] == [case["id"]]
        assert result["candidate"]["quote_fidelity"] == 1
        assert result["candidate"]["attribution_errors"] == int(case["id"] == "attribution")
    candidate["notes"][index]["body_md"] = case["paraphrases"][0]
    assert compare(baseline, candidate)["quality_passed"]


def test_cross_page_proof_and_cost_are_measured_per_distinct_idea():
    candidate = reference()
    candidate["notes"][3]["citations"].pop()
    candidate["notes"][0]["citations"][0]["quote"] = "invented"
    candidate["notes"].pop()
    candidate["notes"].append(deepcopy(candidate["notes"][1]))
    candidate["settled_usd"] = .12
    scores = evaluate(candidate)
    assert scores["insufficient_evidence"] == ["negation-exception", "page-break"]
    assert scores["omissions"] == ["related-concepts"]
    assert scores["quote_fidelity"] == pytest.approx(5 / 6)
    assert scores["usd_per_correct_idea"] == pytest.approx(.04)
    assert evaluate(reference())["usd_per_correct_idea"] is None
    with pytest.raises(ValueError):
        evaluate({"notes": [], "settled_usd": -1})


def test_cli_blocks_unknown_qualifications_and_pending_drafts(tmp_path, monkeypatch, capsys):
    candidate = reference()
    candidate["notes"][0]["body_md"] += " This exception is no longer valid."
    candidate["notes"][1]["review_status"] = "pending"
    before, after = tmp_path / "before.json", tmp_path / "after.json"
    before.write_text(json.dumps(reference()))
    after.write_text(json.dumps({"plan": candidate}))
    monkeypatch.setattr(sys, "argv", ["reading_fidelity", str(before), str(after)])
    assert main() == 1
    result = json.loads(capsys.readouterr().out)
    assert result["candidate"]["needs_review"] == [1]
    assert result["candidate"]["pending"] == 1


def test_real_semantic_reader_can_retain_both_parts_of_one_argument():
    origin, cases = corpus()
    page_break = cases[3]
    def simulated(request):
        result = response(request)
        if request["phase"] == "overview":
            result["summary"] = " ".join(page_break["pages"])
        if request["phase"] == "interpret":
            for item, source in zip(result["passages"], request["primary_passages"], strict=True):
                if source["text"] == page_break["pages"][0]:
                    item["notes"][0].update(body_md=" ".join(page_break["pages"]), quotes=page_break["pages"])
                if source["text"] == page_break["pages"][1]:
                    item.update(notes=[], reason="Continuation quoted in the preceding note.")
        return result

    reader, calls, _ = setup(generate=simulated)
    reader.origins = [origin]
    reader.chunks = reading_chunks([origin], budget=16000, count=token_bound)
    plan, _ = reader.run()
    assert any(call["phase"] == "verify" for call in calls)
    assert compare(reference(), plan)["quality_passed"]
