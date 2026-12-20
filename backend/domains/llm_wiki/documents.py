"""Document and media adapters for LLM Wiki source extraction."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Protocol

from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK
from backend.domains.llm_wiki.markup_blocks import blocks
from backend.domains.llm_wiki.mixed_scan import Crop, image_crop, supplemental_text
from backend.domains.llm_wiki.source_structure import HeadingContext



Segment = dict[str, object]
TextExtractor = Callable[[Path], str]
SegmentsExtractor = Callable[[Path], list[Segment]]
TemporaryRoot = Callable[[], Path]


class _PillowImage(Protocol):
    def save(self, path: str) -> object: ...
    def close(self) -> None: ...


class _PdfBitmap(Protocol):
    def to_pil(self) -> _PillowImage: ...
    def close(self) -> None: ...


class _PdfPage(Protocol):
    def render(self, *, scale: float, crop: Crop = ...) -> _PdfBitmap: ...
    def close(self) -> None: ...


class _PdfDocument(Protocol):
    def __getitem__(self, page_index: int) -> _PdfPage: ...
    def close(self) -> None: ...


def _close_pdf(document: _PdfDocument) -> None:
    with PDFIUM_LOCK:
        document.close()


def _blank_scan(path: Path) -> bool:
    """Only tolerate scanner shadows along the outer edge of a white sheet."""
    from PIL import Image, ImageChops

    with Image.open(path) as image:
        # At 144 dpi eight pixels are ~1.4 mm. Scale down for small sheets.
        width, height = image.size
        edge = min(8, min(width, height) // 80)
        with image.crop((edge, edge, width - edge, height - edge)) as interior:
            with interior.convert("RGB") as rgb:
                return ImageChops.invert(rgb).getbbox() is None


def _visible_page(path: Path, page_number: int, visible: bool) -> bool:
    if shutil.which("tesseract"):
        return visible
    from backend.domains.llm_wiki.pdf_evidence import nonblank
    return nonblank(path, page_number)


def extract_pdf(
    path: Path,
    *,
    run_tesseract: TextExtractor,
    temporary_root: TemporaryRoot,
    logger: logging.Logger,
) -> list[Segment]:
    """Extract page and paragraph locators from a PDF, with bounded OCR fallback."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    from backend.domains.llm_wiki.media_structure import pdf_sections
    from backend.domains.llm_wiki.pdf_headings import detect_pdf_typographic_headings
    from backend.domains.llm_wiki.pdf_hierarchy import recover_pdf_hierarchy

    headings = pdf_sections(reader)
    typographic = detect_pdf_typographic_headings(reader)
    first_lines: list[str] = []
    segments: list[Segment] = []
    pdfium: _PdfDocument | None = None
    seen_headers: set[str] = set()
    with ExitStack() as resources:
        for page_number, page in enumerate(reader.pages, start=1):
            text = str(page.extract_text() or "").strip()
            density = len(re.sub(r"\s+", "", text))
            header = re.sub(r"\d+", "#", text.partition("\n")[0])
            sparse = density < 260 or (density < 500 and header in seen_headers)
            seen_headers.add(header)
            mixed = bool(text and getattr(page, "images", ()))
            visible = False
            if (density < 30 and shutil.which("tesseract")) or mixed:
                try:
                    if pdfium is None:
                        import pypdfium2  # type: ignore[import-untyped]  # Third-party adapter lacks py.typed.

                        with PDFIUM_LOCK:
                            pdfium = pypdfium2.PdfDocument(str(path))
                        resources.callback(_close_pdf, pdfium)
                    with tempfile.NamedTemporaryFile(suffix=".png", dir=temporary_root()) as tmp:
                        with PDFIUM_LOCK, ExitStack() as rendered:
                            pdf_page = pdfium[page_number - 1]
                            rendered.callback(pdf_page.close)
                            crop = image_crop(pdf_page, dense=not sparse) if mixed else (0, 0, 0, 0)
                            if crop is not None:
                                if not shutil.which("tesseract"):
                                    raise RuntimeError("Tesseract is unavailable for a mixed image page")
                                bitmap = pdf_page.render(scale=2.0, crop=crop)
                                rendered.callback(bitmap.close)
                                image = bitmap.to_pil()
                                rendered.callback(image.close)
                                image.save(tmp.name)
                        if crop is not None:
                            recognized = run_tesseract(Path(tmp.name))
                            if recognized.strip():
                                text = supplemental_text(text, recognized)
                            elif not text:
                                visible = not _blank_scan(Path(tmp.name))
                                if visible and page.images:
                                    raise RuntimeError("OCR returned no text for an image page")
                except Exception as error:
                    logger.warning("llm_wiki PDF OCR failed on page %s: %s", page_number, error)
                    raise RuntimeError(f"PDF OCR incomplete on page {page_number}: {error}") from error
            elif not text and page.images:
                raise RuntimeError(f"PDF OCR is required on page {page_number}, but Tesseract is unavailable")
            if not text:
                if _visible_page(path, page_number, visible):
                    reference = f"[PDF diagram, page {page_number}]"
                    first_lines.append(reference)
                    segments.append({"text": reference, "locator": {
                        "page": page_number, "paragraph": 1, "block": "diagram", "requires_visual_review": True,
                    }})
            for paragraph_number, piece in enumerate(_paragraph_pieces(text), start=1):
                first_lines.append(" ".join(piece.splitlines()[0].split()))
                segments.append(
                    {
                        "text": " ".join(piece.split()),
                        "locator": {"page": page_number, "paragraph": paragraph_number},
                    }
                )
    recover_pdf_hierarchy(segments, headings, typographic, first_lines=first_lines)
    return segments


def _docx_text(paragraph: Any) -> str:
    from backend.domains.llm_wiki.markup_inline import _script

    runs = paragraph.runs
    if "".join(run.text for run in runs) != paragraph.text:
        return str(paragraph.text)
    return "".join(_script(run.text, bool(run.font.superscript))
                   if run.text and (run.font.superscript or run.font.subscript)
                   else run.text for run in runs)


def extract_docx(path: Path) -> list[Segment]:
    """Extract paragraphs with their most recent document heading."""
    from docx import Document
    from docx.table import Table

    document = Document(str(path))
    segments: list[Segment] = []
    structure = HeadingContext()
    paragraph_number = 0
    for paragraph in document.iter_inner_content():
        if isinstance(paragraph, Table):
            paragraph_number += 1
            segments.append({"text": "\n".join(" | ".join("\n".join(_docx_text(p) for p in cell.paragraphs) for cell in row.cells)
                                                  for row in paragraph.rows),
                             "locator": {**structure.locator(), "paragraph": paragraph_number,
                                         "block": "table"}})
            continue
        text = _docx_text(paragraph).strip()
        if not text:
            continue
        style_name = str(getattr(paragraph.style, "name", "") or "")
        if style_name.lower().startswith("heading"):
            level = re.search(r"\d+", style_name)
            structure.push(int(level[0]) if level else 1, text)
            continue
        paragraph_number += 1
        segments.append(
            {
                "text": text,
                "locator": {**structure.locator(), "paragraph": paragraph_number},
            }
        )
    return segments


def extract_epub(path: Path) -> list[Segment]:
    """Extract ordered paragraph locators from EPUB document items."""
    from bs4 import BeautifulSoup
    from ebooklib import ITEM_DOCUMENT, epub  # type: ignore[import-untyped]  # Third-party adapter lacks py.typed.

    book = epub.read_epub(str(path))
    segments: list[Segment] = []
    chapter_number = 0
    documents = list(book.get_items_of_type(ITEM_DOCUMENT))
    by_id = {item.get_id(): item for item in documents}
    ordered = [by_id[item_id] for item_id, _linear in book.spine if item_id in by_id]
    ordered.extend(item for item in documents if item not in ordered)
    for item in ordered:
        if isinstance(item, epub.EpubNav):
            continue
        chapter_number += 1
        soup = BeautifulSoup(item.get_content(), "html.parser")
        title_node = soup.find(["h1", "h2", "title"])
        chapter = title_node.get_text(" ", strip=True) if title_node else ""
        structure = HeadingContext(prefix=f"{item.get_name()}:")
        if title_node is not None and title_node.name == "title":
            structure.push(1, chapter)
        segments.extend(blocks(soup, structure, chapter=chapter, chapter_number=chapter_number))
    return segments


def extract_html(raw_html: str) -> list[Segment]:
    """Extract readable HTML blocks with heading context."""
    from bs4 import BeautifulSoup

    return blocks(BeautifulSoup(raw_html, "html.parser"), HeadingContext())


def extract_text_file(path: Path) -> list[Segment]:
    """Extract paragraph and line locators from a UTF-8-compatible text file."""
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    return paragraph_segments(raw, locator_prefix="lines")


def paragraph_segments(raw: str, *, locator_prefix: str) -> list[Segment]:
    """Split text without losing stable line-range locators."""
    segments: list[Segment] = []
    structure = HeadingContext()
    lines: list[str] = []
    start = 1

    def flush(end: int, *, heading: bool = False) -> None:
        if not lines:
            return
        segments.append(
            {
                "text": " ".join(lines),
                "locator": {
                    "kind": locator_prefix,
                    **structure.locator(),
                    "line_start": start,
                    **({"requires_visual_review": True} if any("�" in line for line in lines) else {}),
                    "line_end": end,
                    **({"block": "heading"} if heading else {}),
                },
            }
        )
        lines.clear()

    fenced = False
    raw_lines = str(raw or "").splitlines()
    for number, line in enumerate(raw_lines, start=1):
        text = line.strip()
        if text.startswith(("```", "~~~")):
            fenced = not fenced
        heading_match = re.match(r"^(#{1,6})\s+(.+?)(?:\s+#+)?$", text) if not fenced else None
        if heading_match:
            flush(number - 1)
            structure.push(len(heading_match[1]), heading_match[2].strip())
            start = number
            lines.append(text)
            flush(number, heading=True)
        elif not text:
            flush(number - 1)
        else:
            if not lines:
                start = number
            lines.append(text)
    flush(len(raw_lines))
    return segments


def extract_image(
    path: Path,
    *,
    run_tesseract: TextExtractor,
) -> list[Segment]:
    """Extract OCR paragraphs with visual locators."""
    text = run_tesseract(path)
    return [
        {"text": paragraph, "locator": {"image": path.name, "paragraph": index}}
        for index, paragraph in enumerate(split_paragraphs(text), start=1)
    ]


def ocr_languages(binary: str) -> list[str]:
    languages = available_tesseract_languages(binary)
    return [language for language in ("cat", "spa", "eng", "fra") if language in languages]


def run_tesseract(path: Path, *, extraction_error: type[RuntimeError]) -> str:
    """Run OCR using the languages available on the current host."""
    binary = shutil.which("tesseract")
    if not binary:
        raise extraction_error("Tesseract is not installed")
    requested = ocr_languages(binary)
    command = [binary, str(path.resolve()), "stdout"]
    if requested:
        command.extend(["-l", "+".join(requested)])
    process = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if process.returncode != 0:
        raise extraction_error(process.stderr.strip() or "Tesseract failed")
    return process.stdout.strip()


def available_tesseract_languages(binary: str) -> set[str]:
    """Return installed OCR languages, or an empty set when probing fails."""
    try:
        process = subprocess.run(
            [binary, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return {line.strip() for line in process.stdout.splitlines()[1:] if line.strip()}
    except Exception:
        return set()


def extract_audio(path: Path) -> list[Segment]:
    """Extract timed transcript segments from an audio file."""
    from backend.services.transcription import transcribe

    result = transcribe(str(path))
    raw_segments = result.get("segments") or []
    if not isinstance(raw_segments, list):
        return []
    segments: list[Segment] = [
        {
            "text": str(item.get("text") or "").strip(),
            "locator": {
                "start": float(item.get("start") or 0),
                "end": float(item.get("end") or 0),
            },
        }
        for item in raw_segments
        if isinstance(item, dict) and str(item.get("text") or "").strip()
    ]
    from backend.domains.llm_wiki.media_structure import file_chapters, timed_sections
    return timed_sections(segments, result.get("chapters") or file_chapters(path))


def extract_video(
    path: Path,
    *,
    extract_audio_segments: SegmentsExtractor,
    run_tesseract: TextExtractor,
    temporary_root: TemporaryRoot,
    logger: logging.Logger,
) -> list[Segment]:
    """Combine timed transcription with bounded visual keyframe OCR."""
    segments = extract_audio_segments(path)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not shutil.which("tesseract"):
        return segments
    with tempfile.TemporaryDirectory(
        prefix="gnosi-llm-wiki-frames-",
        dir=temporary_root(),
    ) as temporary_directory:
        pattern = str(Path(temporary_directory) / "frame-%04d.jpg")
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(path),
            "-vf",
            "fps=1/60,scale=1280:-2",
            "-frames:v",
            "40",
            pattern,
        ]
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if process.returncode != 0:
            logger.warning("llm_wiki keyframe extraction failed: %s", process.stderr.strip())
            return segments
        frames = sorted(Path(temporary_directory).glob("frame-*.jpg"))
        for frame_index, frame in enumerate(frames, start=1):
            try:
                text = run_tesseract(frame)
            except Exception:
                continue
            for paragraph in split_paragraphs(text):
                segments.append(
                    {
                        "text": paragraph,
                        "locator": {
                            "start": float((frame_index - 1) * 60),
                            "frame": frame_index,
                            "visual": True,
                        },
                    }
                )
    return sorted(segments, key=_segment_start)


def _segment_start(segment: Segment) -> float:
    locator = segment.get("locator")
    if not isinstance(locator, dict):
        return 0.0
    return float(locator.get("start") or 0)


def _paragraph_pieces(text: str) -> list[str]:
    """Keep physical line breaks available to the PDF heading detector."""
    return [piece.strip() for piece in re.split(r"\n\s*\n+|(?<=\.)\s*\n+", str(text or "")) if piece.strip()]


def split_paragraphs(text: str) -> list[str]:
    """Normalize paragraphs while retaining their source order."""
    return [" ".join(piece.split()) for piece in _paragraph_pieces(text)]


__all__ = [
    "Segment",
    "available_tesseract_languages",
    "extract_audio",
    "extract_docx",
    "extract_epub",
    "extract_html",
    "extract_image",
    "extract_pdf",
    "extract_text_file",
    "extract_video",
    "paragraph_segments",
    "run_tesseract",
    "split_paragraphs",
]
