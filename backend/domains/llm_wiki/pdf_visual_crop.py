"""Render a local PDF excerpt using the unique coordinates of a literal text anchor."""
from __future__ import annotations

from io import BytesIO
from math import isfinite
from pathlib import Path


from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK


def render_anchor_crop(pdf_path: Path, pdf_page: int, anchor: str) -> bytes:
    """Return a PNG of the anchor and nearby print on a one-based physical page."""
    import pypdfium2 as pdfium  # type: ignore[import-untyped]

    if not anchor.strip() or len(anchor) > 256 or "\x00" in anchor:
        raise ValueError("A nonempty literal anchor of at most 256 characters is required")
    with PDFIUM_LOCK, pdfium.PdfDocument(pdf_path) as document:
        if not 1 <= pdf_page <= len(document):
            raise ValueError("Physical PDF page is outside the document")
        page = document[pdf_page - 1]
        text = page.get_textpage()
        search = text.search(anchor, match_case=True, consecutive=True)
        match = search.get_next()
        if match is None or search.get_next() is not None:
            raise ValueError("The anchor must occur exactly once on the supplied page")
        index, length = match
        if text.get_text_range(index, length) != anchor:
            raise ValueError("PDF search did not locate the exact literal")
        rects = [text.get_rect(i) for i in range(text.count_rects(index, length))]
        if not rects or not all(isfinite(v) for rect in rects for v in rect):
            raise ValueError("The anchor has no usable geometry")
        x0, y0, x1, y1 = page.get_bbox()
        left = min(r[0] for r in rects)
        bottom = min(r[1] for r in rects)
        right = max(r[2] for r in rects)
        top = max(r[3] for r in rects)
        if not (x0 <= left < right <= x1 and y0 <= bottom < top <= y1):
            raise ValueError("The anchor geometry falls outside the visible page")
        left, bottom = max(x0, left - 18), max(y0, bottom - 9)
        right, top = min(x1, right + 18), min(y1, top + 9)
        if right - left > 512 or top - bottom > 96:
            raise ValueError("The anchor is too dispersed for a scoped excerpt")
        # Apply PDF coordinates before rotation. The opened document is never saved.
        page.set_cropbox(left, bottom, right, top)
        bitmap = page.render(scale=3, draw_annots=False)
        try:
            with bitmap.to_pil() as image:
                output = BytesIO()
                # Printed glyphs need contrast and edge detail. A compact grayscale
                # palette keeps the image legible within the reading reservation.
                image.convert("L").quantize(colors=16).save(output, format="PNG", optimize=True)
                return output.getvalue()
        finally:
            bitmap.close()
