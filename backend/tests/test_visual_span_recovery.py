import json
from hashlib import sha256
from types import SimpleNamespace as NS
from backend.tests.test_agent_execution import runtime as runtime, install_workflow
from backend.services.agent_execution_scope import execution_scope
from backend.services import agent_execution as execution
from backend.services.llm_wiki_reading_runtime import ReadingRuntime
from backend.domains.llm_wiki.audit_corrections import _ask_correction
from backend.domains.llm_wiki.audit_quote_spans import span_request, restore_quotes


def test_saved_visual_result_recovers_before_a_new_span_request(runtime, monkeypatch):
    scope, snapshot = runtime
    from backend.domains.llm_wiki.chunking import encoded

    data = dict(
        passages={"passage_1": {}},
        source_binding="old-visual-slot",
        instruction="Check this source.",
        output_schema={"type": "object"},
    )
    image = b"\x89PNG\r\n\x1a\n" + b"owned-crop"
    visual = {**data, "facsimile": {"png_sha256": sha256(image).hexdigest()}}
    calls = install_workflow(
        monkeypatch, ['{"passage_1":{"source":"legacy"}}', '{"passage_1":{"source":"new"}}']
    )

    def prompt(material):
        return encoded(
            dict(phase="source-audit-batch", resource="title", language="en", **material)
        )

    with execution_scope(scope):
        old = execution.create_job_run(snapshot, "old", "knowledge.process-source")
        bound = ReadingRuntime(
            "personal",
            "test",
            "fake",
            "",
            100_000,
            old,
            skill_id=old.skill_ids[0],
            correction_crop=image,
        )
        val = lambda _: None
        first = bound.generate_structured(prompt(visual), val, 240)
        assert len(calls) == 1
        bound.snapshot = execution.create_job_run(snapshot, "resumed", "knowledge.process-source")
        from dataclasses import replace

        runtime2 = replace(bound, correction_crop=None)
        monkeypatch.setattr(ReadingRuntime, "with_correction_facsimile", lambda *a: (bound, visual))

        def ask(key, phase, material, v, schema, *, executor, checkpoint_only, recover_governed):
            func = executor.recover_audit if checkpoint_only else executor.generate_structured
            return json.loads(func(prompt(material), v, 240)[0])

        w = NS(title="title", language="en", origins=[{"_annotation_pdf_path": "doc"}], ask=ask)
        result = _ask_correction(w, runtime2, [object()], data)
        assert result == json.loads(first[0]) and len(calls) == 1


def test_selector_cannot_clip_words():
    from backend.domains.llm_wiki.semantic_context import source_view

    s = dict(text="Alphabet beta gamma; the quoted middle; omega delta ending.")
    bad = "@span(1) bet beta gam || ega delta end"
    d = {"changes": [{"replacement": {"quotes": [bad]}}]}
    import pytest

    with pytest.raises(ValueError):
        restore_quotes(d, [source_view(s)], [s])


def test_span_request_obeys_visual_budget():
    from backend.domains.llm_wiki.audit_quote_spans import INSTRUCTION
    from backend.domains.llm_wiki.chunking import encoded

    image = b"\x89PNG\r\n\x1a\n" + b"bound"
    reviewer = ReadingRuntime(
        "personal", "test", "fake", "", 100000, NS(behavior_resources={}), correction_crop=image
    )
    worker = NS(title="x", language="fr")
    base = dict(
        passages={"passage_1": {}},
        instruction="Review",
        source_binding="k",
        output_schema={"type": "object"},
        facsimile={"png_sha256": sha256(image).hexdigest()},
    )
    enriched = span_request(worker, reviewer, base)
    envelope = dict(phase="source-audit-batch", resource="x", language="fr", **enriched)
    _, wire, _, size = reviewer._structured_input(encoded(envelope), envelope)
    assert INSTRUCTION in json.loads(wire)["instruction"]
    cutoff = size + 4 * ((len(image) + 2) // 3) + 256
    reviewer.input_budget = cutoff
    assert span_request(worker, reviewer, base) == enriched
    reviewer.input_budget -= 1
    assert span_request(worker, reviewer, base) is None


def test_punctuation_alone_cannot_identify_three_words():
    import pytest
    from backend.domains.llm_wiki.semantic_context import source_view

    source = {"text": "Alpha , ; followed by three last words."}
    decision = {
        "changes": [{"replacement": {"quotes": ["@span(1) Alpha , ; || three last words."]}}]
    }
    with pytest.raises(ValueError):
        restore_quotes(decision, [source_view(source)], [source])


def test_internal_punctuation_binds_both_halves_of_a_word():
    import pytest
    from backend.domains.llm_wiki.semantic_context import source_view

    for word, suffix in [
        ("col·legi", "legi"),
        ("don't", "t"),
        ("l’apòstrof", "apòstrof"),
        ("pre‑existing", "existing"),
    ]:
        source = {"text": f"The {word} forms part of the printed source."}
        selector = f"@span(1) {suffix} forms part || the printed source"
        decision = {"changes": [{"replacement": {"quotes": [selector]}}]}
        with pytest.raises(ValueError):
            restore_quotes(decision, [source_view(source)], [source])
