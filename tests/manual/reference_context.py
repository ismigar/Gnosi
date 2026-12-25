"""Apply a reviewed offline source audit. Never infer semantic support from a text match."""
from copy import deepcopy
from hashlib import sha256
import json
import re


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def marker(text):
    return bool(re.fullmatch(r"\[ids:\s*\d+(?:\s*,\s*\d+)*\]", text.strip()))


def apply_review(cases, originals, pages, decisions):
    """Keys are (reading, idea). Pages are bound to a verified PDF digest and page number."""
    pending = {tuple(key) for case in cases for key in case["pending"]}
    if not pending or pending != set(decisions) or pending != set(originals):
        raise ValueError("Incomplete or unexpected review")
    for key, decision in decisions.items():
        old = originals[key]
        state, new = decision["state"], decision["replacement"]
        if decision["before"] != digest([key, old]) or not decision["reason"].strip():
            raise ValueError("Stale decision")
        if marker(old):
            if state != "metadata" or new or decision["evidence"]:
                raise ValueError("Invalid metadata")
            continue
        if state not in {"confirmed", "corrected", "unresolved", "interpretation"}:
            raise ValueError("Unknown decision")
        if (not decision["evidence"] or not isinstance(new, str)
                or (not new.strip() or new.strip() == old.strip() if state == "corrected" else bool(new))):
            raise ValueError("Invalid amendment")
        for number, expected in decision["evidence"]:
            if type(number) is not int or number < 1:
                raise ValueError("Invalid page")
            pdf, text = pages[key[0], number]
            if not text.strip() or digest([key[0], pdf, number, text]) != expected:
                raise ValueError("Source drift")
    result = deepcopy(cases)
    for case in result:
        if not case["pending"]:
            continue
        case.update(invalidate=True, automatic_approval=False)
        previous, case["pending"] = case["pending"], []
        seen = {tuple(k) for k, _ in case["claims"]} | {tuple(k) for k in case["excluded"]}
        for pair in previous:
            key = tuple(pair)
            if key[0] != case["reading"] or key in seen:
                raise ValueError("Misbound or duplicate idea")
            seen.add(key)
            decision = decisions[key]
            if decision["state"] == "metadata":
                case["excluded"].append(pair)
            elif decision["state"] in {"confirmed", "corrected"}:
                case["claims"].append([pair, decision["replacement"] or originals[key]])
            else:
                case["pending"].append(pair)
    return result
