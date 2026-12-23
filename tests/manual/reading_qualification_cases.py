"""Simulated transports exercise the qualification boundary without API access."""
from contextlib import nullcontext
from itertools import count
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.services import reading_model_qualification as q
from backend.services import reading_verified_session as session
from backend.services.agent_operation_catalog import skill_id
from backend.services.llm_wiki_reading_runtime import ReadingRuntime, SKILL_ID
from backend.domains.llm_wiki.reading_identity import canonical_hash as digest
from reading_blind_gate_cases import cohort


@pytest.fixture
def model(tmp_path, monkeypatch):
    def make(provider="fake", name="small", role=skill_id("reading-review")):
        snap = SimpleNamespace(profile=dict(provider=provider, model=name), skill_versions={role: "1"},
                               revision="1", catalog_revision="1", behavior_resources={})
        snap.model_dump = lambda **_: {"profile": snap.profile.copy()}
        runtime = ReadingRuntime("review", provider, name, "instructions", 32000, snap, skill_id=role)
        runtime.count_tokens = lambda prompt, **_: len(prompt)
        return runtime

    monkeypatch.setattr("backend.services.reading_estimate._rates", lambda _: dict(cost_in=1, cost_out=2))
    monkeypatch.setattr(q, "_location", lambda profile: tmp_path / (profile.key + ".json"))
    monkeypatch.setattr("backend.services.agent_execution.run_sync", Mock(side_effect=AssertionError))
    monkeypatch.setattr(session.reading_budget, "active", lambda: False)
    return make


def panels(runtime, *, fail=False, contract="fragments"):
    evidence = dict(profile=q.profile(runtime, contract).key, panels=[])
    for n in range(2):
        labels = ["supported", "supported", "insufficient", "contradicted"] * 6
        inputs = [dict(note=1+i//6, claim=f"Claim {i}", source=f"Passage {n} item {i}. More detail.")
                  for i in range(24)]
        records = []

        def fake(prompt, schema):
            assert q.fragments.EVIDENCE in prompt
            results = []
            for item in json.loads(prompt.splitlines()[-1]):
                i = int(item["claim"].split()[-1])
                relation = "supported" if fail and i == 2 else labels[i]
                ref = next(iter(item["source"]))
                if contract == "relations":
                    code = dict(supported="S", insufficient="U", contradicted="C")[relation]
                    results.append(f'{item["id"]}|{ref}|{code}|Synthetic contrast')
                else:
                    results.append(dict(id=item["id"], fragments=[ref], relation=relation, contrast="Synthetic"))
            text = json.dumps(dict(results=results))
            records.append(dict(profile=evidence["profile"], model=runtime.model, call=f"{n}-{len(records)}",
                                request=digest([prompt, schema]), text=text))
            return text

        citations = {str(i): dict(page=x["note"], quote=x["source"]) for i, x in enumerate(inputs)}
        claims = [q.fragments.Claim(x["claim"], str(i)) for i, x in enumerate(inputs)]
        judge = q.fragments.assess if contract == "fragments" else q.relations.review
        results = judge(claims, citations, fake, seed=3)
        report = dict(input=digest(inputs), results=results, trace=list(map(digest, records)))
        locations = [[0] for _ in inputs]
        lock = dict(input=digest(inputs), key=digest([digest(inputs), labels]), locations=digest(locations), seed=3)
        evidence["panels"].append(dict(lock=lock, inputs=inputs, exchanges=records, seal=digest(report),
                                       labels=labels, locations=locations))
    return evidence


@pytest.mark.parametrize("provider,contract", [("alpha", "fragments"), ("beta", "relations")])
def test_review_role_switch_and_no_implicit_dispatch(model, provider, contract, monkeypatch):
    runtime = model(provider)
    assert runtime.qualification(contract)["status"] == "pending"
    record = panels(runtime, contract=contract)
    assert q.register(runtime, record, digest(record), contract=contract)["status"] == "qualified"
    assert model(provider).qualification(contract)["status"] == "qualified"
    assert model(provider, "other").qualification(contract)["status"] == "pending"
    assert model(provider, role=SKILL_ID).qualification()["status"] == "pending"
    assert model("another").qualification(contract)["status"] == "pending"
    assert runtime.qualification("relations" if contract == "fragments" else "fragments")["status"] == "pending"
    with pytest.raises(PermissionError, match="budget"):
        runtime.verify_claims([], {}, seed=1, contract=contract)
    monkeypatch.setattr("backend.services.reading_estimate._rates", lambda _: dict(cost_in=11, cost_out=3))
    assert runtime.qualification(contract)["status"] == "pending"
    monkeypatch.setattr("backend.services.reading_estimate._rates", lambda _: None)
    assert runtime.qualification(contract)["status"] == "incompatible"


def test_invalid_or_negative_evidence_cannot_enable_verification(model):
    runtime = model()
    bad = panels(runtime, fail=True)
    assert q.register(runtime, bad, digest(bad))["status"] == "failed"
    with pytest.raises(PermissionError):
        runtime.verify_claims([], {}, seed=1)
    evidence = panels(runtime)
    pin = digest(evidence)
    evidence["panels"][1]["exchanges"][0]["model"] = "other"
    for seal in (pin, digest(evidence)):
        with pytest.raises(ValueError):
            q.register(runtime, evidence, seal)
    q._location(q.profile(runtime)).write_text("{}")
    assert runtime.qualification()["status"] == "unverified"


def test_reader_must_pass_bound_full_cohort(model):
    runtime = model(role=SKILL_ID)
    profile = q.profile(runtime)
    schedule, results, assessments, freeze = cohort(12)
    for k, result in results.items():
        result.pop("seal")
        result["qualification_key"] = profile.key
        assessments[k]["seal"] = result["seal"] = digest(result)
    pilot = {k: v for k, v in schedule.items() if v["pilot"]}
    record = digest([freeze, digest(pilot), {k: results[k] for k in pilot}, {k: assessments[k] for k in pilot}])
    data = dict(profile=profile.key, cohort=dict(results=results, schedule=schedule, assessments=assessments,
                                                freeze=freeze, pilot_record=record, engine="candidate",
                                                retired_works=[], retired_pdfs=[], prior_failures=0))
    assert q.register(runtime, data, digest(data))["status"] == "qualified"
    assessments["9"]["wrong"] = 1
    assert q.register(runtime, data, digest(data))["status"] == "failed"
    assert model().qualification()["status"] == "pending"


def test_governed_capture_has_no_reference_labels_and_checks_returned_model(model, monkeypatch):
    runtime = model()
    inputs = panels(runtime)["panels"][0]["inputs"]
    with pytest.raises(PermissionError):
        session.capture_panel(runtime, inputs, seed=3)
    with pytest.raises(ValueError):
        session.capture_panel(runtime, [dict(item, label="hidden") for item in inputs], seed=3)
    monkeypatch.setattr(session.reading_budget, "active", lambda: True)
    ids = count()
    monkeypatch.setattr(session.reading_budget, "attempted_requests", lambda **kwargs: nullcontext([str(next(ids))]))
    monkeypatch.setattr("backend.services.agent_execution.operation_session", lambda _: nullcontext())
    monkeypatch.setattr("backend.services.agent_execution.run_sync",
                        lambda *a, **k: SimpleNamespace(model="substituted", result="{}"))
    with pytest.raises(ValueError, match="Unexpected verifier"):
        session.capture_panel(runtime, inputs, seed=3)


def test_complete_governed_cycle_and_runtime_switch(monkeypatch, model):
    runtime = model("local")
    monkeypatch.setattr("backend.services.reading_estimate._rates", lambda _: dict(cost_in=0, cost_out=0))
    controls = panels(runtime)
    replies = iter(record["text"] for panel in controls["panels"] for record in panel["exchanges"])
    calls = count()
    monkeypatch.setattr(session.reading_budget, "active", lambda: True)

    monkeypatch.setattr("backend.services.agent_execution.operation_session", lambda _: nullcontext())

    def respond(operation, snapshot):
        from decimal import Decimal
        session.reading_budget._record_attempt(str(next(calls)), Decimal(0))
        from backend.services.reading_performance import output_allowance
        assert output_allowance(operation) == 2560
        assert operation.max_model_calls == 1 and not operation.options["reading_result_cache"]
        assert "labels" not in operation.input and "locations" not in operation.input
        return SimpleNamespace(model=snapshot.profile["model"], result=next(replies))

    monkeypatch.setattr("backend.services.agent_execution.run_sync", respond)
    for panel in controls["panels"]:
        panel.update(session.capture_panel(runtime, panel["inputs"], seed=3))
    assert q.register(runtime, controls, digest(controls))["status"] == "qualified"
    replies = iter(row["text"] for row in controls["panels"][0]["exchanges"])
    inputs = controls["panels"][0]["inputs"]
    claims = [q.fragments.Claim(x["claim"], str(i)) for i, x in enumerate(inputs)]
    citations = {str(i): dict(page=x["note"], quote=x["source"]) for i, x in enumerate(inputs)}
    results = runtime.verify_claims(claims, citations, seed=3)
    assert [r["verdict"] for r in results] == controls["panels"][0]["labels"]
    runtime.provider_base_url = "https://other.invalid"
    with pytest.raises(PermissionError):
        runtime.verify_claims(claims, citations, seed=3)
    assert next(calls) == 6


def test_blind_pair_pins_models_scope_and_routes_review_and_verification(model, monkeypatch, tmp_path):
    import reading_blind_run as runner
    from decimal import Decimal

    reader, reviewer = model(name="author", role=SKILL_ID), model(name="judge")
    reader.snapshot.scope = reviewer.snapshot.scope = "same"
    with pytest.raises(PermissionError):
        runner.engine_id(reader, reviewer)
    controls = panels(reviewer)
    q.register(reviewer, controls, digest(controls))
    frozen = runner.engine_id(reader, reviewer)
    reviewer.snapshot.scope = "other"
    with pytest.raises(ValueError):
        runner.engine_id(reader, reviewer)
    reviewer.snapshot.scope = "same"
    reader.instructions = "changed"
    assert frozen != runner.engine_id(reader, reviewer)
    reader.instructions = "instructions"
    seen = []

    def respond(operation, snapshot):
        name = snapshot.profile["model"]
        seen.append(name)
        runner.budget._record_attempt(str(len(seen)), Decimal(0))
        return SimpleNamespace(model=name, result="ok")

    def trial(pdf, first, last, language, ask, verify, **kw):
        assert kw["planned"]
        for role in ("inventory", "read", "review", "edit"):
            ask(role, {}, role)
        verify("check", {}, "verify")
        return {"seal": "test"}

    monkeypatch.setattr("backend.services.agent_execution.run_sync", respond)
    monkeypatch.setattr("backend.services.agent_execution.operation_session", lambda _: nullcontext())
    monkeypatch.setattr(runner.budget, "active", lambda: True)
    monkeypatch.setattr(runner.budget, "session", lambda *_: nullcontext())
    monkeypatch.setattr(runner.budget, "trial_limit", lambda *_: nullcontext())
    monkeypatch.setattr(runner, "_run", trial)
    monkeypatch.setattr(runner, "compact", lambda x: x)
    result = runner.run_sample(reader, "id", Decimal("0.1"), tmp_path, 1, tmp_path / "out",
                               tmp_path / "stop", reviewer=reviewer, expected_engine=frozen)
    assert seen == ["author", "author", "judge", "author", "judge"]
    assert not result["shared_model"] and result["verifier_key"] == q.profile(reviewer).key


@pytest.mark.parametrize("contract", ["fragments", "relations"])
def test_prompt_revision_invalidates_only_matching_verifier(model, monkeypatch, contract):
    judge = q.fragments if contract == "fragments" else q.relations
    runtime = model()
    reader = model(role=SKILL_ID)
    other = "relations" if contract == "fragments" else "fragments"
    reader_key, other_key = q.profile(reader).key, q.profile(runtime, other).key
    evidence = panels(runtime, contract=contract)
    assert q.register(runtime, evidence, digest(evidence), contract=contract)["status"] == "qualified"
    for field in ("TASK", "CHECK"):
        with monkeypatch.context() as patch:
            patch.setattr(judge, field, getattr(judge, field) + " Different instructions.")
            assert runtime.qualification(contract)["status"] == "pending"
            assert q.profile(reader).key == reader_key and q.profile(runtime, other).key == other_key
            with pytest.raises(ValueError):
                q.register(runtime, evidence, digest(evidence), contract=contract)


def test_strength_guidance_changes_only_reader_identity(model, monkeypatch):
    reader, judge = model(role=SKILL_ID), model()
    before = q.profile(reader).key, q.profile(judge).key
    monkeypatch.setattr(q, "STRENGTH", "")
    assert q.profile(reader).key != before[0]
    assert q.profile(judge).key == before[1]
