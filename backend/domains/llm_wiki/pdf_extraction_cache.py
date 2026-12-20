"""Reuse complete PDF extraction by exact file bytes, including its OCR result."""
from __future__ import annotations

import hashlib
import json
import shutil
import os
from collections.abc import Callable
from pathlib import Path

from filelock import FileLock

from backend.utils.safe_io import safe_write_json

EXTRACTION_VERSION = 7


def ocr_profile() -> str:
    """Bind the engine installation and the effective language selection, not the callback."""
    from backend.domains.llm_wiki.documents import ocr_languages

    binary = shutil.which("tesseract")
    if not binary:
        return "disabled"
    try:
        version = Path(binary).stat()
    except OSError:
        return "missing"
    identity = [str(Path(binary).resolve()), version.st_size, version.st_mtime_ns, version.st_ino,
                os.getenv("TESSDATA_PREFIX"), ocr_languages(binary)]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()



def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cache_path(root: Path, path: Path, digest: str) -> Path:
    scope = hashlib.sha256(str(path.resolve()).encode()).hexdigest()[:24]
    return root / scope / f"v{EXTRACTION_VERSION}-{digest}-{ocr_profile()}.json"


def payload(digest: str, segments: list[dict[str, object]]) -> dict[str, object]:
    encoded = json.dumps(segments, ensure_ascii=False, sort_keys=True).encode()
    return {"version": EXTRACTION_VERSION, "source_sha256": digest, "complete": True,
            "segments": segments, "segments_sha256": hashlib.sha256(encoded).hexdigest()}


def _read(path: Path, digest: str) -> list[dict[str, object]] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        segments = data["segments"]
        if (not isinstance(segments, list) or not segments or not all(
                isinstance(s, dict) and isinstance(s.get("text"), str) and isinstance(s.get("locator"), dict)
                for s in segments)):
            return None
        expected = payload(digest, segments)
        return segments if all(data.get(key) == value for key, value in expected.items()) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def extract_cached_pdf(path: Path, root: Path,
                       extract: Callable[[], list[dict[str, object]]],
                       *, source_path: Path | None = None) -> list[dict[str, object]]:
    return extract_bound_pdf(path, root, extract, source_path=source_path)[0]


def extract_bound_pdf(path: Path, root: Path, extract: Callable[[], list[dict[str, object]]],
                      *, source_path: Path | None = None) -> tuple[list[dict[str, object]], str]:
    """Return both the extracted text and the byte digest checked under the cache lock."""
    digest = file_digest(path)
    target = cache_path(root, source_path or path, digest)
    target.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(target) + ".lock", timeout=240):
        segments = _read(target, digest)
        if segments is None:
            segments = extract()
            if not segments:
                return segments, digest
            if file_digest(path) != digest:
                raise RuntimeError("The PDF changed during extraction; retry after the file finishes saving")
            if cache_path(root, source_path or path, digest) == target:
                safe_write_json(target, payload(digest, segments), ensure_ascii=False)
        elif file_digest(path) != digest:
            raise RuntimeError("The PDF changed while loading its extracted text")
        return segments, digest


def cached_ocr(root: Path, source: Path, run: Callable[[Path], str]) -> Callable[[Path], str]:
    """Resume successful regions on an incomplete import, keyed by exact pixels and OCR profile."""
    scope = hashlib.sha256(str(source.resolve()).encode()).hexdigest()[:24]
    profile = ocr_profile()

    def recognize(image: Path) -> str:
        digest = file_digest(image)
        target = root / scope / "regions" / f"v{EXTRACTION_VERSION}-{digest}-{profile}.json"
        existing = _read(target, digest)
        if existing:
            return str(existing[0]["text"])
        text = run(image)
        if text.strip() and profile == ocr_profile():
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                safe_write_json(target, payload(digest, [{"text": text, "locator": {}}]), ensure_ascii=False)
            except OSError:
                pass
        return text

    return recognize
