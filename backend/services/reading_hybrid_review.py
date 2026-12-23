"""Diagnostic claim referee. Caller supplies bound citations and a budgeted transport."""
from __future__ import annotations

from dataclasses import dataclass
from functools import partial
import json
from random import Random

from backend.services.reading_claim_evidence import witnesses
from backend.services.reading_claim_guard import conflict
from backend.services.reading_claim_logic import challenge
from backend.services.reading_shadow_plan import RULE, answer, subset

RELATIONS = ("supported", "contradicted", "insufficient")
EVIDENCE = """
Read the selected fragments alone, even for insufficient support. Never supply
a referent from the claim. Include the source antecedent when a pronoun,
omitted subject or quantifier needs it. If the source leaves it ambiguous,
do not guess. Remove each fragment whose absence changes neither the
referent nor the evidence. Adjacency alone is irrelevant."""
TASK = RULE + EVIDENCE + """
For each independent item compare its claim against ONLY its source. Other items
are irrelevant. Do not repair the claim. A necessary condition need not be sufficient.
Match meaning across languages, including limits, agency and reported opinions.
supported = the entire claim follows. contradicted = source rules it out.
insufficient = adds information, reverses a one-way implication without proof,
or cannot be decided. A plausible inference alone is insufficient.
Return each id exactly once. Return the smallest sufficient set of fragment IDs from that item in fragments.
Use the closest relevant evidence even for insufficient support. Never retype the quote.
In Catalan give a concrete contrast explaining what the source establishes
and how the claim agrees, conflicts or goes beyond it (max 22 words)."""
CHECK = """
Independently try to find a situation where the source holds but the claim fails.
Check each modifier. If no such situation exists, accept a faithful paraphrase."""
FIELDS = {"id": {"type": "integer"}, "fragments": {"type": "array", "items": {"type": "string"}},
          "contrast": {"type": "string"}, "relation": {"type": "string", "enum": list(RELATIONS)}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["results"],
          "properties": {"results": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "properties": FIELDS, "required": list(FIELDS)}}}}


@dataclass(frozen=True)
class Claim:
    text: str
    citation: str


def _items(claims, citations, ids):
    items, bindings = [], []
    for i in ids:
        claim = claims[i]
        source = citations.get(claim.citation)
        if (not source or not all(isinstance(s, str) and s.strip()
                                 for s in (claim.text, claim.citation, source.get("quote")))
                or type(source.get("page")) is not int or source["page"] < 1):
            raise ValueError("Missing or unbound citation")
        number = len(items) + 1
        units = witnesses({claim.citation: source})
        bound = {f"{number}.{j}": unit for j, unit in enumerate(units.values(), 1)}
        bindings.append(bound)
        items.append(dict(id=number, source={k: unit["text"] for k, unit in bound.items()}, claim=claim.text))
    if not items:
        raise ValueError("No claims")
    return items, bindings


def packet(claims, citations, ids, *, review=False):
    items, bindings = _items(claims, citations, ids)
    return TASK + (CHECK if review else "") + "\n" + json.dumps(items, ensure_ascii=False), bindings


def _judge(claims, citations, ids, ask, review=False, *, transport=None):
    if transport is None:
        prompt, bindings = packet(claims, citations, ids, review=review)
        rows = answer(ask, prompt, SCHEMA, {"results"})["results"]
    else:
        items, bindings = _items(claims, citations, ids)
        rows = transport(items, review)
    if not isinstance(rows, list) or len(rows) != len(ids):
        raise ValueError("Incomplete review")
    votes = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != set(FIELDS) or type(row["id"]) is not int
                or not 1 <= row["id"] <= len(ids) or row["relation"] not in RELATIONS
                or not isinstance(row["contrast"], str) or not row["contrast"].strip()):
            raise ValueError("Malformed review")
        key = ids[row["id"] - 1]
        source = citations[claims[key].citation]
        bound = bindings[row["id"] - 1]
        if key in votes or not subset(row["fragments"], bound):
            raise ValueError("Repeated vote or unbound evidence")
        spans = []
        for ref in row["fragments"]:
            unit = bound[ref]
            start, end = unit["start"], unit["end"]
            quote = source["quote"][start:end]
            if unit["source"] != claims[key].citation or quote != unit["text"]:
                raise ValueError("Source changed during verification")
            spans.append(dict(fragment=ref, start=start, end=end, quote=quote))
        votes[key] = dict(row, citation=claims[key].citation, page=source["page"], spans=spans)
    return votes


def assess(claims: list[Claim], citations: dict, ask, *, seed: int, transport=None) -> list[dict]:
    """Bind the two passes to the same snapshot of previously verified citations."""
    return _assess(list(claims), {k: dict(v) for k, v in citations.items()}, ask, seed,
                   partial(_judge, transport=transport))


def _assess(claims, citations, ask, seed, judge):
    """Two independent contexts, same model allowed. A failed batch has no verdict."""
    ids = list(range(len(claims)))
    rng = Random(seed)
    rng.shuffle(ids)
    first = judge(claims, citations, ids, ask)
    warnings = {}
    for i, claim in enumerate(claims):
        quotes = [citations[claim.citation]["quote"]]
        warnings[i] = challenge(claim.text, quotes).get("reason") or (
            "structure" if conflict(claim.text, quotes) else "")
    again = [i for i in ids if first[i]["relation"] != "supported" or warnings[i]]
    clean = [i for i in ids if i not in again]
    again.extend(rng.sample(clean, (len(clean) + 9) // 10))
    rng.shuffle(again)
    second = judge(claims, citations, again, ask, True)
    results = []
    for i in range(len(claims)):
        decision = first[i]["relation"]
        if i in second and second[i]["relation"] != decision:
            decision = "unresolved"
        results.append(dict(first=first[i], second=second.get(i), warning=warnings[i], verdict=decision))
    return results
