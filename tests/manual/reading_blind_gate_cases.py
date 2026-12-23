from decimal import Decimal

import pytest

from reading_blind_gate import assess, canonical_hash, project


def cohort(n):
    schedule, results, rows = {}, {}, {}
    for i in range(n):
        k = str(i)
        schedule[k] = dict(work=k, pdf=k, first=1, pilot=i < 4, ideas={"x": "essential"})
        edition = dict(edits=[dict(citations=[{}])])
        value = dict(engine="candidate", draft=[dict(body_md="Claim.")], status="candidate", pdf_sha256=k, first=1, last=4, automatic_approval=False,
                     edition=edition, edition_hash=canonical_hash(edition), trace=[dict(role="verify")])
        value["seal"] = canonical_hash(value)
        results[k] = value
        rows[k] = dict(reviewed=True, seal=value["seal"], coverage={"x": 1}, integrity=True, checked=1,
                       wrong=0, contradictions=0, supported=1, rejected=0)
    freeze = canonical_hash(schedule)
    pilot = canonical_hash({k: v for k, v in schedule.items() if v["pilot"]})
    for key, row in rows.items():
        row["freeze"] = pilot if schedule[key]["pilot"] else freeze
    return schedule, results, rows, freeze


def test_a_missed_reading_cannot_disappear_or_override_a_critical_error():
    args = cohort(4)
    rows = args[2]
    rows["0"]["integrity"] = False
    assert assess(*args)["eligible"]
    rows["0"]["wrong"] = 1
    assert not assess(*args)["eligible"]
    del rows["0"]
    with pytest.raises(ValueError):
        assess(*args)


def combined():
    from reading_blind_gate import release_extension

    schedule, results, rows, freeze = cohort(12)
    _, pilot_results, pilot_rows, pilot_freeze = cohort(4)
    _, record = release_extension(schedule, pilot_results, pilot_rows, freeze=freeze,
                                  pilot_freeze=pilot_freeze, engine="candidate", pilot_engine="candidate")
    results.update(pilot_results)
    rows.update(pilot_rows)
    return (schedule, results, rows, freeze), record


def test_regrading_the_pilot_cannot_release_an_extension():
    args, record = combined()
    assert assess(*args, pilot_record=record)["eligible"]
    args[2]["0"]["supported"] += 1
    with pytest.raises(ValueError, match="Changed or failed pilot"):
        assess(*args, pilot_record=record)


def test_combined_thresholds_and_stale_answers():
    args, record = combined()
    assert assess(*args, pilot_record=record)["eligible"]
    args[2]["6"]["rejected"] = 1
    assert not assess(*args, pilot_record=record)["eligible"]
    args[2]["6"].update(rejected=0, coverage={"x": 0})
    assert not assess(*args, pilot_record=record)["eligible"]
    args[1]["7"]["edition"]["edits"].clear()
    with pytest.raises(ValueError):
        assess(*args, pilot_record=record)


def test_no_free_projection_from_abstentions():
    rates = dict(spent_usd=Decimal("0.04"), pages=500, eur_per_usd=Decimal("1.25"))
    with pytest.raises(ValueError):
        project(completed_pages=0, **rates)
    assert project(completed_pages=4, **rates)["exceeds_ceiling"]
    assert project(completed_pages=16, **rates)["within_target"]


def test_abstention_does_not_inflate_supported_claim_denominator():
    args, record = combined()
    result, row = args[1]["6"], args[2]["6"]
    for field in ("seal", "edition", "edition_hash"):
        del result[field]
    result.update(status="abstained")
    row.update(checked=0, coverage={"x": 0})
    row["seal"] = result["seal"] = canonical_hash(result)
    with pytest.raises(ValueError):
        assess(*args, pilot_record=record)
    row["rejected"] = 1
    assert assess(*args, pilot_record=record)["rejected"] == 1
    del result["draft"], result["seal"]
    row["seal"] = result["seal"] = canonical_hash(result)
    with pytest.raises(ValueError):
        assess(*args, pilot_record=record)


def test_release_requires_unchanged_pilot_and_strips_assessment_data():
    from reading_blind_gate import release_extension

    schedule, _, _, freeze = cohort(12)
    _, results, rows, pilot = cohort(4)
    params = dict(freeze=freeze, pilot_freeze=pilot, engine="candidate", pilot_engine="candidate")
    release, _ = release_extension(schedule, results, rows, **params)
    assert len(release["samples"]) == 8
    assert all(set(sample) == {"pdf", "first"} for sample in release["samples"])
    with pytest.raises(ValueError):
        release_extension(schedule, results, rows, **dict(params, engine="new"))
    rows["1"]["wrong"] = 1
    with pytest.raises(ValueError, match="Pilot failed"):
        release_extension(schedule, results, rows, **params)


def test_extension_shares_ceiling_and_fails_closed(tmp_path, monkeypatch):
    from hashlib import sha256
    import reading_blind_run as runner

    calls = []
    monkeypatch.setattr(runner, "engine_id", lambda runtime, reviewer: "frozen")
    monkeypatch.setattr(runner.budget, "status", lambda _: {"spent_usd": 1, "reserved_usd": 0})
    monkeypatch.setattr(runner, "run_sample", lambda *args, **kw: calls.append((args[2], kw["expected_pdf"])))
    sources = {}
    for i in range(8):
        path = tmp_path / str(i)
        path.write_text(str(i))
        sources[sha256(path.read_bytes()).hexdigest()] = path
    release = dict(engine="frozen", samples=[dict(pdf=k, first=1) for k in sources])
    args = (None, "id", Decimal(1), release, canonical_hash(release), "frozen", sources,
            tmp_path / "out", tmp_path / "stop")
    runner.run_extension(*args)
    assert calls == [(Decimal("1.15"), digest) for digest in sources]
    with pytest.raises(FileExistsError):
        runner.run_extension(*args)
    release["samples"][0]["first"] += 1
    with pytest.raises(ValueError):
        runner.run_extension(*args)
    assert len(calls) == 8


def test_frozen_engine_is_not_a_caller_supplied_label():
    from dataclasses import replace
    from backend.services.agent_execution_models import AgentExecutionSnapshot, ExecutionScope
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from reading_blind_run import engine_id

    scope = ExecutionScope(user_id="user", workspace_id="w", vault_path="/tmp/blank", role="owner")
    snapshot = AgentExecutionSnapshot(scope=scope, agent_id="a", profile={}, skill_ids=[], instructions=[],
                                      revision="1", catalog_revision="v")
    runtime = ReadingRuntime("a", "openai", "gpt-6.1-sol", "", 8192, snapshot)
    frozen = engine_id(runtime)
    for change in (dict(model="other"), dict(input_budget=1), dict(cost_optimization=False),
                   dict(skill_id="foreign"), dict(instructions="new")):
        assert engine_id(replace(runtime, **change)) != frozen


def test_whole_book_includes_final_review_and_rounds_down():
    from reading_blind_gate import book_envelope

    for pages in (1, 300, 500, 741):
        rate = Decimal("1.253")
        for euros, row in book_envelope(pages, rate).items():
            assert row["page_usd"] * pages + row["final_usd"] == row["total_usd"]
            assert row["final_usd"] >= row["total_usd"] / 5
            assert row["total_usd"] * rate <= euros
    with pytest.raises(ValueError):
        book_envelope(0, Decimal("1.25"))
