"""Model-selected locations, with text restored only from the current source and notes."""
from backend.domains.llm_wiki.synthesis_grounding import _pieces
from backend.services.reading_joint_evidence import binding, restore

DIRECT_VERDICTS = ("faithful", "optional", "omission", "contradiction", "uncertain")


def verdicts(notes) -> dict[str, int | None]:
    """Map each available verdict to its origin, if it is a cross-note check."""
    result: dict[str, int | None] = dict.fromkeys(DIRECT_VERDICTS)
    if len(notes) > 1:
        result.update({f"elsewhere:N{i}": i for i in range(1, len(notes) + 1)})
    return result


def locations(notes):
    result = {}
    for number, note in enumerate(notes, 1):
        parts, positions = _pieces(note["body_md"])
        if not positions:
            raise ValueError("No verifiable sentences")
        for index, j in enumerate(positions, 1):
            result[f"N{number}S{index}"] = (number, parts[j].strip())
    return result


def expand(raw, notes, catalog, pairs, *, scoped=False):
    """Reject absent or unrelated pointers before any verdict can be acted on."""
    if not isinstance(raw, dict) or set(raw) != {"checks"} or not isinstance(raw["checks"], list):
        raise ValueError("Invalid review structure")
    checks, located = [], set()
    origins = verdicts(notes)
    for item in raw["checks"]:
        if not isinstance(item, dict) or set(item) != {"sentence", "source", "status", "reason"}:
            raise ValueError("Invalid review fields")
        key, pointer = item["sentence"], item["source"]
        if not isinstance(key, str) or not isinstance(pointer, str) or key not in pairs or pointer not in catalog:
            raise ValueError("Unknown note or source pointer")
        pos, evidence = pairs[key]
        source = catalog[pointer]
        status = item["status"]
        if not isinstance(status, str) or status not in origins:
            raise ValueError("Invalid review verdict")
        start = origins[status]
        if start is not None:
            if start == pos:
                raise ValueError("Invalid cross-note evidence")
            status = "elsewhere"
        if status in {"faithful", "elsewhere"} and source not in notes[pos-1]["citations"]:
            raise ValueError("Evidence outside selected citations")
        check = dict(source, note=pos, evidence=evidence, status=status, reason=item["reason"])
        if scoped:
            check["unit"] = key
        if start is not None:
            check["from_note"] = start
        checks.append(check)
        if status not in {"optional", "omission"}:
            located.add(key)
    if located != pairs.keys():
        raise ValueError("Unchecked note sentence")
    return dict(checks=checks)


def expand_panel(raw, notes, catalog, panel, fields, *, screening=False):
    """Bind the panel target separately from a supplementary covering field."""
    if not isinstance(raw, dict) or set(raw) != {"checks"} or not isinstance(raw["checks"], list):
        raise ValueError("Invalid review structure")
    checks, located, flagged = [], set(), []
    for item in raw["checks"]:
        if not isinstance(item, dict) or set(item) != {"target", "cover", "source", "status", "reason"}:
            raise ValueError("Invalid review fields")
        target, cover, span = item["target"], item["cover"], item["source"]
        joint = restore(span, catalog) if isinstance(span, list) else None
        if joint:
            span = item["source"][0]["spans"][0]
        if (not all(isinstance(v, str) for v in (target, cover, span, item["reason"]))
                or target not in panel or span not in catalog or not item["reason"].strip()):
            raise ValueError("Unknown note or source pointer")
        status = item["status"]
        if screening and status == "faithful_recheck":
            flagged.append(target)
            status = "faithful"
        if status == "elsewhere":
            if cover not in fields or fields[cover][0] == panel[target][0]:
                raise ValueError("Invalid cross-note evidence")
            key = cover
        elif status in (*DIRECT_VERDICTS, "proposed") and cover == "direct":
            key = target
            if status not in {"optional", "omission"}:
                located.add(target)
        else:
            raise ValueError("Invalid review verdict")
        pos, evidence = fields[key]
        source = catalog[span]
        cited = source in notes[pos - 1]["citations"]
        if status in {"faithful", "elsewhere"} and not cited:
            raise ValueError("Evidence outside selected citations")
        if status == "proposed" and cited:
            raise ValueError("Already cited evidence")
        check = dict(source, note=pos, unit=key, evidence=evidence, status=status, reason=item["reason"])
        if joint:
            check["joint"] = joint
            binding(check, notes[pos - 1])
        if status == "elsewhere":
            check.update(target=target, from_note=panel[target][0])
        checks.append(check)
    if located != panel.keys():
        raise ValueError("Unchecked note sentence")
    return checks, flagged
