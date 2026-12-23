"""Address only current draft fields. Never grant the editor a whole-note replacement."""
from copy import deepcopy

from backend.domains.llm_wiki.synthesis_grounding import _pieces
from backend.services.reading_source_evidence import locations

PROTOCOL = "source-inventory-recovery-v2"
GUIDE = (
    " Judge every key independently against its cited source. T is the title, S a body sentence,"
    " Y a synthesis line. Check all clauses. Support in a different field cannot excuse distortion,"
    " added intent, conditions, or lost degree. Use uncertain if unsure."
)
PATCH = (
    ' Return only {"patches":[{"unit":"N1T","text":"replacement"}]}. Replace only flagged units'
    " in the requested language, preserving support and scope. No new claims or citations."
)


def units(notes):
    pairs = locations(notes)
    for i, note in enumerate(notes, 1):
        pairs[f"N{i}T"] = (i, note["title"])
        for j, text in enumerate(note["thesis"], 1):
            pairs[f"N{i}Y{j}"] = (i, text)
    return pairs


def targets(notes, issues):
    pairs = units(notes)
    allowed = set()
    for issue in issues:
        i = issue["note"]
        if issue["status"] == "local_check":
            prefix = f"N{i}" + {"title": "T", "body_md": "S"}[issue["field"]]
            allowed.update(key for key in pairs if key.startswith(prefix))
        else:
            key = issue["unit"]
            if key not in pairs or pairs[key][0] != i:
                raise ValueError("Invalid repair target")
            allowed.add(key)
    if not allowed:
        raise ValueError("Missing repair target")
    return sorted(allowed)


def apply_patches(notes, issues, raw):
    """Apply atomically, retaining order, anchors, separators and untouched fields."""
    allowed = targets(notes, issues)
    required = {f["unit"] for f in issues if f["status"] != "local_check"}
    pairs = units(notes)
    if set(raw) != {"patches"} or not isinstance(raw["patches"], list) or not raw["patches"]:
        raise ValueError("Missing patches")
    updates = {}
    for patch in raw["patches"]:
        if not isinstance(patch, dict) or set(patch) != {"unit", "text"}:
            raise ValueError("Invalid patch")
        key, text = patch["unit"], patch["text"]
        if (key not in allowed or key in updates or not isinstance(text, str) or not text.strip()
                or text.strip() == pairs[key][1].strip() or len(_pieces(text)[1]) != 1
                or "<resource-thesis>" in text or "</resource-thesis>" in text):
            raise ValueError("Unscoped or ineffective edit")
        updates[key] = text.strip()
    if not required <= updates.keys():
        raise ValueError("Incomplete repair")
    result = [deepcopy(note) for note in notes]
    for i, note in enumerate(result, 1):
        note["title"] = updates.get(f"N{i}T", note["title"])
        note["thesis"] = [updates.get(f"N{i}Y{j}", line) for j, line in enumerate(note["thesis"], 1)]
        body = note["body_md"]
        parts, positions = _pieces(body)
        for j, pos in enumerate(positions, 1):
            key = f"N{i}S{j}"
            if key in updates:
                parts[pos] = parts[pos].replace(parts[pos].strip(), updates[key], 1)
        note["body_md"] = body.replace(body.strip(), "".join(parts), 1)
    if units(result) != {key: (i, updates.get(key, text)) for key, (i, text) in pairs.items()}:
        raise ValueError("Repair changed sentence boundaries")
    return result
