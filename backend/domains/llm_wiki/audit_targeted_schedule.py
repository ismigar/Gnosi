"""Resume a failed grouped correction against its original evidence and finding IDs."""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.audit_amendments import open_findings
from backend.domains.llm_wiki.audit_resume_findings import FINDINGS_PER_REVIEW
from backend.domains.llm_wiki.audit_corrections import Correction, prepare_correction
from backend.domains.llm_wiki.audit_findings import ReportedAuditIssues, saved_findings
from backend.domains.llm_wiki.audit_note_repair import prepare_note_repair
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
from backend.domains.llm_wiki.independent_review import audit_passage
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.services.reading_budget import ReadingBudgetError

if TYPE_CHECKING:
    from backend.domains.llm_wiki.audit_groups import ReviewPassage
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.ingestion import ReviewRuntime
    from backend.domains.llm_wiki.semantic_reading import SemanticReader


_QUOTES = re.compile(r'«([^»]+)»|“([^”]+)”|"([^"]+)"|‘([^’]+)’')
_TRANSCRIPTION = re.compile(r'\b(?:ocr|transcri\w*|transkr\w*|graf[ií]a|facs[ií]mil|facsimile|ilegib\w*|illegib\w*|il·legib\w*)\b', re.I)


VisualTarget = tuple[dict[str, object], str]


def visual_targets(entry: Correction, objections: list[str]) -> list[VisualTarget]:
    """Bind each matched disputed literal to a unique original in stable reading order."""
    sources = {segment_source_key(source): source for source in entry.evidence}
    targets: list[VisualTarget] = []
    if not any(_TRANSCRIPTION.search(text) for text in objections):
        return targets
    for text in objections:
        finding_targets: list[VisualTarget] = []
        for match in _QUOTES.findall(text):
            literal = next(part for part in match if part)
            matches = [source for source in sources.values() if literal in str(source['text'])]
            if len(matches) > 1 or (matches and str(matches[0]['text']).count(literal) != 1):
                return []
            if matches:
                target = (matches[0], literal)
                if target not in finding_targets:
                    finding_targets.append(target)
        if not finding_targets or any(target in targets for target in finding_targets):
            return []  # One excerpt cannot establish two independently disputed locations.
        targets.extend(finding_targets)
    return targets if len(targets) <= 6 else []


def _accept(engine: SemanticReader, worker: ContextualReader, case: ReviewPassage,
            key: str, answer: dict[str, object], findings: list[str]) -> None:
    engine.state['independent_reviews'][case.receipt] = {'key': key, 'answer': answer, 'audit_findings': findings}
    del engine.state['pending_audits'][case.occurrence]
    engine.state['step'] += 1
    engine.reader.models.extend(worker.models)
    worker.models.clear()
    engine.save()


def _recover_individual(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                        case: ReviewPassage, prior: dict[str, Any]) -> bool:
    findings = saved_findings(prior)
    worker.checkpoint_owners = tuple(prior.get('review_jobs', []))
    try:
        key, answer = audit_passage(worker, reviewer, case.primary, case.drafts, case.evidence, case.plan,
                                    engine.state['independent_reviews'].get(case.receipt, {}),
                                    engine.deps.citation_issues, lookup_only=True, findings=findings,
                                    reference_owner=case.occurrence, references=prior.get('review_references'))
    except (ReadingCheckpointUnavailable, PassageReviewIssue):
        return False
    finally:
        worker.checkpoint_owners = ()
    _accept(engine, worker, case, key, answer, findings)
    return True


def _eligible(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
              cases: list[ReviewPassage]) -> Iterator[tuple[Correction, dict[str, Any], dict[str, Any],
                                                            list[VisualTarget]]]:
    pending = engine.state['pending_audits']
    for case in cases:
        prior = pending.get(case.occurrence, {})
        grouped = prior.get('grouped_correction')
        if (not grouped or grouped.get('unassigned') or not grouped.get('decision')
                or len(saved_findings(prior)) > FINDINGS_PER_REVIEW):
            continue
        decision = grouped['decision']
        entry = prepare_correction(worker, reviewer, case, grouped['findings'], references=prior.get('review_references'))
        objections = list(open_findings(decision).values())
        if entry.key != grouped['key'] or set(saved_findings(prior)) - set(entry.findings + objections):
            continue
        targets = visual_targets(entry, objections)
        if objections and not targets:
            continue
        if not objections and prepare_note_repair(worker, entry, decision) is None:
            continue
        if worker.resume_job_id and _recover_individual(engine, worker, reviewer, case, prior):
            continue
        yield entry, prior, grouped, targets


def resume_targeted(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                    cases: list[ReviewPassage]) -> set[str]:
    run = getattr(reviewer, 'targeted_correction', None)
    if run is None:
        return set()
    pending = engine.state['pending_audits']
    ready = list(_eligible(engine, worker, reviewer, cases))
    blocked = {entry.case.occurrence for entry, *_ in ready}
    # Recover all already paid answers before the first new reservation can pause the book.
    for recover_only in (True, False):
        for entry, prior, grouped, targets in ready:
            case = entry.case
            if case.occurrence not in pending or (not recover_only and grouped.get('attempted')):
                continue
            if not recover_only:
                grouped['attempted'] = True
                engine.save()
            source, anchor = targets[0] if targets else (None, '')
            extra = {'extra_targets': targets[1:]} if len(targets) > 1 else {}
            worker.checkpoint_owners = tuple(prior.get('review_jobs', []))
            try:
                answer = run(worker, entry, grouped['decision'], source=source, anchor=anchor, recover_only=recover_only, **extra)
            except ReadingBudgetError:
                grouped.pop('attempted', None)
                engine.save()
                raise
            except (ValueError, OSError) as error:
                if recover_only and grouped.get('attempted'):
                    blocked.discard(case.occurrence)
                grouped['attempted'] = True
                prior['reason'] = str(error)
                if isinstance(error, ReportedAuditIssues):
                    prior['audit_findings'] = list(dict.fromkeys([*saved_findings(prior), *error.issues]))
                engine.save()
                continue
            finally:
                worker.checkpoint_owners = ()
            if answer is None:
                if recover_only and grouped.get('attempted'):
                    blocked.discard(case.occurrence)  # Resume the full review after a prior targeted rejection.
                continue
            _accept(engine, worker, case, entry.key, answer, entry.findings)
            blocked.discard(case.occurrence)
    return blocked
