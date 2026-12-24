import pytest

from calibrate_semantic_review import attribution_gaps, calibrate, fingerprint, paired_gaps


def test_distinguish_named_commentator_from_subject():
    variant = "Marta Rius exposa que Pons respon al debat."
    args = {"headings": {"Marta Rius"}, "names": {"Pons"}}
    assert list(attribution_gaps(variant, "Pons respon al debat.", **args))
    assert not list(attribution_gaps(variant, variant, **args))
    assert not list(attribution_gaps("Un altre text.", "Pons respon al debat.", **args))


def test_both_qualifiers_require_local_source_evidence():
    draft = "Les mesures aprovades i aplicades tenen efectes."
    body = "Les mesures aprovades tenen efectes."
    source = "Les mesures aprovades i aplicades canvien la situació."
    assert list(paired_gaps(draft, body, source))
    assert not list(paired_gaps(draft, draft, source))
    assert not list(paired_gaps(draft, body, "Les mesures aprovades i proposades."))


def test_new_flag_does_not_disappear_on_unchanged_note():
    edition = dict(edits=[dict(pages=[4], body_md="Nota.", citations=[], attributions=[])])
    digest = fingerprint(edition)
    checks = dict(issues=[], edition_hash=digest)
    history = [dict(findings={}), dict(edition_hash=digest, findings={"4": "Review"})]
    result = dict(edition=edition, history=history, checks=checks, clean=False)
    output = calibrate(dict(running_heads=[]), result, {}, {4: "Nota."})
    assert output["needs_review"] and output["review"][0]["new_on_unchanged_text"]
    assert not output["automatic_approval"]
    edition["edits"][0]["body_md"] = "Changed."
    with pytest.raises(ValueError, match="Stale audit"):
        calibrate(dict(running_heads=[]), result, {}, {4: "Nota."})
