"""No inference. External decisions are synthetic and cannot authorize publication."""
from copy import deepcopy
from decimal import Decimal

import pytest

from backend.domains.llm_wiki.editorial_agent import Simulation, review
from backend.domains.llm_wiki.editorial_evidence import Evidence, severity
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.tests.test_resource_reading_improvements import setup, attach_reviewer, _audit


def sample():
    text = "The river flows south. The lake is deep."
    origins = [{"segments": [dict(id="a", locator={"page": 2}, text=text + " Another"),
                             dict(id="b", locator={"page": 3}, text="passage ends here.")]}]
    draft = dict(title="Water", body_md=text, citations=[dict(segment_id="a", quote=text)])
    note = dict(draft, body_md="The river flows south.")
    return origins, [draft], [note]


def test_shadow_checkpoint_keeps_live_result_separate():
    reader, _, checkpoints = setup(count=4)
    attach_reviewer(reader, _audit)
    result, _ = reader.run()
    report = checkpoints["new", "semantic-state"]["editorial_shadow"]
    assert report["inventory"] and not report["automatic_approval"]
    assert report["mode"] == "local" and "editorial_shadow" not in result


def test_local_restore_and_changed_source():
    origins, drafts, notes = sample()
    copy = deepcopy(notes)
    report = review(origins, drafts, notes, "en")
    assert report["cases"][0]["status"] == "needs_audit"
    assert report["inventory"][1]["status"] == "unverified"
    assert notes == copy and review(origins, drafts, notes, "en", previous=report) == report
    report["cases"].clear()
    assert review(origins, drafts, notes, "en", previous=report)["cases"]
    origins[0]["segments"][0]["text"] = "New edition."
    changed = review(origins, drafts, notes, "en", previous=report)
    assert changed["identity"] != report["identity"]
    assert changed["cases"][0]["severity"] == "block"
    assert severity("style") == "notice" and severity("unknown") == "risk"


def test_context_is_not_evidence_or_another_book():
    origins, _, notes = sample()
    origins.append(dict(segments=[dict(id="z", locator={"page": 3}, text="passage elsewhere.")]))
    tools = Evidence(origins)
    assert tools.neighbours("a") == [[3, "passage ends here."]]
    assert [r["segment"] for r in tools.search("a", "passage")] == ["b"]
    assert tools.issue(dict(notes[0], citations=[dict(segment_id="a", quote="passage")])) == "citation"
    origins.append(origins[0])
    with pytest.raises(ValueError):
        Evidence(origins).passage("a")


def test_budget_escalation_veto_and_no_duplicate_charge():
    origins, drafts, notes = sample()
    notes[0]["claim_findings"] = {"body_md": {}}

    def run(sim):
        return review(origins, [], notes, "en", simulation=sim)["cases"][0]

    low = run(Simulation({}))["requests"][0]
    replies = {low: dict(estimate=Decimal(".01"), action="escalate", reason="uncertain")}
    high = run(Simulation(replies, Decimal(".01")))["requests"][1]
    proposal = drafts[0]["body_md"]
    replies[high] = dict(estimate=Decimal(".02"), proposal=proposal)
    audit = canonical_hash([high, "independent", proposal])
    replies[audit] = dict(estimate=Decimal(".01"), approved=False)
    assert run(Simulation(replies, Decimal(".01")))["status"] == "open"
    assert run(Simulation(replies, Decimal(".03")))["status"] == "needs_audit"
    sim = Simulation(replies, Decimal(".04"))
    assert run(sim)["status"] == run(sim)["status"] == "rolled_back"
    assert sim.used == Decimal(".04")
    replies[audit]["approved"] = True
    assert run(Simulation(replies, Decimal(".04")))["status"] == "simulated"
    replies[high]["proposal"] = "Invented replacement."
    assert run(Simulation(replies, Decimal(1)))["veto"] == "unsafe_change"
    assert notes[0]["body_md"] == "The river flows south."


def test_forbidden_source_does_not_consume_a_simulation_and_caps_investigation():
    origins, drafts, notes = sample()
    conflict = dict(notes[0], citations=[dict(segment_id="a", quote="The river", locator={"page": 7})])
    report = review(origins, drafts, [conflict] + notes * 10, "en", simulation=Simulation({}))
    assert report["cases"][0]["code"] == "locator" and "requests" not in report["cases"][0]
    assert sum(c["status"] == "deferred" for c in report["cases"]) == 2
    assert not report["automatic_approval"]
    for invalid in ("-1", "NaN", "Infinity"):
        with pytest.raises(ValueError):
            Simulation({}, Decimal(invalid))


def test_unmapped_claim_cannot_be_dropped_or_inferred_from_another_page():
    origins, drafts, notes = sample()
    notes[0]["citations"] = [dict(segment_id="b", quote="passage ends here.")]
    report = review(origins, drafts, notes, "en")
    assert len(report["unmapped"]) == 2
    assert all(not idea["retained"] for idea in report["inventory"])


def test_surgical_sentence_change_still_requires_verification():
    from backend.domains.llm_wiki.editorial_agent import verify

    origins, drafts, _ = sample()
    tools = Evidence(origins)
    notes = [dict(drafts[0], body_md="The river flows south. The lake is shallow.")]
    assert verify(notes, 0, drafts[0]["body_md"], tools, "en") == ""
    assert verify(notes, 0, "The river flows south. The lake is 779 metres deep.", tools, "en")
    assert verify(notes, 0, "The river changes direction. The lake is deep.", tools, "en") == "unsafe_change"
    assert notes[0]["body_md"].endswith("shallow.")


@pytest.mark.parametrize("separator", ["\t", "\r", "\u2028", "\u00a0"])
def test_hidden_sentence_boundary(separator):
    from backend.domains.llm_wiki.editorial_agent import _bounded_edit

    assert not _bounded_edit("One. Two.", "One. Three." + separator + "Four.")
