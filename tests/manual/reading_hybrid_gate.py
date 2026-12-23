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


def score_fragments(batch, report, seal, labels, binding, locations, location_binding):
    """Check selected source intervals after replay. Keep the answer key out of inference."""
    from backend.services.reading_claim_evidence import witnesses

    if canonical_hash(batch) != report["input"] or canonical_hash(locations) != location_binding:
        raise ValueError("Unbound fragment controls")
    result = score(report, seal, labels, binding)
    errors, disagreements = [], []
    count = 0
    for i, (item, row, expected) in enumerate(zip(batch, report["results"], locations, strict=True)):
        source = item["source"]
        units = list(witnesses({str(i): {"quote": source}}).values())
        if (not expected or any(type(n) is not int or not 0 <= n < len(units) for n in expected)
                or len(set(expected)) != len(expected)):
            raise ValueError("Invalid expected fragments")
        target = sorted((units[j]["start"], units[j]["end"]) for j in expected)
        for key in ("first", "second"):
            vote = row[key]
            if vote is None:
                continue
            count += 1
            spans = vote["spans"]
            if (vote["citation"] != str(i) or vote["page"] != item["note"]
                    or [s["fragment"] for s in spans] != vote["fragments"]
                    or any(s["quote"] != source[s["start"]:s["end"]] for s in spans)
                    or sorted((s["start"], s["end"]) for s in spans) != target):
                errors.append([i, key])
        if row["verdict"] == "unresolved":
            disagreements.append(i)
    return dict(result, passed=result["passed"] and not errors, location_errors=errors,
                decisions=count, disagreements=disagreements, seal=seal)
