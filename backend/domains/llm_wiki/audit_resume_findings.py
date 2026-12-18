"""Bound retries without treating failed model deliberation as accepted evidence."""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from backend.domains.llm_wiki.audit_findings import issue_texts, saved_findings
from backend.domains.llm_wiki.contextual_reading import fingerprint

FINDINGS_PER_REVIEW = 8
_LEGACY_GROWTH = 64


def finding_batches(findings: list[str]) -> Iterator[list[str]]:
    for start in range(0, len(findings), FINDINGS_PER_REVIEW):
        yield findings[start:start + FINDINGS_PER_REVIEW]


def recover_failed_observation_history(state: dict[str, Any]) -> bool:
    """Keep the original grouped objections active and archive failed retry prose.

    A failed grouped correction and its retries are not independent source
    judgments. Recheck the whole original against today's evidence and the
    original objections, rather than asking for one disposition per sentence
    of failed deliberation. Never use an archive as an acceptance receipt.
    """
    changed = False
    for occurrence, prior in state.get("pending_audits", {}).items():
        if prior.get("resume_audit_recovered"):
            continue
        grouped = prior.get("grouped_correction") or {}
        observations = saved_findings(prior)
        seed = list(dict.fromkeys(issue_texts(grouped.get("findings"))))
        if (len(observations) < _LEGACY_GROWTH or not seed or len(seed) > FINDINGS_PER_REVIEW
                or len(observations) < 8 * len(seed) or not set(seed).issubset(observations)
                or not grouped.get("key") or not grouped.get("reason") or grouped.get("unassigned")):
            continue
        archive = {"findings": observations, "grouped": grouped, "reason": prior.get("reason"),
                   "review_references": prior.get("review_references")}
        state.setdefault("audit_observation_history", {})[occurrence] = {
            **archive, "binding": fingerprint([occurrence, archive])}
        prior.pop("grouped_correction")
        prior["audit_findings"] = seed
        prior["reason"] = "Restart only this independent source check against the original evidence."
        prior["resume_audit_recovered"] = True
        changed = True
    return changed
