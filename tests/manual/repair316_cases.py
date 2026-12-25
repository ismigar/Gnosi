from copy import deepcopy

import pytest

from backend.domains.llm_wiki.editorial_restoration import Evidence, audit_recovery, propose
from repair316 import edited, fingerprint, new_gaps, reconcile

TEXT = "La població disminueix un 12 %."
CITE = dict(segment_id="a", quote=TEXT, locator={"page": 1})
NOTE = dict(title="Població", body_md="La població varia.", source_segment_id="a", citations=[CITE])
TOOLS = Evidence([dict(segments=[dict(id="a", text=TEXT, locator={"page": 1})])])


@pytest.mark.parametrize("support,coverage", [("unsupported", "missing"), ("uncertain", "partial"),
                                               ("supported", "contradiction"), ("supported", "present")])
def test_no_repair_without_independent_source_and_gap(support, coverage):
    assert propose([NOTE], 0, TEXT, TEXT, TOOLS, "ca", support=support, coverage=coverage)[0] is None


def test_audit_catches_changed_number_and_collateral_deletion():
    def append(text):
        return dict(NOTE, body_md=NOTE["body_md"] + " " + text)
    assert not audit_recovery(NOTE, append(TEXT), TEXT, TEXT, TOOLS)
    wrong = TEXT.replace("12", "21")
    assert audit_recovery(NOTE, append(wrong), wrong, TEXT, TOOLS) == "source_conflict"
    assert audit_recovery(NOTE, dict(NOTE, body_md=TEXT), TEXT, TEXT, TOOLS) == "changed_context"


def test_invalidated_prior_receipt_blocks_even_with_new_literal():
    before = dict(inventory=[dict(id="a", status="prior_review"), dict(id="b", status="unverified")])
    after = dict(inventory=[dict(id="a", status="unverified"), dict(id="b", status="literal")])
    assert new_gaps(before, after) == ["a"]
    after["inventory"].reverse()
    with pytest.raises(ValueError):
        new_gaps(before, after)


def test_correction_is_bound_to_source_and_original():
    original = dict(edits=[dict(body_md="Old.", citations=[CITE])])
    expected = dict(edits=[dict(body_md=TEXT, citations=[CITE], reason="verified")])
    fix = dict(before=fingerprint(original), after=fingerprint(expected), old="Old.", new=TEXT, reason="verified",
               source=CITE)
    data = dict(edition=deepcopy(original))
    assert edited(data, fix) == expected
    assert data["edition"] == original
    with pytest.raises(ValueError):
        edited(data, dict(fix, new="Wrong."))


def test_unresolved_sibling_keeps_warning_open():
    def claim(uid):
        return dict(reading="a", warning="w", pos=0, idea=uid, verdict="missing", diagnosis="omission",
                    source=dict(quote=TEXT, support="supported"), text=TEXT)
    checks = dict(issues=[], automatic_approval=False, notes=[dict(NOTE, body_md=TEXT)], edition_hash=fingerprint({}))
    args = ([claim(1), claim(2)], {("a", "w")}, dict(checks=checks), {}, checks, [dict(idea=1, pos=0, result="proposed")])
    report, = reconcile(*args)
    assert report["recovered"] == [1] and report["gaps"][0]["idea"] == 2 and not report["automatic_approval"]
    checks["issues"].append("unsupported")
    with pytest.raises(ValueError):
        reconcile(*args)


def test_other_destination_cannot_clear_a_contradiction():
    row = dict(reading="a", warning="first", pos=0, idea="x", verdict="present", anchor=NOTE["body_md"],
               diagnosis="possible_reformulation", source=dict(support="supported"))
    contrary = dict(row, warning="other", pos=1, verdict="contradiction", diagnosis="ambiguous")
    checks = dict(issues=[], automatic_approval=False, notes=[NOTE, NOTE], edition_hash=fingerprint({}))
    result = reconcile([row, contrary], {("a", "first"), ("a", "other")}, dict(checks=checks), {}, checks, [])
    assert [r["gaps"][0]["idea"] for r in result] == ["x", "x"]
