"""Functional translations use the principal, never another provider."""
import json

import pytest
from pipeline.skills.translate_row.scripts import translate_text


def test_language_detection():
    assert translate_text.detect_source_lang("Això és també nostre") == "ca"
    assert translate_text.detect_source_lang("12345") == "en"


@pytest.mark.parametrize("source,target", [("ca","en"),("es","fr"),("fr","ca"),("en","es")])
def test_all_language_pairs_use_translation_skill(monkeypatch, source, target):
    calls = []
    def generate(operation, prompt, **kwargs):
        calls.append((operation, prompt))
        return "translated API", "principal-model"
    monkeypatch.setattr("backend.services.agent_execution.generate_for", generate)
    assert translate_text.translate("Source API", source, target, deepl_api_key="ignored", softcatala_url="ignored") == ("translated API", "principal_agent")
    assert len(calls) == 1
    assert calls[0][0] == "translation"
    assert json.loads(calls[0][1]) == {"task": "translation.text", "data": {
        "text": "Source API", "source_language": source, "language": target,
    }}


def test_unavailable_principal_never_returns_a_fake_translation(monkeypatch):
    def unavailable(*args, **kwargs):
        raise RuntimeError("principal unavailable")
    monkeypatch.setattr("backend.services.agent_execution.generate_for", unavailable)
    with pytest.raises(RuntimeError, match="principal unavailable"):
        translate_text.translate("Hola", "ca", "es")


def test_noop_translation_does_not_invoke_ai(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No model should be called")
    monkeypatch.setattr("backend.services.agent_execution.generate_for", forbidden)
    assert translate_text.translate("Text", "ca", "ca") == ("Text", "noop")


@pytest.mark.parametrize("reply", [
    '{"translation": "Good morning", "updated": 1}',
    '```json\n{"translation":"Good morning"}\n```',
    '{"operation":"translation","input":"original","data":{"task":"translation.text","data":{"text":"Good morning"}}}',
    'Good morning',
])
def test_translation_returns_text_without_model_envelope(monkeypatch, reply):
    monkeypatch.setattr("backend.services.agent_execution.generate_for", lambda *_: (reply, "model"))
    assert translate_text.translate("Bon dia", "ca", "en") == ("Good morning", "principal_agent")


@pytest.mark.parametrize("reply", [
    '{"translation": null}', '{"operation":"translation","input":"Bon dia"}',
    '{"task":"translation.text","data":{"text":"Bon dia"}}', '{"translation":', '{"created": 1}',
])
def test_invalid_translation_envelope_cannot_be_saved(monkeypatch, reply):
    monkeypatch.setattr("backend.services.agent_execution.generate_for", lambda *_: (reply, "model"))
    with pytest.raises(ValueError):
        translate_text.translate("Bon dia", "ca", "en")


def test_translation_preserves_json_source(monkeypatch):
    reply = '{"translation":"Good morning"}'
    monkeypatch.setattr("backend.services.agent_execution.generate_for", lambda *_: (reply, "model"))
    assert translate_text.translate('{"translation":"Bon dia"}', "ca", "en")[0] == reply
