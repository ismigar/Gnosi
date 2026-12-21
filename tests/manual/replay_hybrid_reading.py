"""Recheck six private hybrid editions from the phase directory with PYTHONPATH set to the repo.

No provider, publication or persisted review changes. Exit 1 for any failed local
control. Editorial reference coverage must still be assessed after freezing.
"""
from pathlib import Path
import json
import sys

from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.reading_language import AUTO, reading_language
from backend.domains.llm_wiki.resource_thesis import extract
from backend.services.reading_edition import revalidate
from backend.services.reading_local_model import offline


PLANS_HASH = "ad6745f03cbf40bc74715c9a457da1b83bd839352099af89a7ccf0b96b6f21d5"


def load(path):
    return json.loads(Path(path).read_bytes())


def check(name, row, digest, plan):
    origin = load(row["origin"])
    edition = load(f"Etapa-3.3/{name}.json")
    if canonical_hash(edition) != digest:
        raise ValueError("Edition changed after freeze")
    checked = revalidate(plan, edition, origin, Path(row["pdf"]), row["sha256"], "ca")
    issues = list(checked["issues"])
    language = reading_language(AUTO, [origin], {})
    summary = edition["answer"]["summary"]
    if mismatched_fields({"body_md": summary.partition("<resource-thesis>")[0]}, "ca"):
        issues.append("summary language")
    if language != AUTO and mismatched_fields({"body_md": " ".join(extract(summary))}, language):
        issues.append("thesis language")
    for note in checked["notes"]:
        if note.get("review_status") == "pending" or mismatched_fields(note, "ca"):
            issues.append("pending or wrong language")
    return issues


def main():
    sys.addaudithook(offline)
    cases = {f"{arm}-{book}" for arm in "AB" for book in ("L02", "L07", "L08")}
    rows = load("Etapa-3.2-ter/inputs.json")
    frozen = load("Etapa-3.3/freeze.json")
    if set(rows) != cases or set(frozen) != cases:
        raise ValueError("Expected the complete six-case run")
    plans = {name: load(f"Etapa-3.2-bis/{name}-plan.json") for name in cases}
    if canonical_hash(plans) != PLANS_HASH:
        raise ValueError("Original drafts changed")
    failed = False
    for name in sorted(cases):
        try:
            issues = check(name, rows[name], frozen[name], plans[name])
        except ValueError as exc:
            issues = [str(exc)]
        print(name, len(issues), "local issues")
        failed |= bool(issues)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
