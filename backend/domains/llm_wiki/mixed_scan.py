"""Restrict supplemental PDF OCR to plausible missing scan regions."""
from __future__ import annotations

from contextlib import closing
import re
from typing import Any

Crop = tuple[float, float, float, float]


def _uncovered_ink(page: Any, crop: Crop) -> bool:
    """Check for sparse rows of high-contrast shapes outside native text rectangles."""
    from PIL import ImageDraw

    width, height = page.get_size()
    scale = min(1.5, 1600 / max(width, height))
    left, _, _, top = crop
    with closing(page.render(scale=scale, crop=crop)) as bitmap, bitmap.to_pil() as image:
        gray = image.convert("L")
    with gray, closing(page.get_textpage()) as text:
        mask = ImageDraw.Draw(gray)
        for i in range(text.count_rects()):
            x0, y0, x1, y1 = text.get_rect(i)
            mask.rectangle(((x0-left)*scale-2, (height-y1-top)*scale-2,
                            (x1-left)*scale+2, (height-y0-top)*scale+2), fill=255)
        # Reject continuous-tone photos and nearly uniform backgrounds.
        hist = gray.histogram()
        if sum(hist[210:]) < gray.width * gray.height * .45 or not sum(hist[:150]):
            return False
        with gray.point(lambda v: 255 if v < 150 else 0) as ink:
            rows = ink.tobytes()
            count = 0
            for y in range(ink.height):
                row = rows[y*ink.width:(y+1)*ink.width]
                if row.count(b"\x00\xff") >= 4 and row.count(b"\xff") < ink.width * .7:
                    count += 1
                    if count >= 2:
                        return True
            return False


def image_crop(page: Any, *, dense: bool = False) -> Crop | None:
    """Find a bounded union in PDFium's coordinate space. Ignore ornaments."""
    from pypdfium2 import raw  # type: ignore[import-untyped]  # Third-party adapter lacks py.typed.

    width, height = page.get_size()
    boxes = []
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
        if obj.level or page.get_rotation() or page.get_bbox()[:2] != (0, 0):
            # Nested form transforms and rotated coordinates are not page-relative.
            full = (0., 0., 0., 0.)
            return full if not dense or page.get_rotation() or _uncovered_ink(page, full) else None
        x0, y0, x1, y1 = obj.get_bounds()
        left, bottom = max(0, x0), max(0, y0)
        right, top = min(width, x1), min(height, y1)
        if right > left and top > bottom:
            if dense and ((right-left)*(top-bottom) < width*height*.025
                          or not _uncovered_ink(page, (left, bottom, width-right, height-top))):
                continue
            boxes.append((left, bottom, right, top))
    if not boxes or (not dense and sum((r-l)*(t-b) for l, b, r, t in boxes) < width * height * 0.15):
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            width - max(b[2] for b in boxes), height - max(b[3] for b in boxes))


def supplemental_text(native: str, recognized: str) -> str:
    """Keep the original transcript exact. Avoid repeating its header in OCR."""
    if not native:
        return recognized
    key = " ".join(native.split())
    extra = []
    for line in recognized.splitlines():
        folded = " ".join(line.split())
        if folded and re.search(r"(?<!\w)" + re.escape(folded) + r"(?!\w)", key):
            continue
        extra.append(line)
    tail = "\n".join(extra).strip()
    return native + "\n\n" + tail if tail else native
