"""Rebase verified editorial corrections onto the six grouped drafts offline.

Run like replay_consolidation.py. A passing result is editorial evidence only.
Never modify the frozen jobs or infer that the reader did this unaided.
"""
from copy import deepcopy

from replay_consolidation import load, replay

from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.reading_language import AUTO, reading_language
from backend.domains.llm_wiki.resource_thesis import extract
from backend.services.reading_edition import revalidate

EDITIONS = "7603dfca743199be840dbf2de34af745589a52966b50813444acf9239ab999bb"


def rebase(plan, grouped, edition):
    """Keep edits touching the same consolidated note together, including transitive overlaps."""
    positions = {}
    for i, old in enumerate(plan["notes"], 1):
        matches = [j for j, new in enumerate(grouped["notes"], 1)
                   if old["body_md"] in new["body_md"] and all(c in new["citations"] for c in old["citations"])]
        if len(matches) != 1:
            raise ValueError("Ambiguous draft lineage")
        positions[i] = matches[0]
    if set(positions.values()) != set(range(1, len(grouped["notes"]) + 1)):
        raise ValueError("Unaccounted consolidated note")
    result = deepcopy(edition)
    result["plan_hash"] = canonical_hash(grouped)
    groups = []
    for edit in result["edits"]:
        targets = {positions[i] for i in edit["replaces"]}
        overlap = [g for g in groups if targets.intersection(g[0])]
        parts = []
        for g in overlap:
            groups.remove(g)
            targets.update(g[0])
            parts.extend(g[1])
        groups.append((targets, parts + [edit]))
    result["edits"] = []
    for targets, parts in sorted(groups, key=lambda g: min(g[0])):
        merged = dict(replaces=sorted(targets), citations=[])
        for field, separator in (("title", " · "), ("body_md", "\n\n"), ("reason", " ")):
            merged[field] = separator.join(p[field] for p in parts)
        for part in parts:
            for citation in part["citations"]:
                if citation not in merged["citations"]:
                    merged["citations"].append(citation)
        result["edits"].append(merged)
    return result


def resolve():
    from pathlib import Path

    plans = dict(replay())
    rows = load("Etapa-3.2-ter/inputs.json")
    editions = {k: load(f"Etapa-3.2-bis/Revisio/{k}.json")["edition"] for k in plans}
    if canonical_hash(editions) != EDITIONS:
        raise ValueError("Editorial source changed")
    for name, grouped in plans.items():
        row = rows[name]
        plan = load(f"Etapa-3.2-bis/{name}-plan.json")
        if grouped != load(f"Etapa-3.3/Consolidacio/{name}.json")["plan"]:
            raise ValueError("Consolidated sample changed")
        origin = load(row["origin"])
        edition = rebase(plan, grouped, editions[name])
        verified = revalidate(grouped, edition, origin, Path(row["pdf"]), row["sha256"], "ca")
        summary = edition["answer"]["summary"]
        language = reading_language(AUTO, [origin], {})
        issues = list(verified["issues"])
        if any(n.get("review_status") == "pending" or mismatched_fields(n, "ca") for n in verified["notes"]):
            issues.append("Pending or wrong note language")
        if mismatched_fields({"body_md": summary.partition("<resource-thesis>")[0]}, "ca"):
            issues.append("Summary language")
        if language != AUTO and mismatched_fields({"body_md": " ".join(extract(summary))}, language):
            issues.append("Thesis language")
        if issues:
            raise ValueError(f"{name}: {issues}")
        yield name, grouped, edition, verified


if __name__ == "__main__":
    total = 0
    for case, _, _, checks in resolve():
        count = len(checks["pending_originals"])
        total += count
        print(case, count, "editorial resolutions")
    if total != 12:
        raise ValueError("Unexpected review count")
