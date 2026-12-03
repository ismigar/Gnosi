"""Bind a proposed omission or replacement to the earlier reconstructed claim."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj, validate_schema

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.ingestion import ReviewRuntime


INSTRUCTION = (
    " For each earlier reconstruction in prior_reconstructions, declare how you disposed of that exact claim."
    " In replacements, number only the newly supplied notes, starting at one and excluding notes used as"
    " retained-note amendments. List all its replacements, including a split. Use an empty list if you omitted"
    " the claim. An unrelated new idea is never a replacement, even when the citations coincide. Explain why."
)


def assessment_retry(rejected: dict[str, Any] | None, validate: Callable[[dict[str, object]], None]) -> dict[str, object] | None:
    proposal = record((rejected or {}).get("assessment_retry"))
    if proposal:
        try:
            validate(proposal)
        except PassageReviewIssue:
            return None
        return proposal
    return None


def slot(anchor: dict[str, Any]) -> str:
    return "prior_" + fingerprint(anchor["target"])[:24]


def prior_reconstructions(rejected: dict[str, Any]) -> dict[str, Any]:
    prior: dict[str, Any] = {}
    for finding, anchor in rejected.get("anchors", {}).items():
        for part in anchor.get("parts", [anchor]):
            if part.get("coverage") is False and part.get("original_note") is None:
                entry = prior.setdefault(slot(part), {"previous_note": part["target"], "findings": []})
                entry["findings"].append(finding)
    return prior


def disposition_schema(prior: dict[str, Any]) -> dict[str, Any]:
    decision = obj({"replacements": {"type": "array", "items": {"type": "integer", "minimum": 1}}, "reason": TEXT})
    return obj(dict.fromkeys(prior, decision))


def checked_dispositions(values: object, prior: dict[str, Any], positions: list[int | None]) -> dict[str, Any]:
    if not isinstance(values, dict):
        raise PassageReviewIssue("Declare a disposition for each reconstructed claim")
    try:
        validate_schema(values, disposition_schema(prior))
    except ValueError as exc:
        raise PassageReviewIssue(str(exc)) from exc
    available = [i for i, original in enumerate(positions, 1) if original is None]
    bound = {}
    for key, decision in values.items():
        replacements = decision["replacements"]
        if len(set(replacements)) != len(replacements) or any(n > len(available) for n in replacements) or not decision["reason"].strip():
            raise PassageReviewIssue("Identify each actual replacement once, or explain its omission")
        bound[key] = {"targets": [available[n - 1] for n in replacements] or [0], "reason": decision["reason"]}
    return bound


def check_surviving_claims(prior: dict[str, Any], dispositions: dict[str, Any], bodies: list[object]) -> None:
    for key, entry in prior.items():
        old_body = entry["previous_note"]["body"]
        allowed = dispositions[key]["targets"]
        if any(body == old_body and i not in allowed for i, body in enumerate(bodies, 1)):
            raise PassageReviewIssue("The disputed wording still exists outside the declared replacements")


def validate_proposed_dispositions(proposal: dict[str, object], rejected: dict[str, Any] | None,
                                  notes: list[dict[str, object]], positions: list[int | None]) -> None:
    if "proposal_dispositions" in proposal:
        prior = prior_reconstructions(rejected or {})
        bound = checked_dispositions(proposal["proposal_dispositions"], prior, positions)
        check_surviving_claims(prior, bound, [note["body_md"] for note in notes])


def assessed_priors(findings: list[str], anchors: dict[str, Any], number: int) -> dict[str, Any]:
    expected = {}
    for finding in findings:
        anchor = anchors.get(finding, {})
        for part in anchor.get("parts", [anchor]):
            if number in part.get("disposition", {}).get("targets", []):
                expected[slot(part)] = part["target"]
    return expected


def conflicting_judgments(answer: dict[str, Any], anchors: dict[str, Any], targets: list[dict[str, Any]],
                          coverage: dict[str, Any]) -> dict[str, Any]:
    declared = {slot(part): part for anchor in anchors.values() for part in anchor.get("parts", [anchor]) if part.get("disposition")}
    issues = {}
    for row in records(answer.get("decisions")):
        number = row.get("note")
        for check in records(row.get("prior_checks")):
            part = declared.get(str(check.get("prior")))
            kind = check.get("disposition")
            if not part or type(number) is not int or kind not in ("omission", "replacement"):
                continue
            expected = part["disposition"]["targets"]
            if number in expected and kind == ("replacement" if number else "omission"):
                continue
            finding = (f"Conflicting assessment of {check['prior']} on proposed target {number}: the reviewer reported"
                       f" {kind} for the earlier claim {part['target']['body']!r}. Check coverage and every note"
                       f" against the original. Reported wording: {row.get('reading_excerpt', '')!r}.")
            issues[finding] = {"whole": True, "judgment_only": True, "notes": targets, "coverage_reason": coverage["body"]}
    return issues


def assess_dispositions(findings: list[str], anchors: dict[str, Any], number: int, row: dict[str, Any]) -> None:
    expected = assessed_priors(findings, anchors, number)
    checks = row.get("prior_checks", [])
    if len(checks) != len(expected) or {item["prior"] for item in checks} != expected.keys():
        raise PassageReviewIssue("Assess each applicable prior claim exactly once on its declared target")
    for check in checks:
        target = expected[check["prior"]]
        excerpt = check["previous_excerpt"].strip()
        if (not excerpt or not any(excerpt in target[field] for field in ("title", "body"))
                or check["disposition"] != ("replacement" if number else "omission")):
            raise PassageReviewIssue("Independently identify the earlier claim and verify its declared disposition")


def select_finding(row: dict[str, Any], finding: str, anchors: dict[str, Any], number: int) -> dict[str, Any]:
    selected = {**row, "findings": [1]}
    if "prior_checks" in row:
        expected = assessed_priors([finding], anchors, number)
        selected["prior_checks"] = [item for item in row["prior_checks"] if item["prior"] in expected]
    return selected


def bind_reconstructions(reader: ContextualReader, reviewer: ReviewRuntime, rejected: dict[str, Any],
                         proposal: dict[str, object], targets: list[dict[str, Any]], positions: list[int | None],
                         coverage: object, checkpoint_jobs: tuple[str, ...]) -> dict[str, Any]:
    anchors = rejected.get("anchors")
    resolved_anchors: dict[str, Any] = dict(anchors) if isinstance(anchors, dict) else {}
    prior = prior_reconstructions(rejected)
    if not prior:
        return resolved_anchors
    values = proposal.get("proposal_dispositions")
    if values is None and None not in positions:
        values = {key: {"replacements": [], "reason": "No reconstructed note remains in the proposal."} for key in prior}
    if values is None:
        # A paid, older proposal can lack a declaration. Keep the proposal fixed
        # and request just the missing relationships, before independent judgment.
        schema = obj({"proposal_dispositions": disposition_schema(prior)})
        payload = {"reading_engine": "semantic", "prior_reconstructions": prior, "coverage": coverage,
                   "new_notes": [note for note, original in zip(targets, positions, strict=True) if original is None],
                   "output_schema": schema, "instruction": "Describe this fixed proposal. Do not edit or assess it." + INSTRUCTION}
        def validate(answer: dict[str, object]) -> None:
            bound = checked_dispositions(answer.get("proposal_dispositions"), prior, positions)
            check_surviving_claims(prior, bound, [note["body"] for note in targets])
        key = "proposal-dispositions-" + fingerprint([reviewer.identity, payload])[:24]
        answer = reader.ask(key, "source-disposition", payload, validate, schema, executor=reviewer, checkpoint_jobs=checkpoint_jobs)
        values = answer["proposal_dispositions"]
    dispositions = checked_dispositions(values, prior, positions)
    check_surviving_claims(prior, dispositions, [note["body"] for note in targets])
    def bind(anchor: dict[str, Any]) -> dict[str, Any]:
        if "parts" in anchor:
            return {"parts": [bind(part) for part in anchor["parts"]]}
        if anchor.get("coverage") is False and anchor.get("original_note") is None:
            return {**anchor, "disposition": dispositions[slot(anchor)]}
        return anchor
    return {finding: bind(anchor) for finding, anchor in resolved_anchors.items()}
