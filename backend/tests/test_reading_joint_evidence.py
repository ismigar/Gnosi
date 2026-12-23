"""Simulated source-only judgments. No live model or archived labels."""
import json

import pytest
from jsonschema import validate

from backend.services.reading_source_trial import UncertainReview, _REVIEW, _VERIFY, _audit
from backend.services.reading_source_wire import compact

A = "The canal is open."
B = "The road is closed."
CLAIM = A + " " + B


def split():
    return [dict(part=A + " ", spans=["S1"]), dict(part=B, spans=["S2"])]


def bundled():
    return [dict(part=CLAIM, spans=["S2", "S1"])]


def exercise(source, *, role=_REVIEW, cross=None, second=B, extra=()):
    pages = {1: A, 2: second}
    citations = [dict(page=i, quote=text) for i, text in pages.items()]
    notes = [dict(title="Road", body_md=A, thesis=[], citations=citations[:1]),
             dict(title="Transport", body_md=A, thesis=[CLAIM], citations=citations)]
    data = dict(notes=notes, source=[dict(page=i, text=t) for i, t in pages.items()])
    if role == _VERIFY:
        data["original"] = notes

    def transport(prompt, schema, phase):
        packet = json.loads(prompt)
        checks = [dict(target=k, cover="direct", source=source if k == "N2Y1" else "S1",
                       status="faithful", reason="Source support") for k in packet["check_units"]]
        if cross is not None:
            checks.append(dict(target="N1T", cover="N2Y1", source=cross, status="elsewhere",
                               reason="Topic covered jointly"))
        for status in extra:
            checks.append(dict(target="N2Y1", cover="direct", source="S2",
                               status=status, reason="Other finding"))
        raw = dict(checks=checks)
        validate(raw, schema)
        return json.dumps(raw)

    raw = json.loads(compact(transport)(role, data))
    return raw, pages, notes


@pytest.mark.parametrize("role", [_REVIEW, _VERIFY], ids=["review", "verify"])
@pytest.mark.parametrize("mapping", [split, bundled])
def test_joint_support_restores_all_pages_and_preserves_full_mapping(role, mapping):
    raw, pages, notes = exercise(mapping(), role=role, cross=mapping())
    assert _audit(raw, pages, notes) == []
    joint = next(c["joint"] for c in raw["checks"] if c["unit"] == "N2Y1")
    assert "".join(row["part"] for row in joint) == CLAIM
    assert {c["quote"] for row in joint for c in row["citations"]} == {A, B}
    pages[2] += B
    with pytest.raises(ValueError, match="ambiguous"):
        _audit(raw, pages, notes)


@pytest.mark.parametrize("mapping", [
    [], [dict(part=A, spans=["S1", "S2"])], list(reversed(split())),
    [dict(part=CLAIM, spans=[])], [dict(part=CLAIM, spans=["S1", "S1"])],
    [dict(part=CLAIM, spans=["S1"])],
])
def test_missing_repeated_or_incomplete_witnesses_fail(mapping):
    with pytest.raises(ValueError):
        exercise(mapping)


@pytest.mark.parametrize("cross", ["S1", "S2", bundled()])
def test_subset_or_changed_clause_mapping_cannot_confirm_cross_note(cross):
    with pytest.raises(UncertainReview, match="Unconfirmed"):
        _audit(*exercise(split(), cross=cross))


def test_joint_mapping_cannot_override_conflicting_or_uncertain_checks():
    with pytest.raises(UncertainReview):
        _audit(*exercise(split(), second="The road is not closed."))
    swapped = split()
    swapped[0]["spans"], swapped[1]["spans"] = ["S2"], ["S1"]
    with pytest.raises(UncertainReview):
        _audit(*exercise(swapped))
    with pytest.raises(UncertainReview):
        _audit(*exercise(split(), extra=["uncertain"]))
    assert _audit(*exercise(split(), extra=["contradiction"]))[0]["status"] == "contradiction"


def test_recheck_each_member_against_current_note():
    raw, pages, notes = exercise(split())
    notes[1]["citations"].pop()
    with pytest.raises(ValueError, match="Unbound joint"):
        _audit(raw, pages, notes)


def test_joint_support_preserves_condition_veto():
    with pytest.raises(UncertainReview, match="Joint evidence conflict"):
        _audit(*exercise(split(), second="The road is closed only if it snows."))


def test_changed_order_within_one_joint_set_does_not_change_binding():
    cross = bundled()
    cross[0]["spans"].reverse()
    assert _audit(*exercise(bundled(), cross=cross)) == []


@pytest.mark.parametrize("second", ["The road is not closed.", "The road is closed only if it snows."])
def test_one_bundled_part_cannot_mask_a_conflict_in_the_second_assertion(second):
    with pytest.raises(UncertainReview, match="Joint evidence conflict"):
        _audit(*exercise(bundled(), second=second))


def test_coordinated_predicates_are_checked_inside_one_part():
    from backend.services.reading_joint_evidence import conflicts

    text = "The canal is open and the road is closed."
    row = dict(part=text, citations=[dict(page=1, quote=A), dict(page=2, quote=B)])
    check = dict(unit="N1S1", evidence=text, joint=[row])
    assert not conflicts(check)
    row["citations"][1]["quote"] = "The road is not closed."
    assert conflicts(check)
