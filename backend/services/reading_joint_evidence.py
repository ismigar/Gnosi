"""Joint support is an explicit reviewer judgment, never inferred from proximity."""
from backend.domains.llm_wiki.claim_alignment import _SEPARATOR, clauses
from backend.services.reading_claim_guard import _ASSERTION, conflict
from backend.services.reading_claim_logic import challenge


def restore(parts, catalog):
    """Expand only IDs in the active source window. Never accept model-supplied quotes."""
    if not isinstance(parts, list) or not parts:
        raise ValueError("Missing joint evidence")
    result = []
    for row in parts:
        if not isinstance(row, dict) or set(row) != {"part", "spans"}:
            raise ValueError("Invalid joint mapping")
        ids = row["spans"]
        if not isinstance(ids, list) or not ids or any(type(s) is not str or s not in catalog for s in ids):
            raise ValueError("Invalid joint source")
        result.append(dict(part=row["part"], citations=[catalog[s].copy() for s in ids]))
    return result


def witnesses(check):
    if "joint" not in check:
        yield check
    else:
        for part in check["joint"]:
            yield from part["citations"]


def binding(check, note):
    """Bind the entire ordered partition. A member is not a standalone endorsement."""
    if "joint" not in check:
        return (check["unit"], check["page"], check["quote"])
    parts = check["joint"]
    if (check["status"] not in {"faithful", "elsewhere"}
            or not isinstance(parts, list) or not parts):
        raise ValueError("Invalid joint verdict")
    signature, distinct = [], set()
    for row in parts:
        if not isinstance(row, dict) or set(row) != {"part", "citations"}:
            raise ValueError("Invalid joint evidence")
        part, citations = row["part"], row["citations"]
        if (type(part) is not str or not part.strip() or not isinstance(citations, list)
                or not citations or any(c not in note["citations"] for c in citations)):
            raise ValueError("Unbound joint evidence")
        keys = {(c["page"], c["quote"]) for c in citations}
        if len(keys) != len(citations):
            raise ValueError("Repeated joint citation")
        signature.append((part, tuple(sorted(keys))))
        distinct.update(keys)
    if (len(distinct) < 2 or "".join(p for p, _ in signature) != check["evidence"]
            or parts[0]["citations"][0] != dict(page=check["page"], quote=check["quote"])):
        raise ValueError("Incomplete joint coverage")
    return (check["unit"], tuple(signature))


def _assertions(text):
    # A reviewer may bundle several assertions into one part. The strongest
    # lexical match for the whole field can mask conflicts in weaker clauses.
    yield text
    for clause in clauses(text):
        if clause != text:
            yield clause
        parts = [p for p in _SEPARATOR.split(clause) if _ASSERTION.search(p)]
        if len(parts) > 1:
            yield from parts


def conflicts(check):
    """Veto conflicts within each part and across the full claim. Never infer support."""
    if "joint" not in check:
        return False
    heading = check["unit"].endswith("T")
    all_quotes = [c["quote"] for c in witnesses(check)]
    for row in check["joint"]:
        part = row["part"].strip()
        quotes = [c["quote"] for c in row["citations"]]
        if part in all_quotes and part not in quotes:
            return True
        if any(conflict(c, quotes, heading=heading) for c in _assertions(part)):
            return True
        if len(quotes) == 1 and challenge(part, quotes).get("reason"):
            return True
    return any(conflict(c, all_quotes, heading=heading) for c in _assertions(check["evidence"]))
