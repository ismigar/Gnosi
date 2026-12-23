"""Count reviewed offline rejections by idea, keeping grouped edits separate."""
from collections import Counter

from reference_context import digest


def audit(editions, sources, reviews):
    """Bind the reviewer to exact draft, source pages, plan and rejected attempt."""
    rows, seen, used = {}, set(), set()
    groups = 0
    for key, (plan, result) in editions.items():
        for unit, attempt in zip(plan["units"], result["attempts"], strict=True):
            ids = unit["ideas"]
            if not ids or ids != attempt["ideas"]:
                raise ValueError("Misaligned ideas")
            for idea in ids:
                if idea in seen:
                    raise ValueError("Repeated idea")
                seen.add(idea)
            if attempt["status"] != "unsupported":
                continue
            groups += 1
            pos = attempt["draft_position"]
            notes = result["draft"]["edits"]
            if type(pos) is not int or not 0 <= pos < len(notes) or pos not in unit["positions"]:
                raise ValueError("Displaced draft")
            note = notes[pos]
            if not any(v["text"].strip() and v["text"].strip() in note["body_md"]
                       for v in [unit, *unit.get("alternatives", [])]):
                raise ValueError("Missing draft proposal")
            cited = {q["page"] for q in note["citations"]}
            for idea in ids:
                token = digest([key, idea, unit, attempt, note, sources[key]])
                decision, pages, reason = reviews[token]
                if (decision not in {"supported", "extend", "revise"} or not reason.strip()
                        or not pages or not set(pages) <= sources[key].keys()
                        or any(not sources[key][p].strip() for p in pages)):
                    raise ValueError("Incomplete review")
                if decision == "supported" and not set(pages) <= cited:
                    raise ValueError("Evidence beyond cited pages")
                if decision == "extend" and set(pages) <= cited:
                    raise ValueError("Missing additional page")
                used.add(token)
                rows[idea] = (key, pos + 1, decision, pages, reason)
    if used != reviews.keys():
        raise ValueError("Stale review")
    return dict(rows=rows, counts=dict(Counter(row[2] for row in rows.values())),
                proposals=groups, automatic_approval=False)
