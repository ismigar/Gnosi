"""Offline contrast of frozen source excerpts against all final notes in each reading."""
from collections import defaultdict
from pathlib import Path
import re
import unicodedata

from backend.domains.llm_wiki.claim_alignment import terms
from coverage316 import FREEZES, fingerprint, read, replay
from pilot316bis import spans

FINDINGS = "485cd9f9aba6e470b73aaf9be7cc13ac9b1cbecdc23d5f5dbef076cee2fe3702"


def tokens(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return set(re.findall(r"[^\W_]+", text))


def contrast(target, quote, segments, notes):
    """Retrieve literal evidence only. Lexical differences are review leads."""
    if not quote.strip() or not target.strip():
        raise ValueError("Empty evidence")
    hits = []
    for pos, segment in enumerate(segments, 1):
        start = segment.find(quote)
        while start >= 0:
            end = start + len(quote)
            hits.append(dict(segment=pos, start=start, end=end,
                             context=segment[max(0, start-250):end+250]))
            start = segment.find(quote, end)
    if not hits:
        raise ValueError("Quote absent from original")
    lines = [(i, s) for i, body in enumerate(notes, 1) for s in spans(body)]
    words = tokens(target)
    common = words & tokens(quote)
    signatures = {w for w in common if len(w) >= 6 or w.isdecimal()}
    unseen = signatures - tokens(" ".join(notes))
    def rank(line):
        overlap = words & tokens(line[1])
        return (len(overlap & signatures), len(overlap & tokens(" ".join(terms(target)))))
    best = max(lines, key=rank)
    return dict(hits=hits, quote=quote, target=target, absent_tokens=sorted(unseen),
                literal=[i for i, body in enumerate(notes, 1) if target in body],
                quote_notes=[i for i, body in enumerate(notes, 1) if quote in body],
                closest=best if any(rank(best)) else None)


def editions(root):
    checked = {}
    for folder, digest in FREEZES.items():
        base = root / folder
        manifest = read(base / "freeze.json")
        if fingerprint(manifest) != digest:
            raise ValueError("Changed replay")
        for key, expected in manifest.get("results", manifest).items():
            data = read(base / (key + ".json"))
            if key in checked or fingerprint(data) != expected:
                raise ValueError("Changed edition")
            checked[key] = data
    return checked


def originals(root):
    inputs = {k: v for stage in ("2-ter", "4", "5", "6", "7")
              for k, v in read(Path(f"Etapa-3.{stage}/inputs.json")).items()}
    for key, data in editions(root).items():
        digest = data["edition"]["origin_hash"]
        origin = read(Path(inputs[key]["origin"]))
        if fingerprint(origin) != digest:
            origin = read(Path("Etapa-3.15/Sources") / (digest + ".json"))
        if fingerprint(origin) != digest:
            raise ValueError("Changed source")
        yield key, data, origin, Path(inputs[key]["pdf"])


def run(root, paid):
    findings, reports, states = replay(paid)
    if fingerprint(findings) != FINDINGS:
        raise ValueError("Changed review")
    groups = defaultdict(list)
    for row in findings:
        groups[row["reading"], row["idea"]].append(row)
    result = []
    for key, data, origin, _ in originals(root):
        notes = [n["body_md"] for n in data["checks"]["notes"]]
        segments = [s["text"] for s in origin["segments"]]
        for (reading, uid), group in groups.items():
            state = states[reading, uid]
            if reading != key or state not in {"missing", "partial", "contradiction"}:
                continue
            row = next(r for r in group if r["verdict"] == state)
            detail = contrast(row["text"], row["source"]["quote"], segments, notes)
            result.append(dict(reading=key, idea=uid, verdict=state,
                               candidates=[r["pos"] + 1 for r in group], anchor=row["anchor"],
                               reason=row["coverage"]["reason"], **detail))
    if len(result) != 209 or len({(r["reading"], r["idea"]) for r in result}) != len(result):
        raise ValueError("Incomplete contrast")
    return result


def page_text(path, page):
    """Read the PDF text layer or perform a local OCR pass on a scanned page."""
    from pypdf import PdfReader

    text = PdfReader(path).pages[page - 1].extract_text()
    if text.strip():
        return "PDF", text
    from contextlib import closing
    from io import BytesIO
    import subprocess
    import pypdfium2

    with closing(pypdfium2.PdfDocument(path)) as pdf, closing(pdf[page-1]) as sheet:
        with closing(sheet.render(scale=2)) as bitmap, closing(bitmap.to_pil()) as image:
            buffer = BytesIO()
            image.save(buffer, format="PNG")
            return "OCR", subprocess.check_output(
                ["tesseract", "stdin", "stdout", "-l", "eng"], input=buffer.getvalue(), timeout=60
            ).decode()


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if c.isalnum())


def verify_pages(root, records):
    from hashlib import sha256

    cache = {}
    verified = []
    for key, data, origin, pdf in originals(root):
        if sha256(pdf.read_bytes()).hexdigest() != data["edition"]["pdf_sha256"]:
            raise ValueError("Changed PDF")
        for record in records:
            if record["reading"] != key:
                continue
            hit, = record["hits"]
            segment = origin["segments"][hit["segment"]-1]
            page = segment["locator"]["page"]
            if type(page) is not int or page < 1:
                raise ValueError("Invalid page")
            if (pdf, page) not in cache:
                cache[pdf, page] = page_text(pdf, page)
            method, text = cache[pdf, page]
            quote = normalized(record["quote"])
            if not quote or quote not in normalized(text):
                raise ValueError(f"Unverified quote on {key} page {page}")
            verified.append(dict(record, page=page, method=method))
    if len(verified) != len(records):
        raise ValueError("Unknown reading")
    return verified
