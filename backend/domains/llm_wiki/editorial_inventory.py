"""Page-bound editorial evidence. Context is never a substitute for a quotation."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from contextlib import closing
from hashlib import file_digest
from pathlib import Path
import re

from .reading_evidence import age_pairs, search_text
from .measurement_guard import math_conflict


def scan_evidence(pdf: Path, digest: str, pages: set[int]) -> dict[int, str]:
    if not pages:
        return {}
    import pypdfium2 as pdfium  # type: ignore[import-untyped]
    from .pdf_ocr_geometry import scan_page

    result = {}
    with pdf.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Changed PDF")
        stream.seek(0)
        with closing(pdfium.PdfDocument(stream)) as document:
            for index in sorted(pages):
                if not 1 <= index <= len(document):
                    raise ValueError("Invalid PDF page")
                with closing(document[index-1]) as page:
                    scan = scan_page(page)
                    if not scan.error:
                        result[index] = " ".join(w.text for w in scan.words)
    return result


def page_context(page: int, segments: list[dict[str, Any]]) -> list[list[int | str]]:
    """Recover both sides of page breaks, retaining physical page identities."""
    by_page = {s["locator"]["page"]: s["text"].strip() for s in segments}
    if len(by_page) != len(segments):
        raise ValueError("Ambiguous page")
    text = by_page[page]
    context: list[list[int | str]] = []
    if text[:1].islower() and (previous := by_page.get(page-1)) and previous[-1:] not in ".!?":
        context.append([page-1, re.split(r"(?<=[.!?])\s+", previous)[-1][-500:]])
    if text and text[-1] not in ".!?" and (following := by_page.get(page+1)) and following[:1].islower():
        context.append([page+1, re.split(r"(?<=[.!?])\s+", following)[0][:500]])
    return context


def missing_sentences(original: str, body: str) -> list[str]:
    """Only restore an intact suffix of a reviewed draft, never infer a missing premise."""
    if not body.endswith((".", "!", "?")) or not original.startswith(body+" "):
        return []
    suffix = original[len(body):].strip()
    if not suffix.endswith((".", "!", "?")) or "\n" in suffix:
        return []
    return re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ])", suffix)


def _values(text: str) -> list[str]:
    text = re.sub(r"([+−-])\s+(?=\d)", r"\1", text)
    return re.findall(r"(?<![\w+−-])[−+-]?\d+(?:[.,]\d+)?(?:/\d+)?(?:\s*%)?", text)


def structural_match(line: str, body: str) -> bool:
    """Check full numeric sequences inside one passage, including signs and ages."""
    if line == body or line in re.split(r"(?<=[.!?])\s+", body):
        return True
    if not any(t.isnumeric() for t in line):
        return True
    if re.search(r"[²³⁰⁴-⁹≥≤=<>ε]|(?<=\d)[+*/]", line):
        return False
    pairs = age_pairs(line)
    if pairs and len(_values(line)) == sum(sum(v is not None for v in group) for group in pairs):
        for part in re.split(r"(?<=[.!?])\s+", body):
            # Other rows may intervene. Never recover across different passages.
            if re.search(r"[+−-]\s*\d|\d[.,]\d+[.,]\d", line+" "+part):
                continue
            rows = iter(age_pairs(part))
            if all(pair in rows for pair in pairs):
                return True
        return False
    if math_conflict(line, [body]):
        return False
    values = [v.replace(" ", "").replace(",", ".") for v in _values(line)]
    if not values:
        return False
    for part in re.split(r"(?<=[.!?])\s+", body):
        offered = [v.replace(" ", "").replace(",", ".") for v in _values(part)]
        if (not math_conflict(line, [part]) and any(offered[i:i+len(values)] == values for i in range(len(offered)))
                and all(pair in age_pairs(part) for pair in age_pairs(line))):
            return True
    return False


def corroborated_terms(line: str, quotes: Sequence[str], visual: str) -> list[str]:
    """Only normalized terms present in both OCR and a cited span are retrieval hints."""
    def words(text: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{4,}", search_text(text).casefold()))
    return sorted(words(line) & words(" ".join(quotes)) & words(visual))


# Only for retrieval. These equivalences cannot discharge a failed review.
_TERMS = ("amistad amistat friendship", "amor love", "naturaleza naturales natura naturals",
          "educación educació education", "aprendizaje aprenentatge learning",
          "clases classes", "distribución distribució distribution",
          "desigual desigualdad desigualtat inequality", "viajante viatjant salesman",
          "algoritmo algorisme algorithm", "coste cost", "independentment independently",
          "descubrió descobrir discovered", "autores autors authors",
          "competencias competències", "estética estètica", "años anys years",
          "cine cinema", "superior higher", "lógico lògic logical", "dialéctico dialèctic",
          "retórico retòric", "procedimientos procediments", "seguridad seguretat safety safe",
          "prototipo prototip prototype", "verificador verifier", "ubicacions locations")
_LEXICON = {word: group.split()[0] for group in _TERMS for word in group.split()}


def anchors(text: str) -> set[str]:
    return {_LEXICON.get(w, w) for w in re.findall(r"[^\W\d_]{4,}", search_text(text).casefold())}


def ranked_spans(line: str, quotes: Sequence[str]) -> list[int]:
    tokens = anchors(line)
    return sorted(range(len(quotes)), key=lambda i: -len(tokens & anchors(quotes[i])))
