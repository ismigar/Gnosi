"""Rebind exact claim-level receipts only within a verified historic edition."""

from backend.domains.llm_wiki.editorial_calibration import Retention, binding
from backend.domains.llm_wiki.editorial_evidence import Evidence, inventory
from calibrate_semantic_review import fingerprint, read
from coverage_review import compare


ARCHIVE = "b31043d8f53037ed88e3f0b30949aefb3586377cdc099c7dabab3e2f97d09b7f"


def load_votes(root):
    votes = {}
    for stage in ("7", "7-ter", "7-quater", "7-quinquies", "8", "10-ter", "10-quater"):
        for path in (root / f"Etapa-3.{stage}/local").glob("*.json"):
            value = read(path)
            if isinstance(value, str) and value.strip() in {"YES", "NO"}:
                votes.setdefault(path.stem, set()).add(value.strip())
    if fingerprint({key: sorted(values) for key, values in votes.items()}) != ARCHIVE:
        raise ValueError("Changed individual review archive")
    return votes


def receipts(origin, plan, data, archive_votes):
    archive = data.get("revisions", data.get("prior_revisions", []))
    if not archive or not data.get("claims"):
        return ()
    by_page = {r["page"]: r for r in archive}
    tools = Evidence([origin])
    drafts = plan["notes"]
    notes = data["checks"]["notes"]
    edits = data["edition"]["edits"]
    votes = []
    for idea in inventory(drafts, notes):
        if idea["status"] != "unverified" or len(idea["candidates"]) != 1:
            continue
        i = idea["candidates"][0]
        edit = edits[i]
        if len(edit["pages"]) != 1 or edit["replaces"] != [idea["draft"] + 1]:
            continue
        page = edit["pages"][0]
        record = by_page.get(page)
        if (not record or record["reviewed"] != fingerprint(edit) or record["support"] != "YES"
                or record["source_only"] or record["extractive"] or idea["text"] not in record["missing"]
                or notes[i]["body_md"] != edit["body_md"]):
            continue
        prompt = fingerprint(compare(idea["text"], edit["body_md"]))
        decisions = archive_votes.get(prompt)
        if not decisions:
            continue
        kept = decisions == {"YES"} and idea["text"] not in record.get("losses", [])
        key = binding(tools, drafts[idea["draft"]], notes[i], idea, "ca")
        votes.append(Retention(key, kept, prompt))
    return tuple(votes)
