"""Compact semantic review for source-bound claims, with explicit open-world reasoning."""
from __future__ import annotations

import json

from backend.services.reading_hybrid_review import Claim, EVIDENCE, assess
from backend.services.reading_shadow_plan import RULE, answer

TASK = RULE + EVIDENCE + """
Evaluate each claim against ONLY its source. Preserve agency, attribution, time,
scope and strength across languages. Never transfer evidence between items.
Ask in order:
S: Does the source entail the WHOLE claim? Paraphrase is allowed.
C: Otherwise, does the source entail the NEGATION of the claim? Use C only
if you can name a source fact impossible to reconcile with the claim.
U: Otherwise both the claim and its negation remain possible. Missing confirmation,
a stronger conclusion, a reversed implication or an unestablished link is U
unless an incompatible fact is stated. Lack of proof is not proof of absence.
Use the smallest relevant set of source IDs even for U. Never copy quotes.
One string per item in results: id|fragmentID,fragmentID|S/C/U|brief Catalan reason
Use ONE letter and no extra fields. Reason in 6-10 words: S state the match,
C state the mutually exclusive facts, U name what remains open."""
CHECK = """
Check independently. Try to make the source and the claim true together.
If that is possible, C is ruled out. Then check whether the source alone
forces every part of the claim. If it does not, choose U."""
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["results"],
          "properties": {"results": {"type": "array", "items": {"type": "string"}}}}
CODES = {"S": "supported", "C": "contradicted", "U": "insufficient"}


def decode(raw):
    """Expand transport fields only. The hybrid verifier validates IDs against source."""
    if not isinstance(raw, str):
        raise ValueError("Malformed vote")
    fields = [part.strip() for part in raw.split("|")]
    if len(fields) != 4:
        raise ValueError("Malformed vote")
    number, refs, code, reason = fields
    if not number.isascii() or not number.isdecimal() or code not in CODES or not reason:
        raise ValueError("Invalid relation or rationale")
    return dict(id=int(number), fragments=[s.strip() for s in refs.split(",")],
                relation=CODES[code], contrast=reason)


def review(claims: list[Claim], citations: dict, ask, *, seed: int) -> list[dict]:
    """Reuse the hybrid selection and fail-closed checks for both contexts."""
    def compact(items, second):
        instruction = TASK + (CHECK if second else "")
        prompt = instruction + "\n" + json.dumps(items, ensure_ascii=False, separators=(",", ":"))
        rows = answer(ask, prompt, SCHEMA, {"results"})["results"]
        if not isinstance(rows, list):
            raise ValueError("Expected a list of votes")
        return [decode(row) for row in rows]

    return assess(claims, citations, ask, seed=seed, transport=compact)
