"""Offline benchmark. Keep editorial metadata separate from source-backed targets."""
from copy import deepcopy

from reference_context import digest


def resolve(cases, corrections, pages):
    """Apply a reviewed disposition to every pending comment and empty case."""
    result = deepcopy(cases)
    seen = set()
    for case in result:
        warning = case["warning"]
        if warning in seen:
            raise ValueError("Repeated warning")
        seen.add(warning)
        if case["claims"] and not case["pending"]:
            if warning in corrections:
                raise ValueError("Unexpected correction")
            continue
        change = corrections[warning]
        if change["before"] != digest(case):
            raise ValueError("Stale case")
        reading = case["reading"]
        if case["pending"]:
            key, = case["pending"]
            comment = change["comment"]
            if (key[0] != reading or not comment.strip() or change["binding"] != digest([key, comment])
                    or key in case["excluded"] or any(pair == key for pair, _ in case["claims"])):
                raise ValueError("Invalid comment")
            case["editorial_comment"] = comment
            case["excluded"].extend(case.pop("pending"))
            case["pending"] = []
        if not case["claims"]:
            anchors = change["pages"]
            if not anchors:
                raise ValueError("Missing source")
            for number, expected in anchors:
                pdf, text = pages[reading, number]
                if (type(number) is not int or number < 1 or not text.strip()
                        or digest([reading, pdf, number, text]) != expected):
                    raise ValueError("Source drift")
            texts = [s.strip() for s in change["targets"]]
            if not texts or not all(texts) or len(set(texts)) != len(texts):
                raise ValueError("Invalid targets")
            case["claims"] = [[[reading, digest([reading, t])], t] for t in texts]
        case.update(invalidate=True, automatic_approval=False)
    if not set(corrections) <= seen:
        raise ValueError("Unknown warning")
    return result


def compare(cases, sources, verify, split):
    """Yield blind diagnostics. The verifier sees no prior scores, labels or reviewer comments."""
    for case in cases:
        key = case["reading"]
        note = split(case["note"])
        source = [sentence for page in sources[key] for sentence in split(page)]
        if not source or not note or not case["claims"] or case["pending"]:
            raise ValueError("Incomplete comparison")
        results = []
        for (reading, _), target in case["claims"]:
            if reading != key or not target.strip():
                raise ValueError("Misbound target")
            results.append(verify(source, target, note))
        yield dict(binding=digest([case, sources[key]]), results=results, automatic_approval=False)
