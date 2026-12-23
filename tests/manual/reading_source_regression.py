"""Aggregate separate historical checks and offline PDF probes. No inference."""
from collections import Counter

from backend.domains.llm_wiki.reading_identity import canonical_hash


def regression(expected, observed):
    """Match the complete frozen cohort, including text-layer failures."""
    if not expected or expected.keys() != observed.keys():
        raise ValueError("Incomplete regression cohort")
    totals = Counter()
    for key, row in observed.items():
        probe = dict(row["source_probe"])
        checksum = probe.pop("seal")
        if (row["assisted"] != expected[key] or checksum != canonical_hash(probe)
                or probe["status"] != "abstained" or probe["automatic_approval"] is not False
                or "edition" in probe or probe["repairs"] != 0):
            raise ValueError("Changed baseline or unexpected model output")
        if probe["issue"] == "Missing text layer" and not probe["trace"]:
            totals["no_text"] += 1
        elif (probe["issue"] == "No frozen source-only model reply"
              and [event["role"] for event in probe["trace"]] == ["read"]
              and "response" not in probe["trace"][0] and probe["source_hash"]):
            totals["read_request_only"] += 1
        else:
            raise ValueError("Unexpected offline probe")
        totals["assisted_matches"] += 1
        totals["historical_notes"] += row["notes"]
    return dict(totals, autonomous_verified=0, automatic_approval=False)
