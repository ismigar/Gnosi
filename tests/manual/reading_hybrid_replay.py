"""Offline inspection of a sealed second opinion, even when the batch fails.

Never repair provider output or grant acceptance. The frozen verifier and
scorer remain the only path to a pilot result.
"""
import json

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_hybrid_review import Claim, FIELDS, RELATIONS, assess
from backend.services.reading_shadow_plan import answer


def inspect_votes(items, raw):
    """Report every nonliteral witness. No positional fallback for duplicate IDs."""
    ids = {x["id"]: x for x in items}
    rows = answer(lambda *_: raw, "", {}, {"results"})["results"]
    if (not items or len(ids) != len(items) or not isinstance(rows, list) or len(rows) != len(ids)):
        raise ValueError("Incomplete batch")
    votes = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != set(FIELDS) or type(row["id"]) is not int
                or row["id"] not in ids or row["id"] in votes or row["relation"] not in RELATIONS
                or not all(isinstance(row[k], str) and row[k].strip() for k in ("quote", "contrast"))):
            raise ValueError("Invalid or repeated vote")
        key = row["id"]
        votes[key] = dict(row, literal=row["quote"] in ids[key]["source"])
    return votes


def inspect_recheck(batch, lock, exchanges, partial, partial_seal, second_seal):
    """Replay exact prompts before associating item IDs with the original claims."""
    first, second = exchanges
    if (canonical_hash(partial) != partial_seal or canonical_hash(second) != second_seal
            or canonical_hash(batch) != lock["input"] or partial["input"] != lock["input"]
            or first[0]["stamp"] != second[0]["stamp"] or first[1]["model"] != second[1]["model"]
            or first[1]["calls"] == second[1]["calls"] or canonical_hash(first[1]) != partial["trace"][0]):
        raise ValueError("Changed pilot")
    seen = []

    def ask(prompt, schema):
        request, response = exchanges[len(seen)]
        if (prompt != request["prompt"] or schema != request["schema"]
                or response["request"] != canonical_hash(request) or len(response["calls"]) != 1
                or (seen and canonical_hash([prompt, schema]) != partial["trace"][1])):
            raise RuntimeError("Unbound reply")
        seen.append(prompt)
        return response["text"]

    claims = [Claim(row["claim"], str(i)) for i, row in enumerate(batch)]
    citations = {str(i): dict(page=row["note"], quote=row["source"]) for i, row in enumerate(batch)}
    failure = None
    try:
        assess(claims, citations, ask, seed=lock["seed"])
    except ValueError as exc:
        if len(seen) != 2:
            raise
        failure = str(exc)
    items = json.loads(seen[1].splitlines()[-1])
    votes = inspect_votes(items, second[1]["text"])
    pending = {(item["source"], item["claim"]): i
               for i, (item, result) in enumerate(zip(batch, partial["results"], strict=True))
               if result["verdict"] == "unresolved"}
    if len(pending) != len(items) or pending.keys() != {(x["source"], x["claim"]) for x in items}:
        raise ValueError("Ambiguous or changed selection")
    checks = []
    for item in items:
        i = pending[item["source"], item["claim"]]
        vote = votes[item["id"]]
        prior = partial["results"][i]["first"]["relation"]
        checks.append(dict(index=i, first=prior, second=vote, agrees=prior == vote["relation"]))
    return dict(batch_failure=failure, checks=checks)
