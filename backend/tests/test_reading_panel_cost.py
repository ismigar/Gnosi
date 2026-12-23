"""Lossless compact draft comparison and cacheable source review transport."""
from copy import deepcopy
import json

from backend.services.reading_cache_transport import format_after_prefix
from backend.services.reading_source_trial import _REVIEW, _VERIFY
from backend.services.reading_source_wire import compact


def exercise(role, original=None):
    text = "The river rose slightly after the rainfall."
    notes = [dict(title=f"Observation {i}", body_md="The river rose slightly after the rainfall.",
                  thesis=["The change was slight."], citations=[dict(page=3, quote=text)]) for i in range(4)]
    data = dict(notes=notes, source=[dict(page=3, text=text)])
    if original:
        data["original"] = original
    requests = []

    def transport(prompt, schema, phase):
        packet = json.loads(prompt)
        user = dict(operation="knowledge.process-source.phase", input=prompt, output_schema=schema,
                    options={"unchanged": True})
        output = dict(type="json_schema", strict=True, schema=schema)
        raw = dict(model="gpt-6.2-sol", text=dict(format=output), input=[
            dict(role="system", content="Independent review"), dict(role="user", content=json.dumps(user))])
        before = deepcopy(raw)
        sent = format_after_prefix(raw)
        assert before == raw
        system, message, update = sent["input"]
        assert system == raw["input"][0] and message["role"] == "user"
        assert update == dict(type="configuration_update", text=dict(format=output))
        decoded = json.loads(message["content"])
        assert json.loads(decoded.pop("input")) == packet
        assert decoded == dict(operation=user["operation"], options=user["options"])
        requests.append((packet, sent))
        return json.dumps(dict(checks=[dict(cover="direct", target=k, source="S1", status="faithful", reason="Supported")
                                      for k in packet["check_units"]]))

    result = json.loads(compact(transport)(role, data))
    assert len(result["checks"]) == 12
    return notes, requests


def test_strict_schema_follows_shared_source_and_keeps_disjoint_targets():
    _, panels = exercise(_REVIEW)
    (a, first), (b, second) = panels
    assert not set(a["check_units"]).intersection(b["check_units"])
    assert first["prompt_cache_key"] == second["prompt_cache_key"]
    for sent in (first, second):
        assert sent["input"][-1]["text"]["format"]["strict"] is True
    assert first["input"][-1] != second["input"][-1]
    def prefix(sent):
        return sent["input"][1]["content"].split('check_units')[0]
    assert prefix(first) == prefix(second) and "rainfall" in prefix(first)


def test_original_overrides_reconstruct_title_body_and_thesis_without_prior_verdicts():
    original, _ = exercise(_REVIEW)
    original[0]["title"] = "Dades d’ahir"
    original[1]["thesis"] = []
    original[2]["body_md"] += " Details were missing."
    current, panels = exercise(_VERIFY, original)
    for packet, _ in panels:
        assert not {"inventory", "findings"} & packet.keys()
        assert packet["original"][-1] == {}
        for previous, now, delta in zip(original, current, packet["original"], strict=True):
            assert {**now, **delta} == previous
