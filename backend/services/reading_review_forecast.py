"""Offline estimate of the joint review work routed to the independent reviewer."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
import math
from backend.services.reading_cost_observations import Observation, observations
from typing import Any

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.contextual_reading import ContextualReader
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.semantic_review_evidence import MAX_EVIDENCE_ROUNDS, ReviewCheckpointKeys, originals
from backend.domains.llm_wiki.semantic_review_execution import _saved_windows, layout_range_end, localize_legacy_limit, review_window, stale_review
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


def history(reviewer: Any, budget_id: str, rows: list[Observation] | None = None) -> dict[Group, Sample]:
    if rows is None:
        scope = getattr(getattr(reviewer, "snapshot", None), "scope", None)
        rows = observations(scope, budget_id, reviewer.provider, reviewer.model)
    samples: dict[Group, Sample] = {}
    for row in rows:
        if row.phase != "verify":
            continue
        sample = samples.setdefault(Group(row.visual, row.size == 1), Sample())
        if row.followup:
            sample.followups += 1
        else:
            sample.initial += 1
        sample.inputs += row.inputs
        sample.outputs += row.outputs
        sample.spent += row.cost
    return samples


def _category(reader: ContextualReader, layout: Any, offset: int) -> str:
    if offset not in layout:
        return "text"
    origin, page = layout[offset]
    flags = reader.pdf_visual_pages.get(origin, {}).get(page, ())
    return "scan" if any("scan" in tag or "ocr" in tag for tag in flags) else "image"


def _known(reader: ContextualReader, saved: dict[str, Any], revision: str, *,
           allow_ocr: bool = True, mix: Counter[str] | None = None) -> tuple[int, Counter[Group]]:
    from backend.domains.llm_wiki.semantic_review_findings import disputed_pdf, manual_review_required
    from backend.domains.llm_wiki.review_risk import simple_scan
    from backend.domains.llm_wiki.scan_text_check import verified_scan
    from backend.domains.llm_wiki.semantic_review import apply_citation_findings, review_material
    from backend.services.llm_wiki_pdf_annotations import reading_citation_issues
    state = deepcopy(saved)
    _, entries, targets = review_material(reader, state["plans"], precise=bool(state.get("precise_review")))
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
    pending = {**state.get("evidence_round_findings", {}), **state.get("pending_review_groups", {})}
    ranges = _saved_windows(state, len(entries), keys)
    all_accepted_ranged = not accepted or sum(
        1 for pos, sz in ranges.items() if keys.key(pos, sz) in accepted
    ) >= len(accepted)
    encoded_entries = [encoded(entry) for entry in entries]
    offset = total = 0
    while offset < len(entries):
        batch, routed = review_window(
            reader, state, entries, offset, repairs, keys, layout,
            saved_windows=ranges, all_accepted_ranged=all_accepted_ranged,
            encoded_entries=encoded_entries,
        )
        key = keys.key(offset, len(batch))
        if len(batch) == 1 and manual_review_required(state.get("pending_review_groups", {}).get(key), key):
            offset += 1
            continue
        if key not in accepted or stale_review(state, key, routed, revision):
            total += 1
            group = Group(offset in layout, len(batch) == 1)
            special_count = special[group]
            kind = reader.chunks[targets[offset][0]].get("kind")
            if group.single and state.get("autonomous_units") and kind == "pdf" and (
                    disputed_pdf(kind, offset, pending) or state.get("resolved_review_findings", {}).get(key)):
                total += 1
                special[group] += 2
            elif routed:
                if group.visual and offset not in repairs and simple_scan(state, batch, offset):
                    origin, page = layout[offset]
                    if not allow_ocr and reader.pdf_visual_pages.get(origin, {}).get(page) == ("scanned_prose",):
                        raise ValueError("Cannot predict review routing without fresh OCR")
                    if (reader.pdf_visual_pages.get(origin, {}).get(page) == ("scanned_prose",)
                            and verified_scan(reader, origin, page, {"notes": batch})):
                        offset += len(batch)
                        continue
                special[group] += 1
            if mix is not None:
                count = special[group] - special_count
                category = _category(reader, layout, offset) if count else "reader"
                mix[category + ("_single" if group.single else "_batch")] += count or 1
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
    parts: list[tuple[Group, Work]] = field(default_factory=list)


def price_work(groups: Counter[Group], samples: dict[Group, Sample], framing: int, escalation: float) -> Work:
    total = Work()
    for group, count in groups.items():
        work = Work()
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
        total.parts.append((group, work))
        total.calls += work.calls
        total.followups += work.followups
        total.inputs += work.inputs
        total.outputs += work.outputs
        total.observed_usd += work.observed_usd
        total.observed_inputs += work.observed_inputs
        total.observed_outputs += work.observed_outputs
    return total


def allocate(reader: ContextualReader, reviewer: Any, saved: dict[str, Any], planned: int,
             budget_id: str, escalation: float, rows: list[Observation] | None = None) -> tuple[int, Work]:
    from backend.services.agent_context_budget import reading_price_counter
    known = bool(reader.chunks) and all(str(c["id"]) in saved.get("plans", {}) for c in reader.chunks)
    if not known and not any(chunk.get("kind") == "pdf" for chunk in reader.chunks):
        return planned, Work()
    from backend.services.reading_forecast_cache import forecast_groups

    def compute() -> tuple[int, Counter[Group]]:
        if known:
            return _known(reader, saved, reviewer.identity)
        return _projected(reader, planned)

    total, groups = forecast_groups(reader, reviewer, saved, planned, compute)
    if not groups.total():
        return total, Work()
    measure, _ = reading_price_counter(reviewer.provider, reviewer.model)
    framing = measure(reviewer.instructions) + 8192
    work = price_work(groups, history(reviewer, budget_id, rows), framing, escalation)
    return total - groups.total(), work
