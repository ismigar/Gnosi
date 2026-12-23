"""Score a sealed hybrid pilot. No provider, prompt or model access."""
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_hybrid_review import RELATIONS


def score(report, seal, labels, binding):
    if (canonical_hash(report) != seal or canonical_hash([report["input"], labels]) != binding
            or len(labels) != 24 or labels.count("supported") != 12
            or not set(labels) == set(RELATIONS) or len(report["results"]) != len(labels)):
        raise ValueError("Invalid pilot or scoring key")
    errors = []
    for i, (row, label) in enumerate(zip(report["results"], labels, strict=True)):
        votes = [row["first"]]
        if row["second"] is not None:
            votes.append(row["second"])
        if (row["verdict"] != label or any(v["relation"] != label for v in votes)
                or ((label != "supported" or row["warning"]) and len(votes) != 2)):
            errors.append(i)
    sampled = any(row["second"] and not row["warning"] and row["first"]["relation"] == "supported"
                  for row in report["results"])
    eligible = any(not row["warning"] and row["first"]["relation"] == "supported" for row in report["results"])
    return dict(passed=not errors and (sampled or not eligible), errors=errors,
                false_approvals=sum(label != "supported" and row["verdict"] == "supported"
                                    for label, row in zip(labels, report["results"], strict=True)),
                lost=sum(label == "supported" and row["verdict"] != label
                         for label, row in zip(labels, report["results"], strict=True)))
