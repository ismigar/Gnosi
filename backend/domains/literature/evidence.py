"""Resolve study evidence against a candidate or a pinned notebook revision."""



EVIDENCE_FIELDS = {
    "design": "Evidence Design",
    "population": "Evidence Population",
    "intervention": "Evidence Intervention",
    "comparison": "Evidence Comparison",
    "sample": "Evidence Sample",
    "outcome": "Evidence Outcome",
}


def contains_quote(text: str, excerpt: str) -> bool:
    normalized = " ".join(excerpt.split())
    return bool(normalized) and normalized in " ".join(text.split())
