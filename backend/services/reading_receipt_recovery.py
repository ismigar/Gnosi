"""Offline recovery for archived reading trials. No translation or provider calls."""
from contextlib import closing
from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
from pathlib import Path
import re

from backend.domains.llm_wiki.pdf_ocr_geometry import scan_page
from backend.services.reading_local_trial import Row, _spans


def align(old: list[Row], fresh: list[Row]) -> list[list[int]]:
    """Map old indices to overlapping new sentences, never use fuzzy text as a citation."""
    left, right = (" ".join(r["quote"] for r in rows) for rows in (old, fresh))
    matches = SequenceMatcher(None, left, right, autojunk=False)
    if matches.ratio() < .80:
        raise ValueError("OCR changed too much")
    offsets = []
    pos = 0
    for row in fresh:
        offsets.append((pos, pos + len(row["quote"])))
        pos = offsets[-1][1] + 1
    result = []
    start = 0
    for row in old:
        end = start + len(row["quote"])
        ranges = [(b + max(0, start-a), b + min(n, end-a)) for a, b, n in matches.get_matching_blocks()
                  if n >= 3 and a < end and start < a+n]
        if sum(y-x for x, y in ranges) < .6 * (end-start):
            raise ValueError("Unaligned source passage")
        indices = [i for i, (l, r) in enumerate(offsets)
                   if any(min(y, r)-max(x, l) >= 3 for x, y in ranges)]
        if not indices:
            raise ValueError("Missing OCR passage")
        result.append(indices)
        start = end + 1
    return result


def reconcile(origin: Row, pdf: Path, digest: str, answers: list[Row]) -> tuple[Row, list[Row]]:
    import pypdfium2 as pdfium  # type: ignore[import-untyped]  # PDFium ships no type stubs.

    if hashlib.sha256(pdf.read_bytes()).hexdigest() != digest:
        raise ValueError("Source PDF changed")
    source = deepcopy(origin)
    mapping: list[list[int]] = []
    count = 0
    with closing(pdfium.PdfDocument(str(pdf))) as document:
        for segment in source["segments"]:
            old = _spans(segment)
            with closing(document[segment["locator"]["page"] - 1]) as page:
                with closing(page.get_textpage()) as text:
                    if not text.get_text_bounded().strip():
                        scan = scan_page(page)
                        if scan.error:
                            raise ValueError(scan.error)
                        segment["text"] = " ".join(w.text for w in scan.words)
            fresh = _spans(segment)
            if old == fresh:
                indices = [[i] for i in range(len(old))]
            else:
                indices = align(old, fresh)
            mapping.extend([[count+i+1 for i in group] for group in indices])
            count += len(fresh)
    updated = deepcopy(answers)
    for answer in updated:
        for key in ("notes", "summary", "thesis"):
            for item in answer[key]:
                if not item["ids"] or any(type(i) is not int or not 1 <= i <= len(mapping) for i in item["ids"]):
                    raise ValueError("Invalid source index")
                item["ids"] = sorted({n for i in item["ids"] for n in mapping[i-1]})
    return source, updated


# Prefer the speaker's own words over a guessed translation or attribution.
_SPEECH = re.compile(r"\b[A-ZÀ-Þ][a-zà-ÿ]{2,} (?:señala|afirma|sostiene|explica|escribe|quien cita|argues|writes|claims|assenyala)\b")
_ASIDE = re.compile(r"\b[A-Z][a-z]+, (?:aged? )?(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve),")
_CORRECTION = re.compile(r"\b(?:o más bien|mejor dicho|en realidad|more precisely|or rather|més aviat|més precisament)\b", re.I)
_CONTRAST = re.compile(
    r"\b(?:si bien|mientras que|aunque|sin embargo|en cambio|por el contrario|a diferencia de|"
    r"although|but when|rather than|whereas|even though|tot i que|però quan|mentre que)\b", re.I)
_LIMIT = re.compile(r"\b(?:conforme|a medida que|a menos que|a condición de que|en principio|"
                    r"unless|provided that|in principle|en principi|sempre que)\b", re.I)
_NEGATION = re.compile(r"\b(?:no|ni|sin|nunca|not|never|doesn’t|cannot|sense|mai)\b", re.I)


def passages(text: str) -> list[str]:
    parts = re.split(r'(?<=[.!?])\s+(?=[A-ZÀ-Þ¿¡])|(?<=[.!?][”»])\s+(?=[A-ZÀ-Þ])|\s+\*{3,}\s+', text)
    result = []
    for i, line in enumerate(parts):
        if line.count("«") > line.count("»"):
            for extra in parts[i+1:i+5]:
                line += " " + extra
                if line.count("«") == line.count("»"):
                    break
        elif i+1 < len(parts) and (_ASIDE.search(line) or re.match(r"^(?:He|She|Ell[ao]?) (?:says|said|dice|diu)\b", parts[i+1])):
            line += " " + parts[i+1]
        if (line.count("«") == line.count("»") and line.count("“") == line.count("”")
                and re.search(r'[.!?][”»"]?$', line) and text.count(line) == 1 and 8 <= len(line.split()) <= 90):
            result.append(line)
    return result


def recover_context(edits: list[Row], origin: Row, answers: list[Row]) -> None:
    """Attach bounded verbatim context to existing notes, verified separately before use."""
    from backend.services.reading_receipt_trial import words

    for edit in edits:
        body = edit["body_md"]
        visible = words(body)
        for segment in origin["segments"]:
            page = segment["locator"]["page"]
            if page not in edit["pages"]:
                continue
            drafts = [n["body"] for a in answers for n in a["notes"] if n["page"] == page]
            missing = set().union(*(words(d) for d in drafts)) - visible
            options = []
            text = segment["text"]
            for line in passages(text):
                tokens = words(line)
                new = tokens - visible
                if len(new) < 2 or not tokens & (visible | missing):
                    continue
                speech = _SPEECH.search(line)
                aside = _ASIDE.search(line)
                if aside and aside[0].split(",")[0] not in body.split():
                    aside = None
                if not (speech or aside or _CORRECTION.search(line) or _LIMIT.search(line)
                        or (_CONTRAST.search(line) and _NEGATION.search(line))):
                    continue
                score = (4 * bool(re.search(r"\b(?:mientras que|whereas|mentre que|but when|si bien)\b", line, re.I))
                         + 6 * bool(speech) + 6 * bool(aside) + 5 * bool(_CORRECTION.search(line))
                         + 5 * bool(_LIMIT.search(line)) + 3 * bool(_CONTRAST.search(line))
                         + 2 * bool(_NEGATION.search(line)) + min(3, len(new & missing)))
                if score >= 5:
                    options.append((score, line))
            if options and not edit["attributions"]:
                _, best = max(options, key=lambda x: x[0])
                edit["attributions"].append(dict(page=page, quote=best))


def running_heads(origin: Row, pdf: Path) -> list[Row]:
    """Corroborate noisy repeated running heads on two distinct rendered pages."""
    import io
    import pypdfium2 as pdfium
    from backend.domains.llm_wiki.pdf_ocr_geometry import recognize

    heads = []
    for segment in origin["segments"]:
        heading = re.match(r"^(\d+) ([A-ZÀ-Þ]{3,} [A-ZÀ-Þ]{3,})\b", segment["text"])
        if heading:
            heads.append((segment["locator"]["page"], heading[1], heading[2]))
    if len(heads) < 2:
        return []
    verified = []
    with closing(pdfium.PdfDocument(str(pdf))) as document:
        for index, number, name in heads:
            with closing(document[index-1]) as page, closing(page.render(scale=3)) as bitmap, closing(bitmap.to_pil()) as image:
                with closing(image.crop((0, 0, image.width, int(image.height*.14)))) as top:
                    buf = io.BytesIO()
                    top.save(buf, format="PNG")
                    words = [w.text for w in recognize(buf.getvalue())]
            if not words or words[0] != number:
                continue
            title = " ".join(words[1:3])
            if (re.fullmatch(r"[A-ZÀ-Þ]{3,} [A-ZÀ-Þ]{3,}", title)
                    and title.split()[-1] == name.split()[-1] and SequenceMatcher(None, title, name).ratio() >= .8):
                verified.append(dict(page=index, text=title))
    return [h for h in verified if any(t["text"] == h["text"] and t["page"] != h["page"] for t in verified)]


def voice_transitions(edits: list[Row], origin: Row) -> None:
    """Keep the original before a change of speaker across a page break. Do not assign speech."""
    pages = {s["locator"]["page"]: s["text"] for s in origin["segments"]}
    for previous, edit in zip(edits, edits[1:]):
        p = max(previous["pages"])
        if p+1 != min(edit["pages"]) or edit["attributions"]:
            continue
        lead = re.split(r"(?<=[.!?])\s+", pages[p])[-1]
        if lead.endswith((".", "!", "?")) or not 8 <= len(lead.split()) <= 45:
            continue
        names = set(re.findall(r"(?<= )[A-ZÀ-Þ][a-zà-ÿ]{3,}\b", lead))
        if not any(n in previous["body_md"].split() for n in names):
            continue
        text = pages[p+1]
        change = re.search(r"(?<=[.!?] )[A-ZÀ-Þ][a-zà-ÿ]+ [A-ZÀ-Þ][a-zà-ÿ]+ ", text)
        if not change:
            continue
        # Drop incomplete opening lines and running heads, retaining only intact sentences.
        _, sep, part = text[:change.start()].strip().partition(". ")
        if (sep and 12 <= len(part.split()) <= 85 and text.count(part) == pages[p].count(lead) == 1
                and any(c["page"] == p and lead in c["quote"] for c in previous["citations"])):
            edit["attributions"].extend([dict(page=p, quote=lead, context="previous"),
                                         dict(page=p+1, quote=part, context="before transition")])
