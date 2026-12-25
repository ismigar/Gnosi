"""Evaluate individual original claims after shadow triage, never as input to ranking."""
from __future__ import annotations

import re


def match_claims(case, reference, report, i, draft):
    # The old export removed parenthesised quotation indices before full stops.
    # This normalisation is only for matching labels, never for clearing a claim.
    def plain(text):
        return re.sub(r" \([0-9, ]+\)(?=\.)", "", text)

    pending = {uid for row in report["cases"] if row["note"] == i for uid in row["ideas"]}
    findings = []
    for (number, claim), judgment in zip(case["claims"], reference["claims"], strict=True):
        spans = []
        text = ""
        for idea in report["inventory"]:
            if idea["draft"] != draft:
                continue
            fragment = plain(idea["text"])
            spans.append((len(text), len(text) + len(fragment), idea))
            text += fragment + " "
        if text.count(claim) != 1:
            raise ValueError(f"Ambiguous claim {number}")
        start = text.index(claim)
        overlap = [a for left, right, a in spans if left < start + len(claim) and right > start]
        flagged = [a for a in overlap if a["id"] in pending]
        findings.append(dict(id=number, label=judgment["verdict"], flagged=bool(flagged),
                             fragments=[a["id"] for a in flagged],
                             signals=sorted({s for a in flagged for s in a["trace"]["reasons"]})))
    return findings


def remove_sentence(notes):
    """One deletion per multi-sentence note. Do not count text duplicated elsewhere."""
    from backend.domains.llm_wiki.editorial_evidence import inventory

    tested = 0
    for i, note in enumerate(notes):
        parts = re.split(r"(?<=[.!?])\s+|\n+", note["body_md"].strip())
        if len(parts) < 2:
            continue
        j = max(range(len(parts)), key=lambda p: len(parts[p]))
        missing = parts[j]
        variant = list(notes)
        variant[i] = dict(note, body_md=" ".join(parts[:j] + parts[j+1:]))
        if any(missing in n["body_md"] for n in variant):
            continue
        idea, = [a for a in inventory([note], variant) if a["text"] == missing]
        if idea["status"] != "unverified":
            raise ValueError("Deletion not surfaced")
        tested += 1
    return tested
