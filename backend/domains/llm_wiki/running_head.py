"""Corroborate a noisy author heading only within one cited PDF."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from contextlib import closing
from difflib import SequenceMatcher
import hashlib
import io
from pathlib import Path
import re

from .chunking import records


Row = dict[str, Any]


def cited_segment(note: Row, origins: Sequence[Row]) -> tuple[Row, Row] | None:
    citations = records(note.get("citations"))
    if not citations or len({c.get("segment_id") for c in citations}) != 1:
        return None
    key = citations[0].get("segment_id")
    matches = [(o, s) for o in origins for s in records(o.get("segments")) if key and s.get("id") == key]
    if len(matches) != 1:
        return None
    origin, segment = matches[0]
    text = segment.get("text")
    if not isinstance(text, str):
        return None
    for c in citations:
        quote = c.get("quote")
        if (c.get("origin_id", origin.get("origin_id")) != origin.get("origin_id")
                or not isinstance(quote, str) or not quote or quote not in text
                or c.get("locator") != segment.get("locator")):
            return None
    return origin, segment


def _read(document: Any, index: int) -> list[str]:
    from .pdf_ocr_geometry import recognize

    with closing(document[index-1]) as page, closing(page.render(scale=3)) as bitmap, closing(bitmap.to_pil()) as image:
        with closing(image.crop((0, 0, image.width, int(image.height*.14)))) as top:
            buf = io.BytesIO()
            top.save(buf, format="PNG")
            return [w.text for w in recognize(buf.getvalue())][:3]


def _matching_heads(origin: Row, page: int, title: str) -> dict[int, str] | None:
    heads = {}
    conflicts = set()
    for s in origin["segments"]:
        index = s["locator"]["page"]
        if not 0 < index <= page or page-index > 4:
            continue
        match = re.match(r"^(\d+) ([A-ZÀ-Þ]{3,} [A-ZÀ-Þ]{3,})\b", s["text"])
        if not match:
            continue
        if match[2].split()[-1] != title.split()[-1] or SequenceMatcher(None, match[2], title).ratio() < .8:
            conflicts.add(index)
        else:
            heads[index] = match[1]
    if len(set(heads) - {page}) < 2 or len({int(n)-i for i, n in heads.items()}) != 1:
        return None
    if any(i >= min(heads) for i in conflicts):
        return None
    return heads


def verified_heading(note: Row, origins: Sequence[Row]) -> str | None:
    names: list[str] = re.findall(r"(?:^|[.!?] )([A-ZÀ-Þ][a-zà-ÿ]+ [A-ZÀ-Þ][a-zà-ÿ]+) presenta ", note["body_md"])
    if len(names) != 1:
        return None
    try:
        if not (pair := cited_segment(note, origins)):
            return None
        origin, segment = pair
        if origin.get("kind") != "pdf":
            return None
        page = segment["locator"]["page"]
        title = names[0].upper()
        heads = _matching_heads(origin, page, title)
        if not heads:
            return None
        import pypdfium2 as pdfium  # type: ignore[import-untyped]

        with Path(origin["_annotation_pdf_path"]).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != origin["_annotation_pdf_sha256"]:
                return None
            stream.seek(0)
            with closing(pdfium.PdfDocument(stream)) as document:
                if page > len(document):
                    return None
                for i in range(min(heads), page+1):
                    words = _read(document, i)
                    if i in heads and words != [heads[i], *title.split()]:
                        return None
                    if (len(words) == 3 and words[0].isdigit()
                            and re.fullmatch(r"[A-ZÀ-Þ]{3,} [A-ZÀ-Þ]{3,}", " ".join(words[1:]))
                            and words[1:] != title.split()):
                        return None
                return title
    except Exception:
        # Optional evidence. Missing local files, renderer or OCR leave the warning intact.
        return None
    return None
