"""Independent, local corroboration of simple scanned prose before image omission."""
from __future__ import annotations

from contextlib import closing
from hashlib import file_digest
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from typing import Any

from PIL import Image, ImageChops, ImageDraw

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK


def agrees(image: Image.Image, text: str, tsv: str) -> bool:
    """Require the same words, case and punctuation, and account for visible ink."""
    channels = image.convert("RGB").split()
    if any(ImageChops.difference(channels[0], channel).point(lambda p: 255 if p > 15 else 0).getbbox() for channel in channels[1:]):
        return False
    ink = image.convert("L").point(lambda p: 255 if p < 232 else 0)
    mask = ImageDraw.Draw(ink)
    tokens = []
    heights = []
    last = None
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t", 11)
        if len(cols) != 12 or cols[0] != "5":
            continue
        x, y, w, h = map(int, cols[6:10])
        word = cols[11]
        if not (90 <= float(cols[10]) <= 100) or not word or min(w, h) <= 0:
            return False
        if x < 0 or y < 0 or x + w > image.width or y + h > image.height or w > image.width * .35:
            return False
        if last and (y + h < last[1] or (x < last[0] and y < last[1] + last[2] // 2)):
            return False
        if last and y < last[1] + last[2] // 2 and x - last[3] > 2 * max(h, last[2]):
            return False
        last = x, y, h, x + w
        heights.append(h)
        mask.rectangle((x - 1, y - 1, x + w, y + h), fill=0)
        tokens.append(word)
    return (len(tokens) >= 90 and tokens == text.split() and ink.getbbox() is None
            and max(heights) <= 2 * sorted(heights)[len(heights) // 2])


def corroborate(path: Path, digest: str, page: int, text: str) -> bool:
    import pypdfium2 as pdfium  # type: ignore[import-untyped]
    from backend.domains.llm_wiki.documents import available_tesseract_languages
    binary = shutil.which("tesseract")
    if not binary:
        return False
    languages = available_tesseract_languages(binary)
    selected = [lang for lang in ("cat", "spa", "eng", "fra") if lang in languages]
    if not selected:
        return False
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            return False
        stream.seek(0)
        with PDFIUM_LOCK, pdfium.PdfDocument(stream) as doc, closing(doc[page - 1]) as source:
            width, height = source.get_size()
            if min(width, height) < 200 or max(width, height) > 1400:
                return False
            with closing(source.render(scale=2)) as bitmap:
                image = bitmap.to_pil().convert("RGB")
    with image, BytesIO() as data:
        image.save(data, format="PNG")
        output = subprocess.run([binary, "stdin", "stdout", "-l", "+".join(selected), "--psm", "6", "tsv"],
                                input=data.getvalue(), capture_output=True, timeout=6, check=True)
        return agrees(image, text, output.stdout.decode())


def verified_scan(reader: Any, origin: str, page: int, payload: dict[str, Any]) -> bool:
    """Only a clean initial review can omit an image. Evidence rounds retain it."""
    if any(payload.get(k) for k in ("prior_findings", "provisional_review", "evidence_lookup")):
        return False
    notes = records(payload.get("notes"))
    if not notes or any(n.get("validation_issues") or n.get("prior_observations") for n in notes):
        return False
    file = reader.pdf_origin_file(origin)
    if not file:
        return False
    path, digest = file
    labels = {c.get("origin_label") for c in reader.chunks if c.get("origin_id") == origin}
    if len(labels) != 1 or any(c.get("origin_label") in labels and c.get("origin_id") != origin for c in reader.chunks):
        return False
    originals = [s for o in reader.origins if o.get("origin_id") == origin
                 for s in records(o.get("segments")) if record(s.get("locator")).get("page") == page]
    supplied = [s for note in notes for s in [record(note.get("primary")), *records(note.get("support"))]]
    if not originals or any(not any(s.get("document") in labels and s.get("location") == original.get("locator")
                                    and s.get("text") == original.get("text") for s in supplied) for original in originals):
        return False
    try:
        return corroborate(Path(path), digest, page, " ".join(str(s["text"]) for s in originals))
    except (OSError, ValueError, RuntimeError, IndexError, subprocess.SubprocessError):
        return False
