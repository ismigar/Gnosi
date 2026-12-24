"""Replay only the grouping decisions from frozen hybrid editions, without providers.

Use the same phase directory and PYTHONPATH as replay_hybrid_reading.py.
Keep singles unchanged. A grouped draft still needs its separate editorial review.
"""
from copy import deepcopy
import sys

from replay_hybrid_reading import PLANS_HASH, load

from backend.domains.llm_wiki.consolidation_sources import bind_absorbed
from backend.domains.llm_wiki.pre_review_consolidation import (
    _apply_consolidation,
    _consolidate_schema,
    _validate_consolidation,
    protect_consolidation,
)
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_local_model import offline


def regroup(plan, edition, origin):
    notes = plan["notes"]
    if edition["plan_hash"] != canonical_hash(plan) or edition["origin_hash"] != canonical_hash(origin):
        raise ValueError("Source or plan changed")
    decision = dict(merge=[], keep=[], drop=[])
    for edit in edition["edits"]:
        first, *others = edit["replaces"]
        if others:
            decision["merge"].append(dict(into=first, absorb=others, title=edit["title"], body_md=edit["body_md"]))
        else:
            decision["keep"].append(first)
    _validate_consolidation(decision, _consolidate_schema(len(notes)), len(notes))
    protect_consolidation(notes, decision)
    result = deepcopy(plan)
    _apply_consolidation(result, notes, decision)
    chunk = dict(id="sample", origin_id=origin.get("id"), segments=origin["segments"])
    if not bind_absorbed(chunk, result, notes, decision):
        return deepcopy(plan)
    for old in notes:
        if old.get("review_status") == "pending" and old not in result["notes"]:
            raise ValueError("Pending draft changed")
        if not any(old["body_md"] in n["body_md"] and old["title"] in (n["title"] + "\n" + n["body_md"])
                   and all(c in n["citations"] for c in old["citations"]) for n in result["notes"]):
            raise ValueError("Original text or evidence missing")
    return result


def replay():
    sys.addaudithook(offline)
    cases = {f"{arm}-{book}" for arm in "AB" for book in ("L02", "L07", "L08")}
    frozen = load("Etapa-3.3/freeze.json")
    rows = load("Etapa-3.2-ter/inputs.json")
    plans = {n: load(f"Etapa-3.2-bis/{n}-plan.json") for n in cases}
    if set(frozen) != cases or set(rows) != cases or canonical_hash(plans) != PLANS_HASH:
        raise ValueError("Changed inputs")
    for name in sorted(cases):
        edition = load(f"Etapa-3.3/{name}.json")
        if canonical_hash(edition) != frozen[name]:
            raise ValueError("Changed edition")
        yield name, regroup(plans[name], edition, load(rows[name]["origin"]))


if __name__ == "__main__":
    for case, grouped in replay():
        print(case, len(grouped["notes"]), "drafts with original evidence")
