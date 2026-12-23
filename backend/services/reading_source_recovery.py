"""Private source trial. Keep work on abstention without granting editorial credit."""
from copy import deepcopy

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_source_fields import apply_patches

INVENTORY = (
    "Before drafting, identify distinct essential ideas from these pages. Preserve the argument,"
    " conditions, attribution and necessary examples together. Return ideas with a concise claim,"
    " its reasoning or limits in context and the minimal supporting span IDs. No external facts."
)


def bind_inventory(raw, citation):
    """Expand model pointers only against this window's immutable source."""
    if set(raw) != {"ideas"} or not isinstance(raw["ideas"], list) or not raw["ideas"]:
        raise ValueError("Missing idea inventory")
    ideas = []
    seen = set()
    for item in raw["ideas"]:
        if (not isinstance(item, dict) or set(item) != {"claim", "context", "spans"}
                or any(not isinstance(item[k], str) or not item[k].strip() for k in ("claim", "context"))
                or not isinstance(item["spans"], list) or not item["spans"]
                or not all(isinstance(s, str) for s in item["spans"])
                or len(set(item["spans"])) != len(item["spans"])):
            raise ValueError("Invalid idea inventory")
        key = " ".join(item["claim"].casefold().split())
        if key in seen:
            raise ValueError("Duplicate idea")
        seen.add(key)
        ideas.append(dict(claim=item["claim"], context=item["context"],
                          citations=[citation(s) for s in item["spans"]]))
    return dict(ideas=ideas)


def anchors(ideas, notes):
    """Structural trace only. Citation overlap cannot establish semantic coverage."""
    links = []
    for idea in ideas:
        matches = [i for i, note in enumerate(notes, 1)
                   if all(c in note["citations"] for c in idea["citations"])]
        if not matches:
            raise ValueError("Missing idea evidence in draft")
        links.append(matches)
    return links


class PendingReview(ValueError):
    """Only exhausted editorial repairs permit moving on to the next window."""


def recover(initial, progress, review, validate, edit, verify):
    """Single bounded loop. A failed gate never returns an edition."""
    notes = deepcopy(initial)
    seen = {canonical_hash(notes)}
    progress["repairs"] = 0
    while True:
        progress["quarantine"] = dict(notes=notes, pending="review")
        issues = review(notes)
        if not issues:
            progress["quarantine"]["pending"] = "integrity"
            edition, issues = validate(notes)
            if not issues:
                progress["quarantine"]["pending"] = "verification"
                issues = verify(notes)
                if not issues:
                    return edition
        progress["quarantine"]["pending"] = sorted({item["note"] for item in issues})
        if progress["repairs"] >= 2:
            raise PendingReview("Repair limit reached")
        progress["repairs"] += 1
        updated = apply_patches(notes, issues, edit(notes, issues))
        digest = canonical_hash(updated)
        if digest in seen:
            raise PendingReview("Repeated draft")
        seen.add(digest)
        notes = updated


def restore_links(ideas, draft):
    """Propose exact inventory spans only on unique reciprocal majority overlap.

    Score against the immutable draft. A proposal must never seed another.
    The reviewer and final verifier still have to support every new link.
    """
    def evidence(row):
        return {(c["page"], c["quote"]) for c in row["citations"]}

    notes = deepcopy(draft)
    originals = [evidence(note) for note in draft]
    additions = []
    for idea in ideas:
        refs = evidence(idea)
        overlaps = [len(refs & source) for source in originals]
        best = max(overlaps)
        if best == len(refs):
            continue
        if overlaps.count(best) != 1 or best * 2 <= len(refs):
            raise ValueError("Ambiguous idea evidence")
        i = overlaps.index(best)
        if best * 2 <= len(originals[i]):
            raise ValueError("Insufficient note overlap")
        for citation in idea["citations"]:
            if citation not in notes[i]["citations"]:
                notes[i]["citations"].append(deepcopy(citation))
                additions.append(dict(note=i+1, **citation))
    return notes, additions
