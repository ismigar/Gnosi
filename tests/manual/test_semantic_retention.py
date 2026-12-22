from copy import deepcopy
import json

import pytest

from calibrate_semantic_review import fingerprint
from quater_replay import consolidate
from semantic_retention import apply_reviews, verified_snapshot

SPAN = dict(page=8, quote="Only during winter.")
NOTE = dict(pages=[8], replaces=[1], body_md="It happens.", citations=[], attributions=[])
PRIOR = dict(edition=dict(edits=[NOTE], answer=dict(summary="Seasonal.")), review_pages=[8])
ROW = dict(page=8, text="Only during winter.", why="Required season", ids=[1])
PACKET = dict(notes=[ROW], summary={})


def checked(edition):
    return dict(edition_hash=fingerprint(edition), issues=[], notes=[])


@pytest.mark.parametrize("records", [
    [], [ROW, ROW], [dict(ROW, page=5)], [dict(ROW, ids=[True])],
    [dict(ROW, quotes=["Invented"])], [dict(ROW, why="")],
])
def test_review_needs_complete_bound_evidence(records):
    with pytest.raises(ValueError):
        apply_reviews(PRIOR, dict(PACKET, notes=records), [SPAN])


def test_reject_stale_or_failed_checks_and_lost_conditions():
    edition, _ = apply_reviews(PRIOR, PACKET, [SPAN])
    for failure in (dict(issues=["unsupported"]), dict(edition_hash="old"),
                    dict(notes=[dict(review_status="pending")])):
        with pytest.raises(ValueError):
            verified_snapshot(PRIOR, PACKET, [SPAN], edition, lambda e: dict(checked(e), **failure))
    edited = deepcopy(edition)
    edited["edits"][0]["body_md"] = "During winter."
    with pytest.raises(ValueError):
        verified_snapshot(PRIOR, PACKET, [SPAN], edited, checked)
    assert NOTE["body_md"] == "It happens."


def test_consolidation_cannot_reuse_review_when_condition_or_evidence_is_lost():
    edition, _ = apply_reviews(PRIOR, PACKET, [SPAN])
    reviewed = json.loads(json.dumps(verified_snapshot(PRIOR, PACKET, [SPAN], edition, checked)))
    first = consolidate(reviewed, [], {}, lambda _: [], checked)
    reviewed = json.loads(json.dumps(first))
    stale = deepcopy(reviewed)
    stale["edition"]["edits"][0]["body_md"] = "It always happens."
    with pytest.raises(ValueError):
        consolidate(stale, [], {}, lambda _: [], checked)
    note = edition["edits"][0]
    candidates = {8: [(dict(note, body_md="It always happens."), dict(tag="wrong")),
                      (dict(note, citations=[]), dict(tag="lost"))]}
    result = consolidate(reviewed, [dict(page=8)], candidates, lambda _: [], checked)
    assert result["pending"] == [8] and result["edition"] == edition
    assert len(result["audit"][0]["rejected"]) == 2


def test_decision_hash_survives_mixed_width_page_numbers():
    prior = deepcopy(PRIOR)
    prior["edition"]["edits"].append(dict(NOTE, pages=[10], replaces=[2]))
    packet = dict(PACKET, notes=[ROW, dict(ROW, page=10, ids=[2])])
    spans = [SPAN, dict(SPAN, page=10)]
    edition, _ = apply_reviews(prior, packet, spans)
    result = verified_snapshot(prior, packet, spans, edition, checked)
    assert fingerprint(result) == fingerprint(json.loads(json.dumps(result)))
