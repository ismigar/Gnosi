"""Retain independently valid notes from the last answer to a joint review."""
from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
import re
from typing import Any, TYPE_CHECKING, cast

from backend.domains.llm_wiki.audit_findings import add_resolution_proofs, issue_texts
from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki.review_selection import passage_occurrence
from backend.domains.llm_wiki.semantic_contracts import review_schema, validate_schema
from backend.domains.llm_wiki import semantic_review_evidence as evidence_lookup
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, Target

Accepted = tuple[dict[str, object], list[dict[str, object]]]
_NOTE = re.compile(r"\b(?:note|nota)[ _]+([1-9]\d*)\b", re.I)


class ReportedJointIssues(PassageReviewIssue):
    def __init__(self, findings: list[str], diagnostic: str) -> None:
        super().__init__(diagnostic)
        self.findings = findings


class PartialJointReview(PassageReviewIssue):
    def __init__(self, reason: str, accepted: dict[int, Accepted], pending: dict[int, str]) -> None:
        super().__init__(reason)
        self.accepted = accepted
        self.pending = pending
        self.followup: dict[str, Any] | None = None
        self.objections: dict[int, list[str]] = {}


def notes_with_findings(answer: dict[str, object], size: int) -> dict[int, list[str]] | None:
    findings: dict[int, list[str]] = {}
    for field in ("warnings", "unresolved_issues"):
        for issue in cast(list[str], answer.get(field, [])):
            text = issue.strip()
            first = _NOTE.match(text)
            if not first or not text[first.end():].lstrip().startswith(":"):
                return None
            numbers = {int(n) for n in _NOTE.findall(text)}
            if max(numbers) > size:
                return None
            for number in numbers:
                findings.setdefault(number, []).append(issue)
    return findings


def _assign_prior(prior: dict[str, object], size: int, findings: dict[int, list[str]]) -> bool:
    for binding in prior.values():
        positions = record(binding).get("notes")
        if not isinstance(positions, list) or len(positions) != 1:
            return False
        number = positions[0]
        text = str(record(binding).get("finding", ""))
        if type(number) is not int or not 1 <= number <= size or not text or len(_NOTE.findall(text)) > 1:
            return False
        findings.setdefault(number, []).append(text)
    return True


def isolate_findings(answer: dict[str, object], batch: ReviewBatch, reader: ContextualReader,
                     check: Callable[[dict[str, object], ReviewBatch, ContextualReader], None],
                     issue: PassageReviewIssue) -> PartialJointReview | None:
    size = len(batch.targets)
    from backend.domains.llm_wiki.audit_findings import UnresolvedPriorFindings
    prior = record(batch.payload.get("prior_findings"))
    if size <= 1 or answer.get("evidence_requests") or (prior and not isinstance(issue, UnresolvedPriorFindings)):
        return None
    try:
        validate_schema(answer, batch.schema)
    except ValueError:
        return None
    findings = notes_with_findings(answer, size)
    if findings is None:
        return None  # A finding about the whole batch still requires a joint review.
    if not _assign_prior(prior, size, findings):
        return None
    changes = records(answer["changes"])
    if any(str(c.get("omit_reason", "")).strip().upper().startswith("JOIN") for c in changes):
        return None  # The replacement and its dependent coverage must be validated together.
    schema = review_schema(1, reader.dimensions, require_resolution=True, allow_requests=True,
                           standalone=bool(batch.payload.get("standalone_review")))
    accepted: dict[int, Accepted] = {}
    pending: dict[int, str] = {}
    for index, target in enumerate(batch.targets):
        number = index + 1
        if number in findings:
            pending[index] = " | ".join(findings[number])
            continue
        local = [{**change, "note": 1} for change in changes if change["note"] == number]
        projected = {**answer, "changes": local, "unresolved_issues": [], "warnings": []}
        projected.pop("resolution_proofs", None)
        projected.pop("same_claims", None)
        if "source_limitations" in answer:
            projected["source_limitations"] = [{**item, "note": 1} for item in records(answer["source_limitations"])
                                                if item.get("note") == number]
        # Numeric citation choices may refer to a sibling's original. Older
        # literal-only answers must retain their narrower historical scope.
        bound = any(isinstance(replacement := c.get("replacement"), dict) and "quote_source_keys" in replacement for c in local)
        sources = batch.evidence if bound else batch.retrieved
        own = {segment_source_key(s) for s in target[4]}
        extra = list({segment_source_key(s): s for s in sources if segment_source_key(s) not in own}.values())
        local_payload = {k: v for k, v in batch.payload.items() if k != "prior_findings"}
        if (any("omit_reason" in c for c in local)
                and any(number in pair for pair in cast(list[list[int]], batch.payload.get("unit_candidates", [])))):
            return None
        local_payload.pop("unit_candidates", None)
        individual = replace(batch, offset=batch.offset + index, entries=[batch.entries[index]], payload=local_payload,
                             targets=[target], retrieved=extra, schema=schema)
        try:
            check(projected, individual, reader)
        except PassageReviewIssue as error:
            pending[index] = str(error)
        else:
            accepted[index] = projected, extra
    if not accepted or not pending:
        return None
    partial = PartialJointReview(str(issue), accepted, pending)
    partial.objections = {number - 1: messages for number, messages in findings.items()}
    return partial


def _finding_offsets(item: dict[str, Any], finding: str, start: int, size: int) -> set[int]:
    saved = record(item.get("prior_finding_offsets")).get(finding)
    if isinstance(saved, list):
        return {offset for offset in saved if type(offset) is int and start <= offset < start + size}
    labels = {start + int(number) - 1 for number in _NOTE.findall(finding) if 1 <= int(number) <= size}
    return labels or set(range(start, start + size))


def disputed_pdf(kind: object, offset: int, pending: dict[str, Any]) -> bool:
    if kind != "pdf":
        return False
    for item in pending.values():
        start, size = item["offset"], item["size"]
        if start <= offset < start + size:
            for finding in issue_texts(item.get("prior_findings", item.get("reason"))):
                if offset in _finding_offsets(item, finding, start, size):
                    return True
    return False


def _child_finding(batch: ReviewBatch, item: dict[str, Any], finding: str) -> str:
    """Keep local note numbers resolvable even after a joint evidence round splits."""
    if len(batch.targets) != 1:
        return finding
    start = item["offset"]
    child = (item["size"] == 1 and record(item.get("prior_finding_offsets")).get(finding) == [start]
             and _NOTE.match(finding) and len(_NOTE.findall(finding)) == 1)
    if child or batch.offset in scoped_offsets(item):
        return _NOTE.sub("note_1", finding, count=1)
    if not batch.assessment_eligible or item["size"] == 1:
        return finding
    return _project_finding(finding, batch.offset - start + 1)


def _project_finding(finding: str, number: int) -> str:
    """Localize each child before discarding the parent's note numbers."""
    def local(match: re.Match[str]) -> str:
        return "note_1" if int(match[1]) == number else f"other note (parent #{match[1]})"
    return _NOTE.sub(local, finding)


MAX_PRIOR_FINDINGS = 6
MAX_JOINT_REVIEW_ATTEMPTS = 3


def defer_review_attempt(engine: SemanticReader, batch: ReviewBatch, deferred: set[str],
                         prior: dict[str, Any]) -> bool:
    """Check earlier attempts before recording this job as a reviewer."""
    findings = record(batch.payload.get("prior_findings"))
    if len(batch.targets) == 1 and len(findings) > MAX_PRIOR_FINDINGS:
        # A split child may have no checkpoint of its own yet. Preserve
        # all projected obligations before the queue prunes its parent.
        messages = [str(item["finding"]) for item in records(list(findings.values()))]
        target = batch.targets[0]
        passage = passage_occurrence(engine.reader.chunks[target[0]], target[3])
        prior[batch.key] = {
            **prior.get(batch.key, {}), "offset": batch.offset, "size": 1,
            "passages": {passage: target[3].get("locator")}, "reason": messages[0],
            "prior_findings": messages, "prior_finding_offsets": {msg: [batch.offset] for msg in messages},
            "manual_review_key": batch.key,
        }
    if len(batch.targets) == 1 and manual_review_required(prior.get(batch.key), batch.key):
        prior[batch.key]["manual_review_key"] = batch.key
        deferred.add(batch.key)
        engine.save()
        return True
    if batch.key in prior and engine.reader.job_id:
        prior[batch.key]["review_jobs"] = list(dict.fromkeys((*batch.checkpoint_owners, engine.reader.job_id)))
        engine.save()
    return False


def manual_review_required(item: object, key: str) -> bool:
    if not isinstance(item, dict):
        return False
    if item.get("manual_review_key") == key:
        return True
    if item.get("size") != 1:
        return False
    # Limit automated retries, never the evidence retained for a note.
    if len(issue_texts(item.get("prior_findings"))) > MAX_PRIOR_FINDINGS:
        return True
    attempts = item.get("attempts")
    if type(attempts) is int and attempts >= MAX_JOINT_REVIEW_ATTEMPTS:
        return True
    jobs = item.get("review_jobs")
    return isinstance(jobs, list) and len(set(jobs)) >= MAX_JOINT_REVIEW_ATTEMPTS


def include_prior_findings(batch: ReviewBatch, pending: dict[str, Any]) -> ReviewBatch:
    existing = records(list(record(batch.payload.get("prior_findings")).values()))
    findings = {str(item["finding"]): list(cast(list[int], item["notes"])) for item in existing}
    for item in pending.values():
        start, size = item["offset"], item["size"]
        common = range(max(start, batch.offset), min(start + size, batch.offset + len(batch.targets)))
        if common:
            for finding in issue_texts(item.get("prior_findings", item.get("reason"))):
                offsets = _finding_offsets(item, finding, start, size)
                local = [i - batch.offset + 1 for i in common if i in offsets]
                if local:
                    finding = _child_finding(batch, item, finding)
                    positions = findings.setdefault(finding, [])
                    positions.extend(number for number in local if number not in positions)
    if not findings:
        return batch
    payload, schema = dict(batch.payload), deepcopy(batch.schema)
    if existing and "resolution_proofs" in schema["required"]:
        schema["required"].remove("resolution_proofs")
    from itertools import accumulate
    singles = {pos for pos, width in zip(accumulate(batch.parts), batch.parts, strict=True) if width == 1}
    if batch.assessment_eligible or any(singles.intersection(row) for row in findings.values()):
        batch = replace(batch, pdf_reviewer=True)
        payload["prior_findings"] = {f"issue_{i}": {"finding": text, "notes": positions}
                                     for i, (text, positions) in enumerate(findings.items(), 1)}
        payload["separate_pdf_assessment"] = True
    else:
        add_resolution_proofs(payload, schema, findings, note_count=len(batch.targets))
    return replace(batch, payload=payload, schema=schema)


def defer_review(engine: SemanticReader, batch: ReviewBatch, issue: PassageReviewIssue, deferred: set[str],
                 keys: evidence_lookup.ReviewCheckpointKeys) -> None:
    state = engine.state
    pending = state.setdefault("pending_review_groups", {})
    owners = list(dict.fromkeys(job for job in
        (*batch.checkpoint_owners, engine.reader.resume_job_id, engine.reader.job_id) if job))
    def hold(key: str, offset: int, targets: list[Target], reason: str,
             findings: dict[str, list[int]]) -> None:
        pending[key] = {"passages": {passage_occurrence(engine.reader.chunks[t[0]], t[3]): t[3].get("locator") for t in targets},
                        "offset": offset, "size": len(targets), "reason": reason, "review_jobs": owners,
                        "prior_findings": list(findings), "prior_finding_offsets": findings}
        deferred.add(key)

    deferred.add(batch.key)
    if isinstance(issue, PartialJointReview):
        pending.pop(batch.key, None)
        state.get("evidence_round_findings", {}).pop(batch.key, None)
        for index, reason in issue.pending.items():
            offset = batch.offset + index
            specific = {message: [offset] for message in issue.objections.get(index, [])}
            if batch.pdf_reviewer and len(batch.targets) > 1:
                # The original reason stays on record. Only each child's own
                # obligations are used when its independent assessor resumes.
                specific = {_project_finding(message, index + 1): [offset] for message in specific}
            child = keys.individual_key(offset)
            hold(child, offset, [batch.targets[index]], reason, specific if issue.followup else specific or {reason: [offset]})
            if issue.followup:
                pending[child]["evidence_followup"] = issue.followup
        for index, (answer, sources) in issue.accepted.items():
            offset = batch.offset + index
            key = keys.individual_key(offset)
            state["reviewed_groups"][key] = answer
            state.setdefault("review_window_origins", {})[key] = batch.key
            if batch.pdf_reviewer:
                reviewer = engine.deps.reviewer
                assert reviewer is not None
                state.setdefault("pdf_review_revisions", {})[key] = reviewer.identity
            state.setdefault("reviewed_ranges", {})[str(offset)] = 1
            state.setdefault("review_sources", {})[key] = evidence_lookup.references(sources)
            pending.pop(key, None)
        state["step"] += 1
    else:
        prior = pending.get(batch.key, {})
        round_findings = state.get("evidence_round_findings", {}).pop(batch.key, {})
        found = {
            str(item["finding"]): [batch.offset + number - 1 for number in cast(list[int], item["notes"])]
            for item in records(list(record(batch.payload.get("prior_findings")).values()))
        }
        # Project the currently assigned notes back into durable source-order
        # offsets. Their original text still names the parent batch positions.
        for item in (prior, round_findings):
            for finding in issue_texts(item.get("prior_findings")):
                found.setdefault(finding, sorted(_finding_offsets(item, finding, batch.offset, len(batch.targets))))
        reported = issue.findings if isinstance(issue, ReportedJointIssues) else []
        for finding in reported:
            found.setdefault(finding, sorted(_finding_offsets({}, finding, batch.offset, len(batch.targets))))
        followup = prior.get("evidence_followup")
        if followup and not found:
            found[str(issue)] = [batch.offset]
        hold(batch.key, batch.offset, batch.targets, str(issue), found)
        prior_jobs = {
            job for job in (prior.get("review_jobs") if isinstance(prior.get("review_jobs"), list) else [])
            if job and job != engine.reader.job_id
        }
        prior_attempts = prior.get("attempts") if type(prior.get("attempts")) is int else 0
        attempts = max(prior_attempts, len(prior_jobs)) + 1
        pending[batch.key]["attempts"] = attempts
        if len(batch.targets) == 1 and manual_review_required(pending[batch.key], batch.key):
            pending[batch.key]["manual_review_key"] = batch.key
        if followup:
            pending[batch.key]["evidence_followup"] = {**followup, "closed": True}
    state["completed"] = False
    engine.save()


def scoped_offsets(item: dict[str, Any]) -> set[int]:
    """Split only explicit one-note findings whose text agrees with their durable offsets."""
    found = item.get("prior_finding_offsets")
    if not isinstance(found, dict) or set(found) != set(item.get("prior_findings", [])):
        return set()
    affected = set()
    for message, positions in found.items():
        match = _NOTE.match(message)
        if not match or not message[match.end():].lstrip().startswith(":") or len(_NOTE.findall(message)) != 1:
            return set()
        number = int(match[1])
        offset = item["offset"] + number - 1
        if number > item["size"] or positions != [offset]:
            return set()
        affected.add(offset)
    return affected


def pending_windows(item: dict[str, Any]) -> dict[int, int]:
    """Leave uncertain decisions together. Every affected note gets its own fresh proof."""
    start, size = item["offset"], item["size"]
    affected = scoped_offsets(item)
    if not affected:
        return {start: size}
    windows: dict[int, int] = {}
    for position in sorted(affected):
        if start < position:
            windows[start] = position - start
        windows[position] = 1
        start = position + 1
    end = item["offset"] + size
    if start < end:
        windows[start] = end - start
    return windows
