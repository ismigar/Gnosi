"""Aggregate reviewed omissions without changing coverage or granting approval."""
from reference_context import digest

# These codes describe the missing portion, not the importance of the whole idea.
MATERIAL = {"thesis", "reasoning", "qualification", "essential_example"}
OPTIONAL = {"illustration", "precision", "repetition", "metadata"}


def classify(groups, notes, decisions):
    """Bind each editorial judgement to a specific reading, edition and reference."""
    reports, seen = {}, set()
    for warning, group in groups.items():
        details = []
        origin = None
        for item in group["items"]:
            key, pos = item["reading"], item["note"]
            if (item["warning"] != warning or type(pos) is not int or not 1 <= pos <= len(notes[key])
                    or origin not in (None, (key, pos))):
                raise ValueError("Displaced warning")
            origin = key, pos
            if item["retained"] is True:
                continue
            if item["retained"] is not False or item["local"] not in {"partial", "missing"}:
                raise ValueError("Unexpected coverage")
            identity = digest([item, notes[key]])
            if identity in seen or identity not in decisions:
                raise ValueError("Missing or repeated decision")
            seen.add(identity)
            code, reason = decisions[identity]
            if code not in MATERIAL | OPTIONAL or not reason.strip():
                raise ValueError("Unjustified assessment")
            details.append(dict(identity=identity, idea=item["id"], code=code, reason=reason,
                                material=code in MATERIAL))
        if details:
            reports[warning] = dict(reading=origin[0], note=origin[1], decisions=details,
                                    needs_edit=any(d["material"] for d in details), automatic_approval=False)
    if set(decisions) != seen:
        raise ValueError("Unused decision")
    return reports
