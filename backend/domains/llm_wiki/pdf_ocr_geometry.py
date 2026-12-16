"""Word-level local OCR for PDF pages with no usable native text layer."""
from __future__ import annotations

import io
import shutil
import subprocess
from contextlib import closing
from dataclasses import dataclass
from typing import Any

from backend.domains.llm_wiki.documents import available_tesseract_languages


REASONS = {
    "unavailable": "The PDF attachment is unavailable.",
    "page": "The cited page is outside the PDF.",
    "geometry": "The PDF could not supply usable highlight coordinates.",
    "ambiguous": "The quotation occurs more than once and the context does not distinguish it.",
    "missing": "The full quotation was not found in the page text.",
    "ocr_unavailable": "The page needs OCR but Tesseract is unavailable.",
    "ocr_timeout": "The page needs OCR but recognition timed out.",
    "ocr_failed": "OCR could not read this page.",
    "ocr_empty": "OCR detected no words on this page.",
    "ocr_missing": "OCR could not locate the full quotation as consecutive words.",
    "ocr_ambiguous": "OCR found multiple matches and the context does not distinguish them.",
    "ocr_geometry": "OCR found the words but their coordinates are incomplete.",
}


@dataclass(frozen=True)
class Word:
    text: str
    line: tuple[str, ...]
    box: tuple[int, int, int, int]


def recognize(png: bytes) -> list[Word]:
    """Use the same image scale, language order and segmentation as PDF extraction."""
    binary = shutil.which("tesseract")
    if not binary:
        raise FileNotFoundError("tesseract")
    available = available_tesseract_languages(binary)
    languages = "+".join(lang for lang in ("cat", "spa", "eng", "fra") if lang in available)
    args = [binary, "stdin", "stdout"]
    if languages:
        args.extend(["-l", languages])
    result = subprocess.run([*args, "tsv"], input=png, capture_output=True, timeout=60, check=True)
    words = []
    for row in result.stdout.decode("utf-8").splitlines()[1:]:
        fields = row.split("\t", 11)
        if fields[0] != "5":
            continue
        if len(fields) != 12:
            raise ValueError("Incomplete OCR row")
        if fields[11].strip():
            x, y, width, height = map(int, fields[6:10])
            words.append(Word(fields[11].strip(), tuple(fields[1:5]), (x, y, x + width, y + height)))
    return words


def _matches(tokens: list[str], phrase: str) -> list[tuple[int, int]]:
    query = phrase.casefold().split()
    if not query:
        return []
    return [(i, i + len(query)) for i, word in enumerate(tokens)
            if word == query[0] and tokens[i:i + len(query)] == query]


@dataclass(frozen=True)
class Scan:
    words: list[Word]
    width: int
    height: int
    error: str = ""

    def locate(self, page: Any, index: int, quote: str, context: str) -> tuple[dict[str, object] | None, str]:
        if self.error:
            return None, self.error
        tokens = [word.text.casefold() for word in self.words]
        matches = _matches(tokens, quote)
        if not matches:
            return None, "ocr_missing"
        if len(matches) > 1:
            anchors = _matches(tokens, context)
            if len(anchors) == 1:
                a, b = anchors[0]
                matches = [(i, j) for i, j in matches if a <= i and j <= b]
            if len(matches) != 1:
                return None, "ocr_ambiguous"
        start, end = matches[0]
        lines: dict[tuple[str, ...], list[int]] = {}
        for word in self.words[start:end]:
            x, y, right, bottom = word.box
            if not (0 <= x < right <= self.width and 0 <= y < bottom <= self.height):
                return None, "ocr_geometry"
            left, top, r, btm = lines.get(word.line, list(word.box))
            lines[word.line] = [min(x, left), min(y, top), max(right, r), max(bottom, btm)]
        from pypdfium2 import PdfPosConv  # type: ignore[import-untyped]  # PDFium ships no type stubs.
        converter = PdfPosConv(page, (0, 0, self.width, self.height, 0))
        rects = []
        for x, y, right, bottom in lines.values():
            # The page conversion includes the crop origin and intrinsic rotation.
            x1, y1 = converter.to_page(x, y)
            x2, y2 = converter.to_page(right, bottom)
            if x1 == x2 or y1 == y2:
                return None, "ocr_geometry"
            rects.append([min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)])
        offset = sum(len(w.text) + 1 for w in self.words[:start])
        top = round(min(line[1] for line in lines.values()) / 2)
        return {"page_index": index, "rects": rects, "matched_text": quote,
                "sort_index": f"{index:05}|{offset:06}|{top:05}", "start": offset, "count": len(quote),
                "page_text_length": len(" ".join(tokens))}, ""


def scan_page(page: Any) -> Scan:
    """Render only once per scanned page in an annotation batch. Keep no PDF handles."""
    with closing(page.render(scale=2.0)) as bitmap, closing(bitmap.to_pil()) as image:
        data = io.BytesIO()
        image.save(data, format="PNG")
        width, height = image.size
    try:
        words = recognize(data.getvalue())
    except FileNotFoundError:
        return Scan([], width, height, "ocr_unavailable")
    except subprocess.TimeoutExpired:
        return Scan([], width, height, "ocr_timeout")
    except (subprocess.SubprocessError, OSError, ValueError):
        return Scan([], width, height, "ocr_failed")
    return Scan(words, width, height, "" if words else "ocr_empty")
