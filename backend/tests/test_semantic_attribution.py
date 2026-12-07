"""Offline regression fixtures for evidence-bound attribution dispositions."""
from __future__ import annotations

from copy import deepcopy

import pytest

from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings, add_resolution_proofs, validate_resolution_proofs
from backend.domains.llm_wiki.semantic_attribution import source_report_decision_schema, valid_source_report
from backend.domains.llm_wiki.semantic_contracts import validate_schema


SOURCE = "The council report states that six neighborhoods joined the survey. The passage does not specify the study design."
ISSUE = "note_1: the source does not identify the study design used for this report."


def fixture():
    source = {"id": "council-s12-d1f", "text": SOURCE, "locator": {"page": 4}}
    statement = f"The source reports: “{SOURCE}”"
    limitation = "The passage does not specify the study design."
    note = {"title": "Claim reported by the source", "body_md": f"{statement}\n{limitation}",
            "source_segment_id": source["id"], "citations": [{"segment_id": source["id"], "quote": SOURCE}]}
    decision = {"note": 1, "evidence_quote": SOURCE, "reason": "The original report is attributed, not independently verified.",
                "source_report": {"attributed_statement": statement, "limitation": limitation,
                                  "kind": "method", "previous_statement": None}}
    return source, note, decision


def test_preexisting_qualified_source_report_resolves_only_the_matching_prior_limitation():
    source, note, decision = fixture()
    validate_schema(decision, source_report_decision_schema(1))
    assert valid_source_report(decision, note, source, [source])
    findings = {"issue_1": {"finding": ISSUE, "notes": [1]}}
    validate_resolution_proofs({"resolution_proofs": {"issue_1": decision}}, findings, [note], [source], [note], [source])


@pytest.mark.parametrize("kind", ["wrong_author", "fabricated_claim", "clipped_clause", "wrong_source", "generic_limitation",
                                "unqualified_title", "unmatched_issue", "new_claim_in_body", "unbound_added_body"])
def test_source_report_cannot_launder_wrong_attribution_or_unsupported_claims(kind):
    source, note, decision = fixture()
    old = deepcopy(note)
    issue = ISSUE
    if kind == "wrong_author":
        issue = "note_1: Wrong author; the source does not identify the study design."
    elif kind == "fabricated_claim":
        decision["evidence_quote"] = SOURCE.replace("six", "sixty")
        decision["source_report"]["attributed_statement"] = f'The source reports: “{decision["evidence_quote"]}”'
        note["body_md"] = str(note["body_md"]).replace("six", "sixty")
    elif kind == "clipped_clause":
        decision["evidence_quote"] = "Six neighborhoods joined the survey."
    elif kind == "wrong_source":
        note["citations"] = [{"segment_id": "unrelated-report", "quote": SOURCE}]
    elif kind == "generic_limitation":
        decision["source_report"]["limitation"] = "The passage does not specify anything more."
        note["body_md"] = str(note["body_md"]).replace("the study design", "anything more")
    elif kind == "unqualified_title":
        note["title"] = "The survey covered six neighborhoods"
        old = deepcopy(note)
    elif kind == "unmatched_issue":
        issue = "note_1: the source does not specify the population."
    elif kind == "unbound_added_body":
        note["body_md"] += "\nThis proves the council fixed every local problem."
        old = deepcopy(note)
    else:
        note["body_md"] += "\nThis proves the council fixed every local problem."
    assert not valid_source_report(decision, note, source, [source], issue=issue, previous=old)
    with pytest.raises(UnresolvedPriorFindings):
        validate_resolution_proofs({"resolution_proofs": {"issue_1": decision}},
                                   {"issue_1": {"finding": issue, "notes": [1]}},
                                   [note], [source], [old], [source])


def test_rewrites_only_one_original_assertion_keeps_neighboring_prose_and_citations():
    source, note, decision = fixture()
    following = "The discussion also includes an unrelated question."
    target = "The survey establishes that the measure worked."
    old = {**note, "title": target, "body_md": f"{target}\n\n{following}"}
    note["body_md"] += f"\n\n{following}"
    decision["source_report"]["previous_statement"] = target
    scoped = f"{ISSUE} Disputed assertion: «{target}»"
    assert valid_source_report(decision, note, source, [source], issue=scoped, previous=old)
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=old)
    assert not valid_source_report(decision, {**note, "body_md": str(note["body_md"]).replace(following, "Made up.")},
                                   source, [source], issue=scoped, previous=old)


def test_legacy_and_typed_review_resolution_answers_remain_schema_compatible():
    _, _, decision = fixture()
    payload = {"instruction": ""}
    schema = {"properties": {}, "required": []}
    add_resolution_proofs(payload, schema, {ISSUE: [1]}, note_count=1)
    legacy = {key: value for key, value in decision.items() if key != "source_report"}
    proof_schema = schema["properties"]["resolution_proofs"]
    validate_schema({"issue_1": legacy}, proof_schema)
    validate_schema({"issue_1": decision}, proof_schema)
    assert "structured source_report" in payload["instruction"]


def test_full_primary_quote_keeps_qualifications_and_accepts_all_individually_bound_spans():
    source, note, decision = fixture()
    qualification = "The figure is only an informal estimate."
    original = f"{SOURCE} {qualification}"
    source["text"] = original
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)
    decision["evidence_quote"] = original
    decision["source_report"]["attributed_statement"] = f"The source reports: “{original}”"
    note["body_md"] = str(note["body_md"]).replace(SOURCE, original)
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)
    note["citations"] = [{"segment_id": source["id"], "quote": SOURCE.split(". ")[0] + "."},
                         {"segment_id": source["id"], "quote": SOURCE.split(". ")[1]},
                         {"segment_id": source["id"], "quote": qualification}]
    assert valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)


def test_a_specific_caveat_cannot_append_an_unverified_conclusion():
    source, note, decision = fixture()
    limitation = "The passage does not specify the study design and this proves the report is accurate."
    decision["source_report"]["limitation"] = limitation
    note["body_md"] = str(note["body_md"]).split("\n")[0] + "\n" + limitation
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)


def test_natural_paraphrase_is_not_mechanically_certified():
    source, note, decision = fixture()
    statement = "L’autora explica que sis barris es van sumar a l’enquesta."
    limitation = "El passatge no identifica el disseny de l’estudi ni com es va assignar la participació."
    note.update(title="Participació en l’enquesta veïnal", body_md=f"{statement} {limitation}")
    decision["source_report"].update(attributed_statement=statement, limitation=limitation)
    validate_schema(decision, source_report_decision_schema(1))
    assert not valid_source_report(decision, note, source, [source])
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)
    assert not valid_source_report(decision, {**note, "body_md": f"Enquesta. {limitation} {statement}"}, source, [source])
    assert not valid_source_report(decision, {**note, "citations": []}, source, [source])


def test_informational_attribution_does_not_certify_an_unrelated_paraphrase_or_title():
    source, note, decision = fixture()
    bad = "The source reports that all children were cured by rest."
    limitation = decision["source_report"]["limitation"]
    decision["source_report"]["attributed_statement"] = bad
    note.update(title="Rest cures anxiety", body_md=f"{bad} {limitation}")
    assert not valid_source_report(decision, note, source, [source])


def test_a_report_cannot_claim_to_omit_study_design_that_the_literal_original_supplies():
    source, note, decision = fixture()
    original = "The randomized controlled trial enrolled 30 adults."
    source["text"] = original
    note["citations"][0]["quote"] = original
    decision["evidence_quote"] = original
    statement = f"The source reports: “{original}”"
    note["body_md"] = statement + "\n" + decision["source_report"]["limitation"]
    decision["source_report"]["attributed_statement"] = statement
    assert not valid_source_report(decision, note, source, [source])
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)


def test_one_missing_detail_cannot_close_a_compound_prior_finding():
    source, note, decision = fixture()
    compound = ISSUE + " The source does not identify the population either."
    assert not valid_source_report(decision, note, source, [source], issue=compound, previous=note)


def test_source_report_cannot_treat_silence_as_proof_of_a_missing_detail():
    source, note, decision = fixture()
    original = "The study design was a prospective cohort study."
    source["text"] = original
    note["citations"][0]["quote"] = original
    decision["evidence_quote"] = original
    statement = f"The source reports: “{original}”"
    note["body_md"] = statement + "\n" + decision["source_report"]["limitation"]
    decision["source_report"]["attributed_statement"] = statement
    assert not valid_source_report(decision, note, source, [source], issue=ISSUE, previous=note)
    assert not valid_source_report(decision, note, source, [source])


def test_a_separate_overstatement_cannot_be_waived_by_an_explicit_source_limit():
    source, note, decision = fixture()
    issue = ISSUE + " The note also overstates the results."
    assert not valid_source_report(decision, note, source, [source], issue=issue, previous=note)


def test_a_same_sentence_finding_cannot_waive_reversal_of_results():
    source, note, decision = fixture()
    issue = "note_1: the source does not identify the study design and the note reverses the results."
    assert not valid_source_report(decision, note, source, [source], issue=issue, previous=note)
