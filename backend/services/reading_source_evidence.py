"""Model-selected locations, with text restored only from the current source and notes."""
from backend.domains.llm_wiki.synthesis_grounding import _pieces


def locations(notes):
    result = {}
    for number, note in enumerate(notes, 1):
        parts, positions = _pieces(note["body_md"])
        if not positions:
            raise ValueError("No verifiable sentences")
        for index, j in enumerate(positions, 1):
            result[f"N{number}S{index}"] = (number, parts[j].strip())
    return result


def expand(raw, notes, catalog, pairs):
    """Reject absent or unrelated pointers before any verdict can be acted on."""
    if set(raw) != {"checks"} or not isinstance(raw["checks"], list):
        raise ValueError("Invalid review structure")
    checks, located = [], set()
    for item in raw["checks"]:
        if set(item) != {"sentence", "source", "status", "reason", "from_note"}:
            raise ValueError("Invalid review fields")
        key, pointer = item["sentence"], item["source"]
        if key not in pairs or pointer not in catalog:
            raise ValueError("Unknown note or source pointer")
        pos, evidence = pairs[key]
        source = catalog[pointer]
        status = item["status"]
        if status in {"faithful", "elsewhere"} and source not in notes[pos-1]["citations"]:
            raise ValueError("Evidence outside selected citations")
        check = dict(source, note=pos, evidence=evidence, status=status, reason=item["reason"])
        if status == "elsewhere":
            check["from_note"] = item["from_note"]
        elif type(item["from_note"]) is not int or item["from_note"] != 0:
            raise ValueError("Unexpected cross-reference")
        checks.append(check)
        if status not in {"optional", "omission"}:
            located.add(key)
    if located != pairs.keys():
        raise ValueError("Unchecked note sentence")
    return dict(checks=checks)
