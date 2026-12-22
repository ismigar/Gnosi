"""Reapply explicit editorial decisions after consolidation. No automatic approval."""
from copy import deepcopy
from calibrate_semantic_review import fingerprint


def index_pages(edits):
    pages = {}
    for edit in edits:
        page, = edit["pages"]
        if type(page) is not int or page in pages:
            raise ValueError("Non-unique page")
        pages[page] = edit
    return pages


def apply_reviews(prior, packet, spans):
    """The packet and prior are authenticated by the private replay manifest."""
    edition = deepcopy(prior["edition"])
    pages = index_pages(edition["edits"])
    decisions = {}
    for record in packet["notes"]:
        page = record["page"]
        if type(page) is not int or page not in pages or str(page) in decisions:
            raise ValueError("Unexpected or duplicate review")
        edit = pages[page]
        text = record["text"]
        if not text.strip() or not record["why"].strip():
            raise ValueError("Missing editorial decision")
        linked = []
        for i in record["ids"]:
            if type(i) is not int or not 1 <= i <= len(spans) or spans[i-1]["page"] != page:
                raise ValueError("Wrong source reference")
            linked.append(spans[i-1])
        for quote in record.get("quotes", []):
            if not quote.strip() or not any(quote in c["quote"] for c in linked):
                raise ValueError("Unbound excerpt")
            linked.append(dict(page=page, quote=quote))
        changed = text != edit["body_md"]
        if changed:
            edit.pop("selected", None)
            edit.update(body_md=text, reason=record["why"])
            edit["citations"].extend(c for c in linked if c not in edit["citations"])
        decisions[str(page)] = dict(changed=changed, reason=record["why"],
                               evidence=fingerprint(linked), reviewed=fingerprint(edit))
    if not set(map(str, prior["review_pages"])) <= decisions.keys():
        raise ValueError("Missing page review")
    lines = edition["answer"]["summary"].splitlines()
    positions = [i for i, t in enumerate(lines) if t not in ("<resource-thesis>", "</resource-thesis>")]
    for index, replacement in packet["summary"].items():
        if not 1 <= int(index) <= len(positions) or not replacement.strip() or len(replacement.splitlines()) != 1:
            raise ValueError("Invalid synthesis replacement")
        lines[positions[int(index)-1]] = replacement
    edition["answer"]["summary"] = "\n".join(lines)
    return edition, decisions


def verified_snapshot(prior, packet, spans, candidate, check):
    """Reconstruct expected content independently of the submitted edition."""
    expected, decisions = apply_reviews(prior, packet, spans)
    if fingerprint(candidate) != fingerprint(expected):
        raise ValueError("Consolidation changed reviewed claims or their evidence")
    checks = check(deepcopy(candidate))
    if (checks["edition_hash"] != fingerprint(candidate) or checks["issues"]
            or any(n.get("review_status") == "pending" for n in checks["notes"])):
        raise ValueError(f"Unresolved edition: {checks['issues']}")
    return dict(edition=candidate, checks=checks, decisions=decisions, review_pages=[],
                reviewed_by="Codex", previous=fingerprint(prior), automatic_approval=False)


def retention_issues(prior, proposal):
    """Stop a later automatic merge from losing proof or silently reusing a review."""
    old = index_pages(prior["edition"]["edits"])
    new = index_pages(proposal["edits"])
    if old.keys() != new.keys():
        return ["Changed page coverage"]
    issues = []
    decisions = prior.get("decisions", {})
    if {str(key) for key in decisions} - {str(page) for page in new}:
        issues.append("Missing reviewed page")
    for page, before in old.items():
        after = new[page]
        for field in ("citations", "attributions"):
            if any(link not in after.get(field, []) for link in before.get(field, [])):
                issues.append(f"Lost {field} on page {page}")
        decision = decisions.get(str(page), decisions.get(page))
        if decision and fingerprint(after) != decision["reviewed"]:
            issues.append(f"Changed reviewed note on page {page}")
    return issues
