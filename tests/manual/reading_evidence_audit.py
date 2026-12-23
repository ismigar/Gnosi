"""Offline-only comparison of sealed evidence keys. Never authorizes a model."""
from backend.services.reading_verifier_score import canonical_hash, score_fragments


def audit_evidence(batch, report, seal, labels, lock, locations, annotation, pin):
    """Add only explicitly annotated antecedents. Keep exact minimal sets in both runs."""
    if (canonical_hash(annotation) != pin or lock["input"] != canonical_hash(batch)
            or set(annotation) != {"protocol", "input", "original", "antecedents"}
            or annotation["protocol"] != "minimal-antecedents-v1"
            or annotation["input"] != lock["input"] or annotation["original"] != lock["locations"]):
        raise ValueError("Unbound evidence annotation")
    additions = annotation["antecedents"]
    if not isinstance(additions, list) or any(not isinstance(group, list) for group in additions):
        raise ValueError("Expected one list of antecedents per source")
    original = score_fragments(batch, report, seal, labels, lock["key"], locations, lock["locations"])
    required = [core + extra for core, extra in zip(locations, additions, strict=True)]
    revised = score_fragments(batch, report, seal, labels, lock["key"], required, canonical_hash(required))
    before = {tuple(issue) for issue in original["location_errors"]}
    after = {tuple(issue) for issue in revised["location_errors"]}
    return dict(diagnostic_only=True, reference=pin, original=original, revised=revised,
                resolved=sorted(before - after), introduced=sorted(after - before))
