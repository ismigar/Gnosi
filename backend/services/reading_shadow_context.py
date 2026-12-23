"""Read-only evidence for a parallel trial. No evaluator, job, provider or vault access."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from backend.domains.llm_wiki.claim_alignment import clauses
from backend.domains.llm_wiki.pdf_page_context import page_context, page_edges
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_source_evidence import expand, locations
from backend.services.reading_source_trial import Row, UncertainReview, _READ, _audit, _notes, source_window
from backend.services.reading_source_wire import _split, compact


def spans(pages: dict[int, str]) -> dict[str, Row]:
    rows = (dict(page=p, quote=text) for p, page in pages.items() for text in _split(page))
    return {f"S{i}": row for i, row in enumerate(rows, 1)}


def neighbors(catalog: dict[str, Row], identity: str) -> dict[str, list[str]]:
    """Page edges only propose context. Keep exact, separate page witnesses."""
    parts = {k: dict(id=k, text=row["quote"], origin_label=identity,
                     locator=dict(row.get("locator", {}), page=row["page"], paragraph=i))
             for i, (k, row) in enumerate(catalog.items(), 1)}
    chunks = [dict(id=str(p), kind="pdf", origin_id=identity, origin_label=identity,
                   segments=[s for s in parts.values() if s["locator"]["page"] == p])
              for p in dict.fromkeys(r["page"] for r in catalog.values())]
    edges = page_edges(chunks)
    links = {k: [] for k in parts}
    for key, part in parts.items():
        neighbors = page_context(edges, [part], [part])
        for a, b in neighbors.pairs:
            if 1 in (a, b):
                other = neighbors.additions[max(a, b) - 2]["id"]
                if abs(parts[other]["locator"]["page"] - part["locator"]["page"]) == 1:
                    links[key].append(other)
    return links


@dataclass(frozen=True)
class Window:
    pdf: Path
    digest: str
    language: str
    origin: Row
    pages: dict[int, str]
    catalog: dict[str, Row]
    links: dict[str, list[str]]
    draft: list[Row]
    flags: list[Row]

    def context(self, focus: list[str]) -> list[str]:
        ids = list(self.catalog)
        wanted = set(focus)
        for key in focus:
            i = ids.index(key)
            wanted.update(self.links[key])
            for other in ids[max(0, i - 1):i + 2]:
                if self.catalog[key]["page"] == self.catalog[other]["page"]:
                    wanted.add(other)
        return [s for s in ids if s in wanted]

    def evidence(self, ids: list[str]) -> Row:
        return {key: self.catalog[key] for key in dict.fromkeys(ids)}

    def citations(self, note: Row) -> list[str]:
        return [key for key, span in self.catalog.items() if span in note["citations"]]


def draft_view(notes: list[Row]) -> list[Row]:
    """Expose the full reading for coverage lookup, without judgments."""
    pairs = locations(notes)
    return [dict(title=n["title"], thesis=n["thesis"],
                 body={key: text for key, (pos, text) in pairs.items() if pos == i})
            for i, n in enumerate(notes, 1)]


def statements(note: Row) -> dict[str, str]:
    fields = {"title": note["title"], "body": note["body_md"]}
    fields.update({f"thesis{i}": t for i, t in enumerate(note["thesis"], 1)})
    return {f"{field}.{i}": part for field, text in fields.items()
            for i, part in enumerate(clauses(text) or [text], 1)}


def prepare(pdf: Path, receipt: Row, reader: str, review: Row) -> Window:
    """Bind the first archived reader/reviewer exchange to the actual authorized PDF."""
    data = pdf.read_bytes()
    digest = sha256(data).hexdigest()
    first, last, language = receipt["first"], receipt["last"], receipt["language"]
    if (digest != receipt["pdf_sha256"] or type(first) is not int or type(last) is not int
            or language not in {"ca", "es", "en", "fr"}):
        raise ValueError("Invalid source selection")
    origin = source_window(data, first, last)
    pages = {s["locator"]["page"]: s["text"] for s in origin["segments"]}
    source = [dict(page=p, text=t) for p, t in pages.items()]
    if canonical_hash(source) != receipt["source_hash"]:
        raise ValueError("Different text layer")
    expanded = compact(lambda *_: reader)(_READ, dict(source=source, language=language))
    draft = _notes(json.loads(expanded), pages)
    if draft != receipt["draft"]:
        raise ValueError("Different draft")
    catalog = spans(pages)
    checked = expand(review, draft, catalog, locations(draft))
    try:
        _audit(checked, pages, draft, archived=True)
    except UncertainReview:
        pass  # The shadow investigates uncertainty. It never approves a reading.
    flags = [dict(id=i, sentence=r["sentence"], source=r["source"])
             for i, r in enumerate(review["checks"], 1)
             if r["status"] in {"uncertain", "contradiction", "omission"}]
    return Window(pdf, digest, language, origin, pages, catalog, neighbors(catalog, digest), draft, flags)
