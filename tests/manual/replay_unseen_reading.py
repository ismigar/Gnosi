"""Offline replay of the held-out eight-sample trial. Run from the private phase directory.

Use PYTHONPATH pointing at the checkout and pass a new output directory.
This runner takes no answer key and cannot invoke the provider or publish notes.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.resource_thesis import extract
from backend.services.reading_local_model import offline
from backend.services.reading_local_trial import _decode, _spans
from backend.services.reading_receipt_trial import _pool, run_receipts

ROOT = Path("Etapa-3.4")
RECEIPTS = "76697059c88d0266f40d6cffaec15b5382218ecce63bace91491724a54579954"
SOURCES = "86aa4a7c0766900f69b27959491d6ddcec4b7f622d373ddef7e277b6f5be7f38"


def load(path):
    return json.loads(Path(path).read_bytes())


def clean_markers(text, ids, evidence):
    """Only unwrap lists of source indices corroborated by the structured field."""
    _pool(ids, evidence)
    pattern = re.compile(r"(?<=[.!?])\s*\[([0-9, –-]+)\]| +\(([0-9, –-]+)\)(?=[.!?])")
    hits = list(pattern.finditer(text))
    if not hits or (len(hits) == 1 and len(ids) == 1):
        return text
    seen = set()
    for hit in hits:
        for part in (hit[1] or hit[2]).split(","):
            pair = re.fullmatch(r"(\d{1,4})(?:[-–](\d{1,4}))?", part.strip())
            if not pair:
                return text
            first, last = int(pair[1]), int(pair[2] or pair[1])
            if not 1 <= first <= last <= len(evidence):
                return text
            seen.update(range(first, last + 1))
    return pattern.sub("", text) if seen == set(ids) else text


def normalize(answer, evidence):
    """Split bundled sentences without adding words or extending the cited source set."""
    data = deepcopy(answer)
    for field in ("notes", "summary", "thesis"):
        key = "body" if field == "notes" else "text"
        for item in data[field]:
            item[key] = clean_markers(item[key], item["ids"], evidence)
    for field in ("summary", "thesis"):
        data[field] = [dict(text=text, ids=row["ids"]) for row in data[field]
                       for text in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ])", row["text"].strip())]
    for field in ("notes", "summary", "thesis"):
        for row in data[field]:
            _pool(row["ids"], evidence)
    return data


def inputs():
    rows = load(ROOT / "inputs.json")
    sources = {case: [row["sha256"], load(row["origin"])] for case, row in rows.items()}
    if canonical_hash(sources) != SOURCES:
        raise ValueError("Held-out sources changed")
    for case, row in rows.items():
        yield case, row, sources[case][1]


def drafts(case, origin, receipts):
    evidence = [x for s in origin["segments"] for x in _spans(s)]
    answers = []
    for tag in (case, "review-" + case, "thesis-" + case):
        path = tag + ".raw"
        if tag != case and path not in receipts:
            continue
        answers.append(normalize(_decode(receipts[path]["text"]), evidence))
    return passages_for(origin, answers), answers


def passages_for(origin, answers):
    evidence = [x for s in origin["segments"] for x in _spans(s)]
    pages = [s["locator"]["page"] for s in origin["segments"]]
    if sorted(n["page"] for n in answers[0]["notes"]) != sorted(pages):
        raise ValueError("Expected one primary draft per page")
    passages = []
    for page in pages:
        note = next(n for n in answers[0]["notes"] if n["page"] == page)
        quotes = [x["quote"] for x in _pool(note["ids"], evidence) if x["page"] == page]
        if not quotes:
            raise ValueError("Missing primary evidence")
        passages.append(dict(notes=[dict(title=note["title"], body_md=note["body"], quotes=quotes)]))
    return dict(passages=passages)


def run(case, row, origin, receipts, *, recover=False):
    extraction, answers = drafts(case, origin, receipts)
    if recover:
        from backend.services.reading_receipt_recovery import reconcile, running_heads
        origin, answers = reconcile(origin, Path(row["pdf"]), row["sha256"], answers)
        extraction = passages_for(origin, answers)
    result = run_receipts(origin, Path(row["pdf"]), row["sha256"], extraction, answers, recover=recover)
    if recover:
        result["running_heads"] = running_heads(origin, Path(row["pdf"]))
        result["source"] = origin
    thesis = extract(result["edition"]["answer"]["summary"])
    if not thesis or mismatched_fields({"body_md": " ".join(thesis)}, "en" if row["language"] == "en" else "es"):
        result["issues"].append("Invalid thesis")
    return result


def main(out, *, recover=False):
    sys.addaudithook(offline)
    out.mkdir(mode=0o700)
    receipts = {p.name: load(p) for p in ROOT.glob("*.raw")}
    if canonical_hash(receipts) != RECEIPTS:
        raise ValueError("Held-out receipts changed")
    hashes = {}
    for case, row, origin in inputs():
        result = run(case, row, origin, receipts, recover=recover)
        hashes[case] = canonical_hash(result)
        (out / f"{case}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(case, len(result["issues"]), "local issues")
    (out / "freeze.json").write_text(json.dumps(hashes))


if __name__ == "__main__":
    main(Path(sys.argv[1]), recover=sys.argv[2:] == ["--recover"])
