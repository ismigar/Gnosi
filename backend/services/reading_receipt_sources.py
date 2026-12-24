"""Retain omitted attributed quotations separately from the reader's own prose."""
from pathlib import Path
import re

from backend.services.llm_wiki_pdf_annotations import _reading_citation_geometry
from backend.services.reading_local_trial import Row


def _attributions(candidates: list[Row], selected: list[Row], pages: set[int]) -> list[Row]:
    """Expose omitted names with their complete source sentence, never a guessed translation."""
    pattern = re.compile(r"\b[A-ZÀ-Þ][a-zà-ÿ]+ [A-ZÀ-Þ][a-zà-ÿ]+\b")
    visible = " ".join(x["text"] for x in selected)
    matches: list[Row] = []
    for c in candidates:
        for name in pattern.findall(c["body"]):
            if name.casefold() in visible.casefold():
                continue
            for source in c["pool"]:
                if source["page"] not in pages or name not in source["quote"]:
                    continue
                text = re.sub(r"^\d+\)\.\s+", "", source["quote"])
                if not re.search(r"\b(?:escri\w+|wrote|writes?|écrit|carta|letter|lettre|afirm\w+|diu|dijo|said|a dit)\b",
                                 text, re.I):
                    continue
                if (not text or not text[0].isupper() or not text.endswith((".", "!", "?"))
                        or len(text.split()) > 85 or not re.search(r"[«“\"]", text)):
                    continue
                source_line = dict(page=source["page"], quote=text)
                if source_line not in matches:
                    matches.append(source_line)
    return matches


def verify_attributions(edits: list[Row], origin: Row, pdf: Path, digest: str) -> None:
    """Verify supplementary source excerpts without treating them as summary evidence."""
    segments = {s["locator"]["page"]: s for s in origin["segments"]}
    notes: list[Row] = []
    for edit in edits:
        for excerpt in edit["attributions"]:
            segment = segments[excerpt["page"]]
            if segment["text"].count(excerpt["quote"]) != 1:
                raise ValueError("Ambiguous attribution")
            notes.append(dict(citations=[dict(segment_id=segment["id"], locator=segment["locator"],
                                              quote=excerpt["quote"])]))
    if not notes:
        return
    source = dict(origin, _annotation_pdf_path=str(pdf), _annotation_pdf_sha256=digest,
                  _annotation_source_uri="Library/Book.pdf")
    groups, resolved, _ = _reading_citation_geometry(notes, [source])
    if len(groups) != len(notes) or any(len(group) != 1 or not set(group) <= resolved for group in groups):
        raise ValueError("Unverified attribution")
