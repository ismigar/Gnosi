"""Fresh reader, no job state or live model. Simulated responses are never real evidence."""
import json
import socket

import pytest

from backend.domains.llm_wiki.chunking import reading_chunks
from backend.domains.llm_wiki.contextual_reading import ContextualReader
from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki import resource_thesis, synthesis_grounding
from backend.domains.llm_wiki.reading_coherence import coherence_observations
from backend.services.llm_wiki import _validate_and_reduce_plans
from backend.tests.reading_replay import MissingAnswer, blockers, offline_transport
from backend.tests.test_semantic_reading import response


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No network in reading replay")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def sample(topic, variant):
    return [
        f"The {topic} team inspected {variant} boxes at the central depot.",
        f"The {topic} coordinator recorded each item on paper before dispatch.",
        "The driver confirmed the destination by telephone before leaving the building.",
        "The supervisor retained the signed delivery receipt in the office archive.",
    ]


def replay(lines, receipts, *, simulate=None):
    origin = finalize_origin(dict(kind="pdf", label="Book", input_order=0, segments=[
        dict(text=line, locator=dict(page=i)) for i, line in enumerate(lines, 1)]))
    chunks = reading_chunks([origin], budget=8192, count=len)
    deps, events, memory = offline_transport(receipts, "reader", "reviewer", len,
                                              _validate_and_reduce_plans, simulate=simulate)
    worker = ContextualReader(deps, chunks, [origin], "Book", "English", [], [], "fresh", "receipts")
    return worker, events, memory


def simulation(lines):
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        phase = request["phase"]
        if phase == "overview":
            text = " ".join(lines)
            validate(text)
            return text, "simulation"
        if phase == "source-audit":
            answer = dict(assessment="Checked against the original.", evidence_quote=request["original"]["text"],
                          changes=[], unresolved_issues=[])
        elif phase == "source-synthesis":
            answer = dict(summary="\n".join([lines[0], "<resource-thesis>", *lines, "</resource-thesis>"]))
        else:
            assert phase in {"interpret", "verify"}
            answer = response(request)
        validate(answer)
        return json.dumps(answer), "simulation"
    return generate


@pytest.mark.parametrize("topic", ["supply", "transport", "warehouse"])
@pytest.mark.parametrize("variant", [12, 19])
def test_cold_replay_recovers_answers_but_never_final_state(topic, variant):
    lines = sample(topic, variant)
    first, simulated, saved = replay(lines, {}, simulate=simulation(lines))
    plan, _ = first.run()
    assert simulated and plan["reviewed"]
    receipts = {key: value for (_, key), value in saved.items()}
    receipts["semantic-state"] = {"completed": True, "plans": {"fake": {}}}
    second, events, memory = replay(lines, receipts)
    result, _ = second.run()
    assert events and all(kind == "restored" for kind, _ in events)
    assert result["reviewed"] and result["notes"] == plan["notes"]
    assert memory["fresh", "semantic-state"]["completed"]
    assert len(result["notes"]) == len(lines)
    assert resource_thesis.extract(result["summary"]) == tuple(lines)
    assert synthesis_grounding.supported_saved(result["summary"], result["notes"])
    assert not coherence_observations(result["notes"], "en")
    assert not blockers(result, second.origins[0]["segments"])


def test_interrupted_replay_fails_closed_and_recovers_only_matching_answers():
    lines = sample("supply", 12)
    worker, _, saved = replay(lines, {}, simulate=simulation(lines))
    worker.run()
    receipts = {key: value for (_, key), value in saved.items()}
    last = receipts.pop("independent-synthesis")
    interrupted, events, memory = replay(lines, receipts)
    with pytest.raises(MissingAnswer, match="source-synthesis"):
        interrupted.run()
    assert events[-1] == ("missing", "source-synthesis")
    assert not memory["fresh", "semantic-state"].get("completed")
    resumed, events, _ = replay(lines, {**receipts, "independent-synthesis": last})
    assert resumed.run()[0]["reviewed"] and all(kind == "restored" for kind, _ in events)
    changed, events, _ = replay(sample("supply", 22), receipts)
    with pytest.raises(MissingAnswer, match="overview"):
        changed.run()
    assert events == [("missing", "overview")]


def test_final_checks_do_not_trust_reviewed_flag():
    from copy import deepcopy
    lines = sample("supply", 12)
    worker, _, _ = replay(lines, {}, simulate=simulation(lines))
    result, _ = worker.run()
    segments = worker.origins[0]["segments"]
    for problem in ("pending", "coverage", "coherence", "citation", "evidence", "grounding", "thesis"):
        altered = deepcopy(result)
        note = altered["notes"][0]
        if problem == "pending":
            note["review_status"] = "pending"
        elif problem == "coverage":
            altered["coverage"].pop()
        elif problem == "coherence":
            altered["notes"].append(deepcopy(note))
        elif problem == "citation":
            note["citations"][0]["locator"]["page"] = 2
        elif problem == "evidence":
            note["citations"] = []
        elif problem == "grounding":
            altered["summary"] = altered["summary"].replace("12", "89")
        else:
            altered["summary"] = lines[0]
        assert problem in blockers(altered, segments)
    result["notes"][0]["citations"][0]["quote"] = "An invented quotation."
    assert "citation" in blockers(result, segments)


@pytest.mark.parametrize("phase", ["verify", "source-audit-batch"])
def test_changed_tail_invalidates_saved_review_without_becoming_a_citation(phase):
    lines = sample("supply", 12)
    worker, events, _ = replay(lines, {})
    segment = worker.origins[0]["segments"][-1]
    edge = dict(page=4, text=segment["text"], continuation="the next day.")
    worker.origins[0]["_trial_edges"] = [edge]
    original = dict(location=segment["locator"], text=segment["text"])
    payload = dict(notes=[dict(primary=original)]) if phase == "verify" else dict(originals=[original])
    requests = []
    def answer(prompt, validate, timeout):
        requests.append(json.loads(prompt))
        return '{"summary":"Checked."}', "simulation"
    worker.dependencies.generate_structured = answer
    for tail in ("the next day.", "the next day.", "two days later."):
        edge["continuation"] = tail
        worker.ask("test", phase, payload, lambda _: None)
    assert [r["context_only"][0]["continuation"] for r in requests] == ["the next day.", "two days later."]
    assert all(r.get("originals", [r.get("notes", [{}])[0].get("primary")]) == [original] for r in requests)
