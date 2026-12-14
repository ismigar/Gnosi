"""Offline estimate of the joint review work routed to the independent reviewer."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sqlite3
from typing import Any

from backend.domains.llm_wiki.contextual_reading import ContextualReader
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.semantic_review_evidence import MAX_EVIDENCE_ROUNDS, ReviewCheckpointKeys, originals
from backend.domains.llm_wiki.semantic_review_execution import layout_range_end, localize_legacy_limit, review_window, stale_review
from backend.services.agent_context_budget import _IMAGE_TOKEN_ALLOWANCE
from backend.services.reading_correction_facsimile import review_layout_locations


@dataclass(frozen=True)
class Group:
    visual: bool
    single: bool


@dataclass
class Sample:
    initial: int = 0
    followups: int = 0
    inputs: int = 0
    outputs: int = 0
    spent: float = 0.0


def _sample(rows: list[Any], runs: sqlite3.Connection, scope: Any) -> dict[Group, Sample]:
    samples: dict[Group, Sample] = {}
    for run_id, inputs, outputs, amount in rows:
        row = runs.execute("""SELECT request FROM agent_runs WHERE run_id=? AND user_id=?
            AND workspace_id=? AND vault_path=?""", (run_id, scope.user_id, scope.workspace_id, str(scope.vault_path))).fetchone()
        if not row:
            continue
        try:
            request = json.loads(row[0])
            if request.get("operation") != "knowledge.process-source.phase":
                continue
            payload = json.loads(request["input"])
            if payload.get("phase") != "verify" or not payload.get("notes"):
                continue
            group = Group(bool(payload.get("visual_pages")), len(payload["notes"]) == 1)
            cost = float(amount)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if not math.isfinite(cost) or cost < 0:
            continue
        sample = samples.setdefault(group, Sample())
        if payload.get("provisional_review"):
            sample.followups += 1
        else:
            sample.initial += 1
        sample.inputs += inputs
        sample.outputs += outputs
        sample.spent += cost
    return samples


def history(reviewer: Any, budget_id: str) -> dict[Group, Sample]:
    """Only settled calls from this validated book budget and execution scope."""
    from backend.config.data_dir import resolve_data_dir
    scope = getattr(getattr(reviewer, "snapshot", None), "scope", None)
    if not scope or not budget_id:
        return {}
    root = Path(resolve_data_dir(create=False))
    try:
        with closing(sqlite3.connect((root / "llm_usage.sqlite").as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            rows = db.execute("""SELECT u.run_id, u.input_tokens, u.output_tokens, r.reported_usd
                FROM reading_reservations r JOIN usage_calls u ON r.call_id=u.id
                WHERE r.budget_id=? AND u.user_id=? AND u.workspace_id=? AND u.provider=? AND u.model_id=?
                AND u.status='completed' AND r.reported_usd IS NOT NULL AND u.input_tokens>0 AND u.output_tokens>0
                ORDER BY u.created DESC, u.id LIMIT 512""",
                (budget_id, scope.user_id, scope.workspace_id, reviewer.provider, reviewer.model)).fetchall()
        with closing(sqlite3.connect((root / "agent_runs.sqlite").as_uri() + "?mode=ro", uri=True, timeout=1)) as runs:
            return _sample(rows, runs, scope)
    except sqlite3.Error:
        # Optional local history can be unavailable during migration or cleanup.
        return {}


def _known(reader: ContextualReader, saved: dict[str, Any], revision: str) -> tuple[int, Counter[Group]]:
    from backend.domains.llm_wiki.semantic_review import apply_citation_findings, review_material
    from backend.services.llm_wiki_pdf_annotations import reading_citation_issues
    state = deepcopy(saved)
    _, entries, targets = review_material(reader, state["plans"])
    issues = reading_citation_issues([t[2] for t in targets], reader.origins)
    repairs = apply_citation_findings(entries, issues)
    layout = review_layout_locations(reader, [target[3] for target in targets])
    if state.get("review_quality_version") != REVIEW_QUALITY_VERSION:
        state.update(reviewed_ranges={}, reviewed_groups={}, pdf_review_revisions={})
    accepted = state.setdefault("reviewed_groups", {})
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets], state.get("positioned_review_notes", {}))
    keys.recover_unique_ranges(state)
    localize_legacy_limit(state, len(entries))
    special: Counter[Group] = Counter()
    offset = total = 0
    while offset < len(entries):
        batch, routed = review_window(reader, state, entries, offset, repairs, keys, layout)
        key = keys.key(offset, len(batch))
        if key not in accepted or stale_review(state, key, routed, revision):
            total += 1
            if routed:
                special[Group(offset in layout, len(batch) == 1)] += 1
        offset += len(batch)
    return total, special


def _projected(reader: ContextualReader, planned: int) -> tuple[int, Counter[Group]]:
    # Drafts do not exist yet. Use passage locations as proxies while enforcing
    # the runtime's page and attachment boundaries.
    sources = originals(reader.chunks)
    layout = review_layout_locations(reader, sources)
    special: Counter[Group] = Counter()
    if not layout:
        return planned, special
    width = max(1, math.ceil(len(sources) / max(1, planned)))
    offset = total = 0
    while offset < len(sources):
        end = layout_range_end(offset, min(len(sources), offset + width), layout)
        if offset in layout:
            special[Group(True, end - offset == 1)] += 1
        total += 1
        offset = end
    if total < planned:
        special[Group(True, False)] += math.ceil((planned - total) * len(layout) / len(sources))
    return max(total, planned), special


@dataclass
class Work:
    calls: int = 0
    inputs: int = 0
    outputs: int = 0
    observed_usd: float = 0.0
    observed_inputs: int = 0
    observed_outputs: int = 0
    followups: int = 0


def price_work(groups: Counter[Group], samples: dict[Group, Sample], framing: int, escalation: float) -> Work:
    work = Work()
    for group, count in groups.items():
        sample = samples.get(group)
        if sample and sample.initial >= 5:
            scale = count / sample.initial
            work.observed_inputs += math.ceil(sample.inputs * scale)
            work.observed_outputs += math.ceil(sample.outputs * scale)
            work.observed_usd += sample.spent * scale
            extra = math.ceil(count * min(MAX_EVIDENCE_ROUNDS, sample.followups / sample.initial))
        else:
            extra = math.ceil(count * escalation)
            work.inputs += (count + extra) * (framing + (_IMAGE_TOKEN_ALLOWANCE if group.visual else 0))
            work.outputs += (count + extra) * (1024 if group.single else 3072)
        work.calls += count + extra
        work.followups += extra
    work.inputs += work.observed_inputs
    work.outputs += work.observed_outputs
    return work


def allocate(reader: ContextualReader, reviewer: Any, saved: dict[str, Any], planned: int,
             budget_id: str, escalation: float) -> tuple[int, Work]:
    from backend.services.agent_context_budget import reading_price_counter
    if not any(chunk.get("kind") == "pdf" for chunk in reader.chunks):
        return planned, Work()
    if all(str(c["id"]) in saved.get("plans", {}) for c in reader.chunks):
        total, groups = _known(reader, saved, reviewer.identity)
    else:
        total, groups = _projected(reader, planned)
    if not groups.total():
        return total, Work()
    measure, _ = reading_price_counter(reviewer.provider, reviewer.model)
    framing = measure(reviewer.instructions) + 8192
    work = price_work(groups, history(reviewer, budget_id), framing, escalation)
    return total - groups.total(), work
