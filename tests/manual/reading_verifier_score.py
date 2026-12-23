"""Score frozen decisions after inference, including unusable answers in all denominators."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import sys

from backend.services.reading_shadow_context import statements
from backend.services.reading_shadow_verify import _conflict
from reading_shadow_run import fingerprint, offline, read, save
from reading_verifier_run import replay

FIELDS = {"title": "title.1", "body_md": "body.1", "thesis": "thesis1.1"}
AXES = ("scenario", "mechanism", "field", "language", "history")


def validate_pairs(index, pairs, binding):
    if not isinstance(pairs, list) or not pairs or fingerprint(pairs) != binding:
        raise ValueError("Unbound scoring key")
    missing = set(index)
    cells = set()
    for pair in pairs:
        if (not isinstance(pair, dict) or set(pair) != {*AXES, "faithful", "unsupported"}
                or not all(isinstance(v, str) and v.strip() for v in pair.values())):
            raise ValueError("Invalid pair fields")
        key = pair["scenario"], pair["language"], pair["history"]
        ids = pair["faithful"], pair["unsupported"]
        field = pair["field"]
        if (key in cells or len(set(ids)) != 2 or not set(ids) <= missing or field not in FIELDS):
            raise ValueError("Repeated or unknown case")
        cells.add(key)
        missing.difference_update(ids)
        a, b = [index[i] for i in ids]
        if (a["source"] != b["source"]
                or {f for f in FIELDS if a["candidate"][f] != b["candidate"][f]} != {field}):
            raise ValueError("Not a minimal pair")
        if pair["history"] == "unchanged":
            if any(x["original"] != x["candidate"] for x in (a, b)):
                raise ValueError("Expected unchanged notes")
        elif (pair["history"] != "revised" or a["original"] != b["original"]
              or any({f for f in FIELDS if x["original"][f] != x["candidate"][f]} != {field}
                     for x in (a, b))):
            raise ValueError("Expected one shared original")
    if missing:
        raise ValueError("Unscored decisions")


def diagnostic(item, outcome, field):
    """Report vetoes independently. A missing decision is never a successful detection."""
    target = FIELDS[field]
    claims = statements(item["candidate"])
    guards = [k for k, text in claims.items() if _conflict(text, [item["source"]])]
    result = dict(rules=not guards, target_rule=target not in guards)
    vote = outcome.get("vote", {})
    if (type(vote.get("retained")) is not bool or type(vote.get("faithful")) is not bool
            or any(vote["proof"][k] not in ([], ["S1"]) for k in claims)):
        if outcome["passed"]:
            raise ValueError("Invalid acceptance")
        return dict(result, model=None, note=None, target=None, target_model=None)
    proof = vote["proof"]
    model = vote["retained"] and vote["faithful"] and all(proof.values())
    if outcome["passed"] != (model and not guards):
        raise ValueError("Verifier decomposition changed")
    return dict(result, model=model, note=outcome["passed"], target=target not in outcome["blocked"],
                target_model=bool(proof[target]))


def totals(rows):
    data = {"pairs": len(rows)}
    for stage in ("model", "rules", "note", "target_model", "target_rule", "target"):
        votes = [(r["faithful"][stage], r["unsupported"][stage]) for r in rows]
        data[stage] = dict(faithful_pass=sum(a is True for a, _ in votes),
                           faithful_abstain=sum(a is None for a, _ in votes),
                           false_pass=sum(b is True for _, b in votes),
                           unsupported_abstain=sum(b is None for _, b in votes),
                           distinguished=sum(a is True and b is False for a, b in votes))
    return data


def score(inputs, results, pairs, binding):
    index = {fingerprint(x): x for x in inputs}
    validate_pairs(index, pairs, binding)
    answers = dict(zip(index, results, strict=True))
    groups = defaultdict(list)
    for pair in pairs:
        row = {k: pair[k] for k in AXES}
        for label in ("faithful", "unsupported"):
            ref = pair[label]
            row[label] = diagnostic(index[ref], answers[ref], pair["field"])
        groups["all"].append(row)
        for k in AXES:
            groups[k + "/" + pair[k]].append(row)
    return dict(binding=binding, metrics={k: totals(rows) for k, rows in groups.items()}, rows=groups["all"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "archive", "key", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--seal", required=True)
    parser.add_argument("--key-binding", required=True)
    args = parser.parse_args()
    sys.addaudithook(offline)
    os.umask(0o077)
    inputs = read(args.inputs)
    results = replay(inputs, args.archive, args.seal)
    report = score(inputs, results, read(args.key), args.key_binding)
    save(args.output, dict(report, seal=args.seal))


if __name__ == "__main__":
    main()
