"""Read bibliographic hints from a PDF without opening a Vault."""

from __future__ import annotations

import io
import logging
import re


_log = logging.getLogger("backend.api.vault_routes")


def extract_text_from_pdf(data: bytes, max_pages: int = 5) -> str:
    """Text of the first `max_pages` pages of a PDF. Empty if pypdf is not
    available or the PDF is scanned (no text layer)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        _log.warning("pypdf not installed: PDF recognition disabled")
        return ""
    try:
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages[:max_pages]:
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                continue
        return "\n".join(parts)
    except Exception as e:
        _log.warning(f"PDF il·legible: {e}")
        return ""


def pdf_embedded_metadata(data: bytes) -> dict[str, object]:
    """Best-effort bibliographic metadata from a PDF's document-info dictionary.

    Reads `/Title`, `/Author` and the year from `/CreationDate`. These fields
    exist even in scanned PDFs with no text layer, so they let us register a
    source that carries no DOI/ISBN/arXiv. Returns `{}` when pypdf is missing or
    the PDF exposes nothing usable.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        return {}
    try:
        info = PdfReader(io.BytesIO(data)).metadata
    except Exception as e:
        _log.warning(f"PDF metadata unreadable: {e}")
        return {}
    if not info:
        return {}
    out: dict[str, object] = {}
    try:
        title = (info.title or "").strip()
        if title:
            out["title"] = title
        author = (info.author or "").strip()
        if author:
            out["author"] = author
        m = re.search("\\d{4}", str(info.creation_date_raw or ""))
        if m:
            out["year"] = m.group(0)
    except Exception as e:
        _log.warning(f"PDF metadata fields unreadable: {e}")
    return out


def title_from_filename(filename: str) -> str:
    """Human-readable title guessed from a PDF filename (last-resort source).

    Strips any path and the `.pdf` extension and turns underscores into spaces.
    Hyphens are kept (they are often part of real titles). Returns '' for an
    empty or extension-only name.
    """
    if not filename:
        return ""
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = re.sub("\\.pdf$", "", stem, flags=re.IGNORECASE)
    stem = re.sub("_+", " ", stem)
    return re.sub("\\s+", " ", stem).strip()
