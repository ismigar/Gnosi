"""Recheck one paired-trial PDF arm without loading providers or mutating jobs.

Run python -m backend.services.reading_offline_trial BANK SHA256 PDF RUN_DIR.
The JSON output is a private review aid, never a publishing receipt.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
import hashlib
import json
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from backend.domains.llm_wiki.local_evidence import _unique_page, continuation, recover
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.llm_wiki_pdf_annotations import _find_quote_position
from backend.services.reading_comparison import prepare


def recheck(raw: bytes, digest: str, pdf: Path, folder: Path) -> dict[str, Any]:
    schedule, sources = prepare(raw, digest)
    item = next(x for x in schedule if x["run"] == folder.name)
    book = next(x for x in json.loads(raw)["books"] if x["code"] == item["source"])
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != book["sha"]:
        raise ValueError("Source PDF changed")
    pages = {int(k): v for k, v in book["pages"].items()}
    context = _context(pdf, pages)

    def load(name: str) -> Any:
        return json.loads((folder / name).read_bytes())

    state = load("semantic-state.json")
    if canonical_hash(state["identity_parts"]) != state["identity"]:
        raise ValueError("Invalid saved state")
    segments = sources[item["source"]]["segments"]
    saved = [s for plan in state["plans"].values() for s in plan["evidence_segments"]]
    if not saved:
        saved = [s for draft in state["review_drafts"].values() for s in draft["evidence"]]
    if not segments or any(not any(s["id"] == seg["id"] and s["text"] == seg["text"]
                                   and s["locator"] == seg["locator"] for s in saved) for seg in segments):
        raise ValueError("Checkpoint does not match trial")
    files = list(folder.glob("semantic-extract-*.json"))
    if len(files) != 1:
        raise ValueError("Expected one extraction for this short sample")
    passages = load(files[0].name)["answer"]["passages"]
    drafts = [n for p in passages for n in p["notes"]]
    if len(passages) != len(pages) or not drafts or any(not n["quotes"] for n in drafts):
        raise ValueError("Missing draft or evidence")
    verified: dict[str, int] = {}

    def locate(quote: str) -> int:
        if quote not in verified:
            page = _unique_page(quote, pages)
            if not _find_quote_position(pdf, page, quote):
                raise ValueError("Unlocatable PDF quote")
            verified[quote] = page
        return verified[quote]

    locations = [[locate(q.strip()) for q in note["quotes"]] for note in drafts]
    result: dict[str, Any] = dict(run=folder.name, bank=digest, needs_review=True,
                                  context_only=context, draft_quote_pages=locations,
                                  pending_passages=[issue["locator"] for d in state.get("review_drafts", {}).values()
                                                    for issue in d["issues"].values()],
                                  synthesis=None)
    if (folder / "independent-synthesis.json").is_file():
        answer = load("independent-synthesis.json")["answer"]
        result["synthesis"] = _synthesis(state, answer, pages, locate)
    return result


def _context(pdf: Path, pages: dict[int, str]) -> dict[int, str]:
    reader = PdfReader(str(pdf))
    if not pages or min(pages) < 1 or max(pages) > len(reader.pages):
        raise ValueError("Invalid sample range")
    context = {}
    for page in pages:
        if page < len(reader.pages) and page + 1 not in pages:
            lines = reader.pages[page - 1].extract_text().strip().splitlines()
            if lines and lines[-1].strip().isdigit() and len(lines) > 1:
                lines.pop()
            extra = continuation(page, " ".join(lines), " ".join(reader.pages[page].extract_text().split()))
            if extra:
                context[page + 1] = extra
    return context


def _synthesis(state: dict[str, Any], answer: dict[str, Any], pages: dict[int, str],
               locate: Callable[[str], int]) -> dict[str, Any]:
    by_page: dict[int, str] = {}
    for review in state["independent_reviews"].values():
        quote = review["answer"]["evidence_quote"]
        page = locate(quote)
        if page in by_page:
            raise ValueError("Ambiguous review order")
        by_page[page] = quote
    if by_page.keys() != pages.keys() or state.get("pending_audits"):
        raise ValueError("Incomplete independent reviews")
    notes = [n for p in state["plans"].values() for n in p["notes"]]
    result = recover(answer, [by_page[k] for k in sorted(pages)], pages, notes)
    for change in result["changes"]:
        locate(change["quote"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bank", "digest", "pdf", "folder"):
        parser.add_argument(name)
    args = parser.parse_args()
    print(json.dumps(recheck(Path(args.bank).read_bytes(), args.digest, Path(args.pdf), Path(args.folder)),
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
