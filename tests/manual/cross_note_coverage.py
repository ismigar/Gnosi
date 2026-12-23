"""Offline cross-note audit. A retrieval score alone cannot discharge an omission."""
from collections import defaultdict

from reference_context import digest


def alternatives(item, notes):
    key, pos = item["reading"], item["note"]
    if type(pos) is not int or not 1 <= pos <= len(notes[key]):
        raise ValueError("Invalid origin")
    return {i: body for i, body in enumerate(notes[key], 1) if i != pos}


def review_key(item, notes):
    return digest([item, notes[item["reading"]]])


def reconcile(items, notes, reviews):
    """Preserve local states. Require a reviewed literal witness in a different note."""
    groups = defaultdict(list)
    used, origins = set(), {}
    for item in items:
        other = alternatives(item, notes)
        key = review_key(item, notes)
        warning = item["warning"]
        origin = item["reading"], item["note"]
        if origins.setdefault(warning, origin) != origin or key in used:
            raise ValueError("Repeated or displaced reference")
        used.add(key)
        local = item["local"]
        if local not in {"present", "missing", "partial"}:
            raise ValueError("Unknown coverage")
        witness = reviews.get(key)
        if key in reviews:
            if local == "present" or not witness:
                raise ValueError("Unexpected review")
            target, quote = witness["target"], witness["quote"]
            if (type(target) is not int or target not in other or not quote.strip()
                    or quote not in other[target] or not witness["reason"].strip()):
                raise ValueError("Unbound evidence")
        groups[warning].append(dict(item, evidence=witness, retained=local == "present" or bool(witness)))
    if not set(reviews) <= used:
        raise ValueError("Stale reviews")
    return {wid: dict(items=rows, complete=all(row["retained"] for row in rows), automatic_approval=False)
            for wid, rows in groups.items()}
