"""Offline inspection of a sealed second opinion, even when the batch fails.

Never repair provider output or grant acceptance. The frozen verifier and
scorer remain the only path to a pilot result.
"""
import json

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_hybrid_review import Claim, RELATIONS, _assess
from backend.services.reading_shadow_plan import RULE, answer


# Original wire format retained solely for offline replay of archived replies.
TASK = RULE + """
For each independent item compare its claim against ONLY its source. Other items
are irrelevant. Do not repair the claim. A necessary condition need not be sufficient.
Match meaning across languages, including limits, agency and reported opinions.
supported = the entire claim follows. contradicted = source rules it out.
insufficient = adds information, reverses a one-way implication without proof,
or cannot be decided. A plausible inference alone is insufficient.
Return each id exactly once. Give the shortest decisive verbatim source substring
as quote, and in Catalan a concrete contrast explaining what the source establishes
and how the claim agrees, conflicts or goes beyond it (max 22 words)."""
CHECK = """
Independently try to find a situation where the source holds but the claim fails.
Check each modifier. If no such situation exists, accept a faithful paraphrase."""
FIELDS = {"id": {"type": "integer"}, "quote": {"type": "string"},
          "contrast": {"type": "string"}, "relation": {"type": "string", "enum": list(RELATIONS)}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["results"],
          "properties": {"results": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "properties": FIELDS, "required": list(FIELDS)}}}}


def packet(claims, citations, ids, *, review=False):
    items = []
    for i in ids:
        claim = claims[i]
        source = citations.get(claim.citation)
        if (not source or not all(isinstance(s, str) and s.strip()
                                 for s in (claim.text, claim.citation, source.get("quote")))
                or type(source.get("page")) is not int or source["page"] < 1):
            raise ValueError("Missing or unbound citation")
        items.append(dict(id=len(items)+1, source=source["quote"], claim=claim.text))
    if not items:
        raise ValueError("No claims")
    return TASK + (CHECK if review else "") + "\n" + json.dumps(items, ensure_ascii=False)


def _judge(claims, citations, ids, ask, review=False):
    prompt = packet(claims, citations, ids, review=review)
    rows = answer(ask, prompt, SCHEMA, {"results"})["results"]
    if not isinstance(rows, list) or len(rows) != len(ids):
        raise ValueError("Incomplete review")
    votes = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != set(FIELDS) or type(row["id"]) is not int
                or not 1 <= row["id"] <= len(ids) or row["relation"] not in RELATIONS
                or not all(isinstance(row[k], str) and row[k].strip() for k in ("quote", "contrast"))):
            raise ValueError("Malformed review")
        key = ids[row["id"] - 1]
        source = citations[claims[key].citation]
        offset = source["quote"].find(row["quote"])
        if key in votes or offset < 0:
            raise ValueError("Repeated vote or invented evidence")
        votes[key] = dict(row, citation=claims[key].citation, page=source["page"], offset=offset)
    return votes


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
        _assess(claims, citations, ask, lock["seed"], _judge)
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
