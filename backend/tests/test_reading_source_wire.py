"""No inference. Check compact transport against real PDF geometry and sealed traces."""
import json

import pytest

from backend.services.reading_source_trial import _EDIT, _READ, _REVIEW, _VERIFY, _audit, _run
from backend.services.reading_source_wire import compact, _split
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf, _TEST_QUOTE
from backend.tests.test_reading_source_trial import draft


def test_compact_trial_seals_expanded_citations(tmp_path):
    pdf = _demo_pdf(tmp_path, context_repetitions=0)
    roles = []

    def transport(prompt, schema, role):
        roles.append(role)
        data = json.loads(prompt)
        assert _TEST_QUOTE in data["source"][0]["spans"]["S1"]
        assert str(pdf) not in prompt
        if role == "read":
            result = draft()
            result["notes"][0].pop("citations")
            result["notes"][0]["spans"] = ["S1"]
            return json.dumps(result)
        assert data["notes"][0]["spans"] == ["S1"] and "findings" not in data
        assert "citations" not in data["notes"][0]
        return json.dumps(dict(checks=[dict(source="S1", cover="direct", target=key, status="faithful",
                                            reason="Source supports this claim") for key in data["notes"][0]["sentences"]]))

    ask = compact(transport)
    result = _run(pdf, 1, 1, "en", ask, ask)
    assert roles == ["read", "review", "verify"]
    assert result["status"] == "candidate", result.get("issue")
    assert result["edition"]["edits"][0]["citations"] == [dict(page=1, quote=_TEST_QUOTE)]


@pytest.mark.parametrize("spans", [[0], [-1], [True], ["S2"], ["S1", "S1"], "S1"])
def test_foreign_or_invalid_span_rejected(spans):
    note = dict(title="Topic", body_md="Claim", spans=spans, thesis=[])
    ask = compact(lambda *_: json.dumps(dict(notes=[note])))
    with pytest.raises(ValueError):
        ask(_READ, dict(source=[dict(page=5, text="Evidence")]))


def test_targeted_patch_never_rewrites_untouched_notes():
    text = "Primary evidence."
    before = dict(title="Title", body_md="Claim", citations=[dict(page=7, quote=text)], thesis=[])
    data = dict(source=[dict(page=7, text=text)], notes=[before, before],
                findings=[dict(note=2, unit="N2T", reason="Missing", page=7, quote=text, status="omission")])
    from backend.services.reading_source_fields import apply_patches
    after = dict(unit="N2T", text="New title")
    def repair(patches):
        ask = compact(lambda *_: json.dumps(dict(patches=patches)))
        return apply_patches(data["notes"], data["findings"], json.loads(ask(_EDIT, data)))
    assert repair([after]) == [before, dict(before, title="New title")]
    with pytest.raises(ValueError):
        repair([after, after])


def test_span_round_trip_keeps_punctuation_and_headings():
    text = "1. A title? A sentence with e.g. a name! Another example. Últim fragment."
    assert " ".join(_split(text)) == text


def test_verdict_needs_actual_citations_and_all_current_claims():
    a = "The road may close in winter when it snows."
    b = "There is no scheduled service in the afternoon."
    source = [dict(page=91, text=a), dict(page=92, text=b)]
    notes = [dict(title="Conditions", body_md="Pot tancar. Depèn de la neu.", thesis=[],
                  citations=[dict(page=91, quote=a)]),
             dict(title="Hours", body_md="Sense servei a la tarda.", thesis=[],
                  citations=[dict(page=92, quote=b)])]
    checks = [dict(cover="direct", target=key, source=ref, status="faithful", reason="Matches")
              for key, ref in [("N1S1", "S1"), ("N1S2", "S1"), ("N2S1", "S2"), ("N1T", "S1"), ("N2T", "S2")]]
    ask = compact(lambda *_: json.dumps(dict(checks=checks)))
    data = dict(source=source, notes=notes)
    result = json.loads(ask(_REVIEW, data))
    assert result["checks"][1]["evidence"] == "Depèn de la neu."
    assert _audit(result, {91: a, 92: b}, notes) == []
    for bad in ("S2", "91", "N1S2"):
        checks[0]["source"] = bad
        with pytest.raises(ValueError):
            ask(_REVIEW, data)
    checks.pop(0)
    with pytest.raises(ValueError, match="Unchecked"):
        ask(_REVIEW, data)


@pytest.mark.parametrize("role", [_REVIEW, _VERIFY], ids=["review", "verify"])
def test_native_and_local_contracts_bind_to_current_reading(role):
    from jsonschema import Draft202012Validator
    from unittest.mock import Mock

    from backend.domains.agent.structured_output import constrain_output

    pages = {9: "Una planta creix.", 10: "Necessita llum."}
    notes = [dict(title="Context", body_md=text, thesis=[], citations=[dict(page=p, quote=text)])
             for p, text in pages.items()]
    data = dict(source=[dict(page=p, text=t) for p, t in pages.items()], notes=notes)
    if role == _VERIFY:
        data["original"] = [dict(notes[0], body_md="Primer. Segon. Tercer.")]
    first = dict(cover="direct", target="N1S1", source="S1", status="faithful", reason="Coincideix")
    second = dict(cover="N2S1", target="N1S1", source="S2", status="elsewhere", reason="A l'altra nota")
    answer = dict(checks=[first, second, dict(first, target="N1T"), dict(second, target="N2T", cover="direct", status="faithful"),
                          dict(second, target="N2S1", cover="direct", status="faithful")])
    schemas = []

    def transport(prompt, schema, _role):
        bound = Mock()
        constrain_output(bound, "openai", schema)
        wire = bound.bind.call_args.kwargs["response_format"]
        assert wire["type"] == "json_schema" and wire["json_schema"]["strict"]
        schemas.append(Draft202012Validator(wire["json_schema"]["schema"]))
        return json.dumps(answer)

    ask = compact(transport)
    result = json.loads(ask(role, data))
    assert _audit(result, pages, notes) == []
    assert "from_note" not in result["checks"][0]
    cross = result["checks"][1]
    assert (cross["status"], cross["from_note"], cross["note"]) == ("elsewhere", 1, 2)
    schema = schemas[0]
    schema.validate(answer)
    for invalid in [dict(cover="direct", target=pages[10]), dict(cover="direct", target="N1S2"), dict(source="S3"),
                    dict(cover="N3T"), dict(status="elsewhere:N3"), dict(from_note=2)]:
        answer["checks"][1] = {**second, **invalid}
        assert not schema.is_valid(answer)
        with pytest.raises(ValueError):
            ask(role, data)
    # These use valid IDs but make an invalid claim about how they relate.
    for invalid in [dict(source="S1"), dict(cover="N1T")]:
        answer["checks"][1] = {**second, **invalid}
        schema.validate(answer)
        with pytest.raises(ValueError):
            ask(role, data)
    # Rebuild the contract on every call, even when reusing one transport.
    data["notes"] = notes[:1]
    data["source"] = data["source"][:1]
    answer["checks"] = [first, dict(first, target="N1T")]
    ask(role, data)
    assert not schemas[-1].is_valid(dict(checks=[second]))
    assert not schemas[-1].is_valid(dict(checks=[dict(first, status="elsewhere:N1")]))


@pytest.mark.parametrize("status", ["uncertain", "contradiction", "omission", "optional"])
def test_format_cannot_upgrade_a_semantic_finding(status):
    notes = draft()["notes"]
    source = [dict(page=1, text=_TEST_QUOTE)]
    check = dict(cover="direct", target="N1S1", source="S1", status="faithful", reason="Supported")
    finding = dict(check, status=status, reason="Additional finding")
    extra = [dict(check, target=k) for k in ("N1T", "N1Y1", "N1Y2", "N1Y3", "N1Y4")]
    ask = compact(lambda *_: json.dumps(dict(checks=[check, finding, *extra])))
    result = json.loads(ask(_REVIEW, dict(source=source, notes=notes)))
    assert result["checks"][1]["status"] == status
    if status == "uncertain":
        with pytest.raises(ValueError, match="^Uncertain review$"):
            _audit(result, {1: _TEST_QUOTE}, notes)
        result["checks"].append(dict(result["checks"][0], quote="Absent from this page"))
        with pytest.raises(ValueError, match="Unbound or ambiguous source span"):
            _audit(result, {1: _TEST_QUOTE}, notes)
    else:
        repairs = _audit(result, {1: _TEST_QUOTE}, notes)
        assert [row["status"] for row in repairs] == ([] if status == "optional" else [status])


def test_compact_repair_schema_limits_edit_to_disputed_line(tmp_path):
    pdf = _demo_pdf(tmp_path, context_repetitions=0)
    roles = []
    original = draft()["notes"][0]["thesis"][0]

    def transport(prompt, schema, role):
        data = json.loads(prompt)
        roles.append(role)
        if role == "read":
            note = draft()["notes"][0]
            del note["citations"]
            note.update(spans=["S1"])
            note["thesis"][0] = "This was never highlighted."
            return json.dumps(dict(notes=[note]))
        if role == "edit":
            assert data["targets"] == ["N1Y1"]
            assert schema["properties"]["patches"]["items"]["properties"]["unit"]["enum"] == ["N1Y1"]
            return json.dumps(dict(patches=[dict(unit="N1Y1", text=original)]))
        pairs = data["notes"][0]["sentences"]
        assert "findings" not in data and "N1T" in pairs
        return json.dumps(dict(checks=[
            dict(cover="direct", target=key, source="S1", reason="Compared with the source",
                 status="contradiction" if key == "N1Y1" and text != original else "faithful")
            for key, text in pairs.items()]))

    ask = compact(transport)
    result = _run(pdf, 1, 1, "en", ask, ask)
    assert roles == ["read", "review", "edit", "review", "verify"]
    assert result["status"] == "candidate", result.get("issue")


def test_planned_path_recovers_after_final_veto_without_leaking_judgments(tmp_path, monkeypatch):
    from backend.services import reading_source_trial as trial

    observed = []
    classify = trial.classify

    def trace(*args, **kwargs):
        observed.append((set(kwargs["disputed"]), set(kwargs["flagged"])))
        return classify(*args, **kwargs)

    monkeypatch.setattr(trial, "classify", trace)
    pdf = _demo_pdf(tmp_path, context_repetitions=0)
    roles = []

    def transport(prompt, schema, role):
        roles.append(role)
        data = json.loads(prompt)
        if role == "inventory":
            assert "notes" not in data and "inventory" not in data
            return json.dumps(dict(ideas=[dict(claim="A citation", context="Across lines", spans=["S1"])]))
        if role == "read":
            assert data["inventory"][0]["spans"] == ["S1"]
            note = draft()["notes"][0]
            del note["citations"]
            note.update(spans=["S1"], title="Citation highlights")
            return json.dumps(dict(notes=[note]))
        if role == "edit":
            assert data["targets"] == ["N1T"]
            return json.dumps(dict(patches=[dict(unit="N1T", text="Persistent citation highlights")]))
        if role == "verify":
            assert not {"inventory", "findings", "targets"} & data.keys()
        return json.dumps(dict(checks=[
            dict(cover="direct", target=key, source="S1", reason="Compared with the source",
                 status="contradiction" if key == "N1T" and role == "verify" and roles.count("verify") == 1
                 else "faithful_recheck" if role == "review" and roles.count("review") == 1
                 else "faithful") for key in data["notes"][0]["sentences"]]))

    ask = compact(transport)
    result = _run(pdf, 1, 1, "en", ask, ask, planned=True)
    assert observed[0][0] == set() and "N1T" in observed[0][1]
    assert observed[1] == ({1}, observed[0][1])
    assert len(result["risk_audits"]) == 2
    assert "N1T" in result["risk_shadow"]["mandatory"]
    assert roles == ["inventory", "read", "review", "verify", "edit", "review", "verify"]
    assert result["status"] == "candidate" and result["anchors"] == [[1]]
    assert result["repairs"] == 1 and "quarantine" not in result


def test_inventory_must_bind_to_current_source_and_one_note():
    from backend.services.reading_source_recovery import INVENTORY, anchors

    source = [dict(page=1, text="Evidence."), dict(page=2, text="Further detail.")]
    idea = dict(claim="Change", context="Limited", spans=["S1", "S2"])
    ask = compact(lambda *_: json.dumps(dict(ideas=[idea])))
    ideas = json.loads(ask(INVENTORY, dict(source=source)))["ideas"]
    with pytest.raises(ValueError, match="Missing idea evidence"):
        anchors(ideas, [dict(citations=[c]) for c in ideas[0]["citations"]])
    for ids in ([], ["S3"], ["S1", "S1"]):
        idea["spans"] = ids
        with pytest.raises(ValueError):
            ask(INVENTORY, dict(source=source))


def test_output_budget_accounts_for_links_text_and_repeated_citations():
    from backend.services.reading_source_wire import _panels

    fields = {f"N1S{i}": (1, "short") for i in range(13)}
    fields["N1S0"] = (1, "x" * 241)
    panels = list(_panels(fields, links=[dict(note=1), dict(note=1)]))
    assert [len(p) for p in panels] == [7, 6]
    assert [key for p in panels for key in p] == list(fields)
    assert [len(p) for p in _panels(fields)] == [8, 5]
    dense = [dict(citations=[{}] * 24)]
    assert [len(p) for p in _panels(fields, notes=dense)] == [6, 6, 1]


def test_oversized_late_field_abstains_before_any_request():
    text = "One small statement."
    notes = [dict(title="Short", body_md=text, thesis=[], citations=[dict(page=1, quote=text)])
             for _ in range(6)]
    notes[-1]["title"] = "Very long title " * 400
    ask = compact(lambda *_: pytest.fail("No partial paid dispatch"))
    with pytest.raises(ValueError, match="output budget"):
        ask(_REVIEW, dict(source=[dict(page=1, text=text)], notes=notes))


def test_cross_panel_coverage_is_supplemental_and_proposals_block():
    from copy import deepcopy

    notes = [dict(title=f"Topic {i}", body_md="A short observation.", thesis=[],
                  citations=[dict(page=i, quote=f"Observation {i}.")]) for i in range(1, 6)]
    original = deepcopy(notes)
    data = dict(notes=notes, source=[dict(page=i, text=f"Observation {i}.") for i in range(1, 6)])
    pages = {r["page"]: r["text"] for r in data["source"]}
    cross = dict(target="N1S1", cover="N5T", source="S5", status="elsewhere", reason="Also covered")
    missing = False

    def transport(prompt, schema, role):
        keys = json.loads(prompt)["check_units"]
        rows = [dict(target=k, cover="direct", source="S" + k[1], status="faithful", reason="Direct")
                for k in keys if not (missing and k == "N1S1")]
        if "N1S1" in keys:
            assert "N5T" not in keys
            rows.append(cross)
        return json.dumps(dict(checks=rows))

    def run():
        return json.loads(compact(transport)(_REVIEW, data))

    assert _audit(run(), pages, notes) == []
    missing = True
    with pytest.raises(ValueError, match="Unchecked"):
        run()
    missing = False
    cross.update(cover="direct", status="proposed")
    result = run()
    proposal = next(c for c in result["checks"] if c["status"] == "proposed")
    assert (proposal["unit"], proposal["page"], proposal["quote"]) == ("N1S1", 5, "Observation 5.")
    with pytest.raises(ValueError, match="Uncertain"):
        _audit(result, pages, notes)
    cross.update(source="S1")
    with pytest.raises(ValueError, match="Already cited"):
        run()
    assert notes == original
