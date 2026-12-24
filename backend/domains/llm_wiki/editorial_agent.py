"""Shadow editorial review. No provider, publishing API or mutable source tools."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import re

from .chunking import records
from .editorial_calibration import Retention, calibrate
from .claim_final import check_final_notes
from .editorial_evidence import Evidence, Row, inventory, severity
from .editorial_inventory import missing_sentences
from .editorial_trace import trace
from .note_language import mismatched_fields
from .reading_coherence import coherence_observations
from .reading_identity import canonical_hash
from .synthesis_grounding import supported_note

REVISION = "shadow-5"


class Simulation:
    """Only frozen responses. Envelopes model reservation before lookup, never debit Gnosi."""
    def __init__(self, replies: dict[str, Row], limit: Decimal = Decimal(0)):
        if not limit.is_finite() or limit < 0:
            raise ValueError("Invalid simulation limit")
        self.limit = limit
        self.used = Decimal(0)
        self.replies = deepcopy(replies)
        self.seen: set[str] = set()

    def lookup(self, identity: str) -> Row | None:
        reply = self.replies.get(identity)
        if not reply:
            return None
        cost = reply["estimate"]
        if not isinstance(cost, Decimal) or not cost.is_finite() or cost < 0:
            raise ValueError("Invalid simulated reservation")
        if identity not in self.seen:
            if cost > self.limit - self.used:
                return None
            self.used += cost
            self.seen.add(identity)
        return deepcopy(reply)


def _bounded_edit(body: str, proposed: str) -> bool:
    """Allow suffix recovery or replacement of exactly one intact sentence."""
    if any(c.isspace() and c != " " for c in proposed):
        return False
    if proposed.startswith(body + " "):
        return bool(proposed[len(body):].strip())
    if "\n" in body or "\n" in proposed:
        return False
    old, new = (re.split(r"(?<=[.!?]) +", text) for text in (body, proposed))
    return (len(old) == len(new) > 1 and sum(a != b for a, b in zip(old, new)) == 1
            and all(s.strip() and s.endswith((".", "!", "?")) for s in new))


def verify(notes: list[Row], index: int, proposed: str, tools: Evidence, language: str) -> str:
    """Independent mechanical veto. The original is never modified, even on failure."""
    trial = deepcopy(notes)
    original = trial[index]
    body = original["body_md"]
    if (not body.strip() or not _bounded_edit(body, proposed) or len(proposed) > 1250
            or any(t in proposed for t in ("\0", "://", "[[", "]]", "<", ">"))):
        return "unsafe_change"
    original["body_md"] = proposed
    warnings: list[str] = []
    check_final_notes([original], warnings, language)
    if tools.issue(original) or mismatched_fields(original, language):
        return "source_or_language"
    if warnings or original.get("review_status") == "pending" or not supported_note(proposed, [original], language):
        return "unsupported"
    if (sum(n["body_md"] == proposed for n in trial) != 1
            or coherence_observations(trial, language) != coherence_observations(notes, language)):
        return "coherence"
    return ""


def investigate(tools: Evidence, note: Row, ideas: list[Row]) -> Row:
    citations = records(note.get("citations"))
    segments = sorted({str(c["segment_id"]) for c in citations})
    context = {key: tools.neighbours(key) for key in segments}
    query = next((idea["text"] for idea in ideas if idea["status"] == "unverified"), "")
    hits = tools.search(segments[0], query[:160]) if query else []
    return dict(context=context, hits=hits, citations=len(citations))


def _review_case(case: Row, missing: list[Row], drafts: list[Row], notes: list[Row],
                 tools: Evidence, language: str, simulation: Simulation | None) -> None:
    i = case["note"]
    note = notes[i]
    key = case["key"]
    body = note["body_md"]
    candidates = []
    for pos in sorted({a["draft"] for a in missing}):
        draft = drafts[pos]
        text = draft["body_md"]
        if (draft.get("citations") and not tools.issue(draft)
                and all(c in note["citations"] for c in draft["citations"])
                and missing_sentences(text, body)):
            candidates.append(text)
    if len(set(candidates)) == 1:
        candidate = candidates[0]
        failure = verify(notes, i, candidate, tools, language)
        case.update(candidate=candidate, veto=failure, status="rolled_back" if failure else "needs_audit")
    if simulation and case["status"] != "needs_audit":
        for tier in ("economy", "expert"):
            request = canonical_hash([key, tier, case.get("candidate"), case.get("veto")])
            case.setdefault("requests", []).append(request)
            response = simulation.lookup(request)
            if not response:
                break
            if response.get("action") == "escalate" and response.get("reason") and tier == "economy":
                case["reason"] = response["reason"]
                continue
            proposal = response.get("proposal")
            if isinstance(proposal, str):
                failure = verify(notes, i, proposal, tools, language)
                audit = canonical_hash([request, "independent", proposal])
                case["audit"] = audit
                verdict = simulation.lookup(audit) if not failure else None
                case.update(candidate=proposal, veto=failure, status="rolled_back" if failure else
                            "simulated" if verdict and verdict.get("approved") is True else "needs_audit")
                if verdict and verdict.get("approved") is False:
                    case["status"] = "rolled_back"
            break



def _coverage_batches(cases: list[Row], tools: Evidence, reverse: list[Row]) -> list[Row]:
    # Batches are indices, not approvals. Keep the individual cases and all vetoes.
    batches = []
    by_source: dict[tuple[int, ...], list[Row]] = {}
    for case in cases:
        if case["code"] == "coverage":
            books = tuple(sorted({tools.source[k] for k in reverse[case["note"]]["segments"]}))
            by_source.setdefault(books, []).append(case)
    for group in by_source.values():
        for start in range(0, len(group), 4):
            chunk = group[start:start+4]
            batches.append(dict(keys=[c["key"] for c in chunk], priority=min(c["priority"] for c in chunk),
                                ideas=list(dict.fromkeys(uid for c in chunk for uid in c["ideas"]))))
    return batches


def review(origins: list[Row], drafts: list[Row], notes: list[Row], language: str,
           *, simulation: Simulation | None = None, previous: Row | None = None,
           warnings: list[str] | None = None, receipts: tuple[Retention, ...] = ()) -> Row:
    tools = Evidence(origins)
    sample_key = canonical_hash(["shadow-3", tools.digest, language, drafts, notes, warnings or [],
                               sorted((v.key, v.retained, v.prompt) for v in receipts)])
    identity = canonical_hash([REVISION, sample_key])
    if (simulation is None and previous and previous.get("identity") == identity
            and previous.get("mode") == "local" and previous.get("seal") == canonical_hash(
                {k: v for k, v in previous.items() if k != "seal"})):
        return deepcopy(previous)
    ideas = inventory(drafts, notes)
    calibrate(tools, drafts, notes, ideas, language, receipts)
    reverse = trace(tools, ideas, notes, language)
    grouped: list[list[Row]] = [[] for _ in notes]
    for idea in ideas:
        for i in idea["candidates"]:
            grouped[i].append(idea)
    cases: list[Row] = []
    investigations = 0
    def priority(i: int) -> int:
        if notes[i].get("review_status") == "pending" or notes[i].get("claim_findings"):
            return 0
        if reverse[i]["unsupported"] or any(a.get("conflict") for a in grouped[i]):
            return 1
        if any(a["trace"]["reasons"] for a in grouped[i] if a["status"] == "unverified"):
            return 2
        return 3 if any(a["status"] == "unverified" for a in grouped[i]) else 4

    for i in sorted(range(len(notes)), key=priority):
        note = notes[i]
        issue = tools.issue(note)
        related = grouped[i]
        missing = [a for a in related if a["status"] == "unverified"]
        code = issue or ("semantic" if note.get("review_status") == "pending" or note.get("claim_findings")
                         else "coverage" if missing else "semantic" if reverse[i]["unsupported"] else "sample")
        # A stable spot check per document, independent of the model's positive verdicts.
        if code == "sample" and i != int(sample_key[:8], 16) % len(notes):
            continue
        key = canonical_hash([identity, i, code])
        case: Row = dict(note=i, key=key, severity=severity(code), code=code, status="open",
                         ideas=[a["id"] for a in missing], before=canonical_hash(note))
        case["priority"] = 0 if issue else priority(i)
        cases.append(case)
        if issue:
            continue
        if investigations >= 8:
            case["status"] = "deferred"
            continue
        investigations += 1
        case["evidence"] = investigate(tools, note, related)
        if code == "sample":
            case["status"] = "spot_check_requested"
            continue
        _review_case(case, missing, drafts, notes, tools, language, simulation)
    batches = _coverage_batches(cases, tools, reverse)
    report: Row = dict(reverse=reverse, batches=batches, identity=identity, revision=REVISION, automatic_approval=False,
                       mode="simulation" if simulation else "local", provider_usd="0",
                       simulated_usd=str(simulation.used) if simulation else "0",
                       warnings=list(warnings or []), inventory=ideas, cases=cases,
                       drafts=[dict(title=d.get("title"), digest=canonical_hash(d),
                                    citations=deepcopy(d.get("citations", []))) for d in drafts],
                       destinations=[canonical_hash(n) for n in notes],
                       unmapped=[a["id"] for a in ideas if a["status"] == "unmapped"])
    report["seal"] = canonical_hash(report)
    return report
