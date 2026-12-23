"""Diagnostic only, after sealed request replay and literal citation checks."""
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_hybrid_review import RELATIONS


def audit_agreement(report, seal, labels, binding):
    """Measure correctness against binary keys separately from repeatability."""
    if (canonical_hash(report) != seal or canonical_hash([report["input"], labels]) != binding
            or not labels or len(report["results"]) != len(labels)):
        raise ValueError("Unbound or incomplete replay")
    support_splits, reason_splits, false_approvals, lost = [], [], [], []
    repeated = rejections = correct = 0
    for i, (row, label) in enumerate(zip(report["results"], labels, strict=True)):
        faithful = label["faithful"]
        votes = [row["first"]]
        if row["second"] is not None:
            votes.append(row["second"])
            repeated += 1
        elif row["warning"] or votes[0]["relation"] != "supported":
            raise ValueError("Missing mandatory recheck")
        if type(faithful) is not bool or any(v["relation"] not in RELATIONS or not v["spans"] for v in votes):
            raise ValueError("Invalid reference or vote")
        relations = {v["relation"] for v in votes}
        expected = votes[0]["relation"] if len(relations) == 1 else "unresolved"
        if row["verdict"] != expected:
            raise ValueError("Inconsistent original verdict")
        if "supported" in relations and len(relations) > 1:
            support_splits.append(i)
            continue
        supported = "supported" in relations
        if not supported:
            rejections += 1
            if len(relations) > 1:
                reason_splits.append(i)
        if supported == faithful:
            correct += 1
        elif supported:
            false_approvals.append(i)
        else:
            lost.append(i)
    return dict(diagnostic_only=True, items=len(labels), binary_correct=correct,
                repeated=repeated, paired_rejections=rejections, support_splits=support_splits,
                reason_splits=reason_splits, false_approvals=false_approvals, lost=lost)


def audit_categories(report, seal, references, pin):
    """Compare replayed votes with independently pinned three-way judgments."""
    if (canonical_hash([report["input"], references]) != pin
            or any(ref not in RELATIONS for ref in references)):
        raise ValueError("Invalid independent reference")
    labels = [dict(faithful=ref == "supported") for ref in references]
    result = audit_agreement(report, seal, labels, canonical_hash([report["input"], labels]))
    wrong_votes, wrong_categories, withheld = [], [], []
    votes = stated_reasons = 0
    for i, (row, ref) in enumerate(zip(report["results"], references, strict=True)):
        for phase in ("first", "second"):
            if row[phase] is not None:
                votes += 1
                if row[phase]["relation"] != ref:
                    wrong_votes.append((i, phase))
        verdict = row["verdict"]
        if verdict == "unresolved":
            withheld.append(i)
        else:
            stated_reasons += int(verdict != "supported")
            if verdict != ref:
                wrong_categories.append(i)
    return dict(result, votes=votes, wrong_votes=wrong_votes, withheld=withheld,
                stated_reasons=stated_reasons, wrong_categories=wrong_categories)


def review_binary_stop(batch, report, seal, labels, binding):
    """Compare stop policies after request replay. Never issue a release or a verdict."""
    result = audit_agreement(report, seal, labels, binding)
    faithful = sum(label["faithful"] for label in labels)
    if (canonical_hash(batch) != report["input"] or len(batch) != 24 or len(labels) != len(batch)
            or not 0 < faithful < len(batch)):
        raise ValueError("Incomplete or unbound binary block")
    clean = sampled = 0
    for i, (item, row) in enumerate(zip(batch, report["results"], strict=True)):
        if not row["warning"] and row["first"]["relation"] == "supported":
            clean += 1
            sampled += int(row["second"] is not None)
        for vote in (row["first"], row["second"]):
            if vote is None:
                continue
            if vote["citation"] != str(i) or vote["page"] != item["note"]:
                raise ValueError("Wrong citation")
            for span in vote["spans"]:
                start, end = span["start"], span["end"]
                source = item["source"]
                if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source)
                        or span["quote"] != source[start:end]):
                    raise ValueError("Invalid literal interval")
    if sampled < (clean + 9) // 10:
        raise ValueError("Missing sampled recheck")
    # Only a reason split on an otherwise entirely correct binary block can be isolated.
    errors = (result["support_splits"] or result["false_approvals"]
              or len(result["lost"]) * 20 > faithful)
    split = bool(result["reason_splits"])
    return dict(result, strict_stop=bool(errors or split),
                binary_stop=bool(errors or (split and result["binary_correct"] != len(batch))))


def historical_collection(batch, report, seal, labels, binding, *, activation, pin, profile):
    """For trusted replay of scheduled binary blocks only. Never publish or qualify."""
    if (canonical_hash(activation) != pin or not profile or activation["profile"] != profile
            or activation["scope"] != "historical-binary-v1"
            or activation["blocks"].get(report["input"]) != binding
            or activation["exact"] is not True or activation["challenges"] is not True
            or not activation["validation_seal"]):
        raise ValueError("Unbound collection policy")
    audit = review_binary_stop(batch, report, seal, labels, binding)
    return dict(stop=audit["binary_stop"], original_stop=audit["strict_stop"],
                pending_reasons=audit["reason_splits"], diagnostic_only=True)
