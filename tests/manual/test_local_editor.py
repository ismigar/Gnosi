import pytest

from local_editor import controls, fingerprint, review
from editorial_proposals import proposal


def test_controls_reject_constant_approval():
    with pytest.raises(ValueError):
        controls(lambda _: "YES")


def test_attribution_preserves_surrounding_claims():
    body = "Com diu en Marc, «Nothing moves» i res no canvia. Té altres obres."
    reason = "Limita l’atribució a Marc a «Nothing moves». «Nothing changes» és una interpretació, no una cita."
    assert proposal(body, reason, []) == (
        "Com diu en Marc, «Nothing moves». «Nothing changes» és una interpretació. Té altres obres.")


def trial(response="YES", reason="", protected="", invalid=False):
    note = dict(pages=[1], body_md="La casa és gran.", citations=[])
    prior = dict(edition=dict(edits=[note]), review_pages=[1],
                 audit=[dict(page=1, issues=[], line=protected)])
    archive = dict(issues=[dict(page=1, reason=reason)]) if reason else {}

    def check(e):
        issues = ["invalid"] if invalid and e != prior["edition"] else []
        return dict(issues=issues, edition_hash=fingerprint(e))

    return review(prior, [dict(page=1, quote="La casa gran té finestres petites.")], archive,
                  lambda _: response, lambda e, p, b, ids: dict(edits=[dict(note, body_md=b)]), check)


def test_positive_local_result_never_publishes():
    value = trial(reason="Cal precisar que la casa té finestres petites.")
    assert value["review_pages"] == [] and value["decisions"]["1"]["changed"]
    assert not value["automatic_approval"]


@pytest.mark.parametrize("reply", ["NO", "YES but", "", "yes"])
def test_uncertain_reply_stays_pending(reply):
    assert trial(reply)["review_pages"] == [1]


def test_no_unaddressed_findings_or_failed_checks():
    assert trial(reason="Actua ara.")["review_pages"] == [1]
    result = trial(reason="Cal precisar que la casa té finestres petites.", invalid=True)
    assert result["review_pages"] == [1] and result["edition"]["edits"][0]["body_md"] == "La casa és gran."
    assert trial(reason="Cal precisar que la casa té finestres petites.", protected="Missing")["review_pages"]
