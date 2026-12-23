"""Diagnostic claim referee. Caller supplies bound citations and a budgeted transport."""
from __future__ import annotations

from dataclasses import dataclass
import json
from random import Random

from backend.services.reading_claim_guard import conflict
from backend.services.reading_claim_logic import challenge
from backend.services.reading_shadow_plan import RULE, answer

RELATIONS = ("supported", "contradicted", "insufficient")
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


@dataclass(frozen=True)
class Claim:
    text: str
    citation: str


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


def assess(claims: list[Claim], citations: dict, ask, *, seed: int) -> list[dict]:
    """Two independent contexts, same model allowed. A failed batch has no verdict."""
    ids = list(range(len(claims)))
    rng = Random(seed)
    rng.shuffle(ids)
    first = _judge(claims, citations, ids, ask)
    warnings = {}
    for i, claim in enumerate(claims):
        quotes = [citations[claim.citation]["quote"]]
        warnings[i] = challenge(claim.text, quotes).get("reason") or (
            "structure" if conflict(claim.text, quotes) else "")
    again = [i for i in ids if first[i]["relation"] != "supported" or warnings[i]]
    clean = [i for i in ids if i not in again]
    again.extend(rng.sample(clean, (len(clean) + 9) // 10))
    rng.shuffle(again)
    second = _judge(claims, citations, again, ask, True)
    results = []
    for i in range(len(claims)):
        decision = first[i]["relation"]
        if i in second and second[i]["relation"] != decision:
            decision = "unresolved"
        results.append(dict(first=first[i], second=second.get(i), warning=warnings[i], verdict=decision))
    return results
