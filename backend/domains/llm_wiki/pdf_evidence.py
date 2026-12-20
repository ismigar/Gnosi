"""Fingerprint visible PDF evidence independently of container metadata."""
from __future__ import annotations

import hashlib
from contextlib import ExitStack
from pathlib import Path

from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK


def bind_pages(path: Path, segments: list[dict[str, object]]) -> list[dict[str, object]]:
    import pypdfium2 as pdfium  # type: ignore[import-untyped]  # Third-party adapter lacks py.typed.

    numbers = []
    for segment in segments:
        locator = segment.get("locator")
        page = locator.get("page") if isinstance(locator, dict) else None
        if not isinstance(page, int) or page < 1:
            return segments
        numbers.append(page)
    revisions: dict[int, str] = {}
    try:
        with PDFIUM_LOCK, pdfium.PdfDocument(str(path)) as document:
            for number in dict.fromkeys(numbers):
                with ExitStack() as stack:
                    page = document[number - 1]
                    stack.callback(page.close)
                    size = page.get_size()
                    bitmap = page.render(scale=min(2.0, 1800 / max(size)))
                    stack.callback(bitmap.close)
                    image = bitmap.to_pil()
                    stack.callback(image.close)
                    digest = hashlib.sha256(repr((size, image.size, image.mode)).encode())
                    digest.update(image.tobytes())
                    revisions[number] = digest.hexdigest()
    except Exception:
        # Without a complete rendering, finalize_origin binds the whole file digest.
        return segments
    return [{**segment, "page_revision": revisions[number]}
            for segment, number in zip(segments, numbers, strict=True)]


def nonblank(path: Path, number: int) -> bool:
    """Check even simple vector shapes when no OCR bitmap was produced."""
    import pypdfium2 as pdfium  # type: ignore[import-untyped]  # Third-party adapter lacks py.typed.
    from PIL import ImageChops

    with PDFIUM_LOCK, pdfium.PdfDocument(str(path)) as document, ExitStack() as stack:
        page = document[number - 1]
        stack.callback(page.close)
        bitmap = page.render(scale=min(2.0, 1800 / max(page.get_size())))
        stack.callback(bitmap.close)
        with bitmap.to_pil() as image, image.convert("RGB") as rgb:
            return ImageChops.invert(rgb).getbbox() is not None
