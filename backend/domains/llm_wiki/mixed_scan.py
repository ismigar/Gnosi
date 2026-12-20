"""Restrict supplemental PDF OCR to plausible missing scan regions."""
from __future__ import annotations

import re
from typing import Any

Crop = tuple[float, float, float, float]


def image_crop(page: Any) -> Crop | None:
    """Find a bounded union in PDFium's coordinate space. Ignore ornaments."""
    from pypdfium2 import raw  # type: ignore[import-untyped]  # Third-party adapter lacks py.typed.

    width, height = page.get_size()
    boxes = []
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
        if obj.level or page.get_rotation() or page.get_bbox()[:2] != (0, 0):
            # Nested form transforms and rotated coordinates are not page-relative.
            return (0, 0, 0, 0)
        x0, y0, x1, y1 = obj.get_bounds()
        left, bottom = max(0, x0), max(0, y0)
        right, top = min(width, x1), min(height, y1)
        if right > left and top > bottom:
            boxes.append((left, bottom, right, top))
    if sum((r-l)*(t-b) for l, b, r, t in boxes) < width * height * 0.15 or not boxes:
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
