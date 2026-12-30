"""Read the public iCloud Books folder. Never traverse aliases or private stores."""
from __future__ import annotations

import hashlib
import io
import os
import re
import stat
import unicodedata
import zipfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from PIL import Image, ImageOps

from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK
from backend.services.csl_type_resolver import resolve_zotero_type
from backend.services.resource_kind import resource_kind

ROOT = Path.home() / "Library/Mobile Documents/iCloud~com~apple~iBooks/Documents"
DATALESS = 0x40000000
MAX_BYTES = 150 * 1024 * 1024
MAX_XML = 2 * 1024 * 1024
MAX_FILES = 5000


@dataclass
class Book:
    source: str
    name: str
    title: str
    status: str
    author: str = ""
    isbn: str = ""
    publisher: str = ""
    language: str = ""
    year: str = ""
    identifier: str = ""
    digest: str = ""
    cover: bytes | None = None
    content: bytes | None = None
    item_type: str = "book"

    @property
    def kind(self) -> str:
        return Path(self.name).suffix[1:].lower()


def inventory() -> dict[str, Path]:
    if ROOT.resolve(strict=True) != ROOT:
        raise ValueError("Unexpected library location")
    result = {}
    for path in ROOT.iterdir():
        if path.name.startswith(".") or path.suffix.lower() not in {".pdf", ".epub"}:
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if not (stat.S_ISDIR(info.st_mode) and path.suffix.lower() == ".epub"
                or stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
            continue
        identity = f"{path.name}|{info.st_ino}|{info.st_mtime_ns}"
        result[hashlib.sha256(os.fsencode(identity)).hexdigest()] = path
    return result


class CloudOnly(Exception):
    pass


def _check(info: os.stat_result, download: bool) -> None:
    if getattr(info, "st_flags", 0) & DATALESS and not download:
        raise CloudOnly


def _read(path: Path, limit: int, download: bool) -> bytes:
    info = path.lstat()
    _check(info, download)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size > limit or path.resolve(strict=True) != path):
        raise ValueError("Invalid book member")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("Book changed")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Book too large")
    return data


def _members(folder: Path, download: bool, depth: int = 0) -> dict[str, Path]:
    result: dict[str, Path] = {}
    if depth > 16:
        raise ValueError("Nested book")
    for item in folder.iterdir():
        if item.name.startswith(".") or item.name in {"iTunesMetadata.plist", "iTunesArtwork"}:
            continue
        info = item.lstat()
        _check(info, download)
        if stat.S_ISDIR(info.st_mode):
            for key, path in _members(item, download, depth + 1).items():
                result[f"{item.name}/{key}"] = path
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            result[item.name] = item
        else:
            raise ValueError("Unsafe member")
        if len(result) > MAX_FILES:
            raise ValueError("Too many members")
    return result


def _xml(data: bytes) -> ET.Element:
    if len(data) > MAX_XML or b"<!ENTITY" in data.upper():
        raise ValueError("Invalid XML")
    return ET.fromstring(data)


def _thumbnail(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > 24000000:
            raise ValueError("Oversized cover")
        image.thumbnail((600, 900))
        out = io.BytesIO()
        ImageOps.exif_transpose(image).convert("RGB").save(out, "JPEG", quality=86)
        return out.getvalue()


def _metadata(book: Book, opf: ET.Element) -> None:
    def values(field: str) -> list[str]:
        return [" ".join(n.text.split())[:512] for n in opf.findall(f".//{{*}}metadata/{{*}}{field}")
                if n.text and n.text.strip()]

    book.title = next(iter(values("title")), book.title)
    types = values("type")
    declared = next((kind for value in types if (kind := resolve_zotero_type(value)) and kind != "document"), None)
    book.item_type = declared or resource_kind({"Title": book.title}, opening="\n".join(types), default="book")
    book.author = "; ".join(values("creator"))[:1024]
    book.publisher = next(iter(values("publisher")), "")
    book.language = next(iter(values("language")), "")
    date = next(iter(values("date")), "")
    book.year = date[:4] if re.match(r"^\d{4}", date) else ""
    book.identifier = next(iter(values("identifier")), "")
    for value in values("identifier"):
        number = re.sub(r"[-\s]", "", value).upper().removeprefix("URN:").removeprefix("ISBN:")
        if re.fullmatch(r"97[89]\d{10}|\d{9}[\dX]", number):
            book.isbn = number
            break


def _epub(book: Book, path: Path, copy: bool, cover: bool, download: bool) -> None:
    members = _members(path, download) if path.is_dir() else {}
    raw = b"" if members else _read(path, MAX_BYTES, download)
    _parse_epub(book, raw, members, copy, cover, download)


def uploaded_epub(name: str, raw: bytes) -> Book:
    book = Book("", name, Path(name).stem, "local")
    _parse_epub(book, raw, {}, False, False, False)
    return book


def _epub_cover(book: Book, opf: ET.Element, location: str, read: Callable[[str, int], bytes]) -> None:
    ids = {m.get("content") for m in opf.findall(".//{*}meta") if m.get("name") == "cover"}
    for item in opf.findall(".//{*}manifest/{*}item"):
        href = unquote(item.get("href", ""))
        if item.get("media-type", "").startswith("image/") and (
            item.get("id", "") in ids or "cover-image" in item.get("properties", "")
            or "cover" in href.lower() or "cover" in item.get("id", "").lower()
        ):
            try:
                book.cover = _thumbnail(read(os.path.normpath(str(Path(location).parent / href)), 12582912))
                break
            except (KeyError, OSError, ValueError, Image.DecompressionBombError):
                continue


def _package_folder(book: Book, names: set[str], read: Callable[[str, int], bytes], copy: bool) -> None:
    digest = hashlib.sha256()
    remaining = MAX_BYTES
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        for name in ["mimetype", *sorted(names - {"mimetype"})]:
            member = read(name, remaining)
            remaining -= len(member)
            digest.update(name.encode() + b"\0" + hashlib.sha256(member).digest())
            if copy:
                # A stable timestamp makes the package byte-identical across retries.
                out.writestr(zipfile.ZipInfo(name), member)
    book.digest = digest.hexdigest()
    if copy:
        book.content = buffer.getvalue()


def _parse_epub(book: Book, raw: bytes, members: dict[str, Path], copy: bool, cover: bool, download: bool) -> None:
    archive = None
    if not members:
        if len(raw) > MAX_BYTES:
            raise ValueError("Oversized EPUB")
        book.digest = hashlib.sha256(raw).hexdigest()
        archive = zipfile.ZipFile(io.BytesIO(raw))
        if (len(archive.infolist()) > MAX_FILES or sum(i.file_size for i in archive.infolist()) > MAX_BYTES
                or any(".." in Path(n).parts or n.startswith("/") or "\\" in n for n in archive.namelist())):
            raise ValueError("Invalid archive")
    names = set(archive.namelist() if archive else members)

    def read(name: str, limit: int = MAX_XML) -> bytes:
        if archive:
            if archive.getinfo(name).file_size > limit:
                raise ValueError("Oversized member")
            return archive.read(name)
        return _read(members[name], limit, download)

    package = _xml(read("META-INF/container.xml")).find(".//{*}rootfile")
    if package is None:
        raise ValueError("No package")
    location = package.attrib["full-path"]
    opf = _xml(read(location))
    _metadata(book, opf)
    if "META-INF/encryption.xml" in names:
        refs = _xml(read("META-INF/encryption.xml")).findall(".//{*}CipherReference")
        if not refs or any(Path(r.get("URI", "")).suffix.lower() not in {".ttf", ".otf", ".woff", ".woff2"} for r in refs):
            book.status = "protected"
            return
    if cover:
        _epub_cover(book, opf, location, read)
    if read("mimetype").strip() != b"application/epub+zip":
        raise ValueError("Invalid EPUB")
    if archive:
        if copy:
            book.content = raw
        return
    _package_folder(book, names, read, copy)


def _pdf(book: Book, data: bytes, copy: bool, cover: bool) -> None:
    import pypdfium2 as pdfium  # type: ignore[import-untyped]  # Third-party library lacks py.typed.
    from pypdf import PdfReader

    book.digest = hashlib.sha256(data).hexdigest()
    if not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            book.status = "protected"
            return
        info = reader.metadata
        if info:
            book.title = " ".join(str(info.title or "").split())[:512] or book.title
            book.author = " ".join(str(info.author or "").split())[:512]
            year = re.search(r"\d{4}", str(info.creation_date_raw or ""))
            book.year = year.group() if year else ""
        try:
            opening = reader.pages[0].extract_text() or ""
        except Exception:
            opening = ""
        book.item_type = resource_kind({"Title": book.title}, opening=opening)
    except Exception as exc:
        raise ValueError("Cannot read PDF") from exc
    if copy:
        book.content = data
    if cover:
        try:
            with PDFIUM_LOCK, closing(pdfium.PdfDocument(data)) as doc, closing(doc[0]) as page:
                scale = min(600 / page.get_width(), 900 / page.get_height(), 2.0)
                with closing(page.render(scale=scale)) as bitmap, bitmap.to_pil() as image:
                    thumbnail = io.BytesIO()
                    image.convert("RGB").save(thumbnail, "JPEG", quality=86)
                    book.cover = thumbnail.getvalue()
        except Exception:
            # An optional thumbnail must not prevent a readable document import.
            book.cover = None


def inspect_book(source: str, path: Path, *, copy: bool = False, cover: bool = False,
                 download: bool = False) -> Book:
    book = Book(source, path.name, unicodedata.normalize("NFC", path.stem), "local")
    if book.kind == "pdf":
        book.item_type = resource_kind({"Title": book.title})
    try:
        _check(path.lstat(), download)
        if book.kind == "epub":
            _epub(book, path, copy, cover, download)
        else:
            _pdf(book, _read(path, MAX_BYTES, download), copy, cover)
    except CloudOnly:
        book.status = "cloud"
    except Exception:
        # A malformed book, unknown XML codec or broken archive only affects its own row.
        book.content = None
        book.cover = None
        book.status = "unavailable"
    return book
