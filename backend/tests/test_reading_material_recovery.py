from copy import deepcopy

import pytest

from backend.services.reading_material_recovery import canonical_hash, recover


def fixture():
    origin = {"segments": [{"locator": {"page": 1}, "text": "first and second"}]}
    edition = dict(origin_hash=canonical_hash(origin), edits=[dict(body_md=s, citations=[]) for s in ("A.", "B.")])
    units = [dict(ideas=[t], text=t, positions=[i], citations=[dict(page=1, quote=t)])
             for i, t in enumerate(("first", "second"))]
    return edition, origin, dict(before=canonical_hash(edition), required=["first", "second"], units=units)


def validate(value):
    return dict(edition_hash=canonical_hash(value), issues=[], lost=[], automatic_approval=False)


def test_select_variant_and_isolate_loss_without_mutating_source():
    edition, origin, plan = fixture()
    before = deepcopy(edition)
    unit = plan["units"][0]
    unit["alternatives"] = [dict(unit, text="restored")]

    def check(value):
        return dict(validate(value), lost=["old"] if "second" in value["edits"][1]["body_md"] else [])

    result = recover(edition, origin, plan, check, lambda edit: "pending" if "first" in edit["body_md"] else "")
    assert edition == before and not result["automatic_approval"]
    assert [e["body_md"] for e in result["edition"]["edits"]] == ["A. restored", "B."]
    assert result["draft"]["edits"][1]["body_md"] == "B. second"
    assert result["rejected"][1]["lost"] == ["old"]
    assert result["validation"]["edition_hash"] == canonical_hash(result["edition"])


@pytest.mark.parametrize("defect", ["source", "duplicate", "stale", "claim", "approval", "unbound", "length"])
def test_fail_closed(defect):
    edition, origin, plan = fixture()
    unit = plan["units"][0]
    if defect == "source":
        unit["citations"][0]["quote"] = "missing"
    if defect == "duplicate":
        plan["units"].append(unit)
    if defect == "stale":
        edition["edits"].reverse()
    if defect == "claim":
        plan["required"].append("missing")
    if defect == "length":
        unit["text"] = "a" * 1250
        result = recover(edition, origin, plan, validate, lambda edit: "")
        assert result["attempts"][0]["status"] == "length"
        assert result["edition"]["edits"][0] == edition["edits"][0]
        return

    def check(value):
        row = validate(value)
        if defect == "approval":
            row["automatic_approval"] = True
        if defect == "unbound":
            row["edition_hash"] = "stale"
        return row

    with pytest.raises(ValueError):
        recover(edition, origin, plan, check, lambda edit: "")


def test_never_replace_a_newly_inserted_span():
    edition, origin, plan = fixture()
    plan["units"][0].update(replace="A", text="AB")
    plan["units"][1].update(replace="AB", text="C", positions=[0])
    with pytest.raises(ValueError, match="original"):
        recover(edition, origin, plan, validate, lambda edit: "")


def test_reject_ambiguous_match_created_at_replacement_boundary():
    edition, origin, plan = fixture()
    edition["edits"][0]["body_md"] = "BAA"
    plan["before"] = canonical_hash(edition)
    plan["units"][0].update(replace="B", text="A")
    plan["units"][1].update(replace="AA", text="C", positions=[0])
    with pytest.raises(ValueError, match="Stale replacement"):
        recover(edition, origin, plan, validate, lambda edit: "")
