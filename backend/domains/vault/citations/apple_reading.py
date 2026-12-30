"""One-way Apple Books reading snapshots on macOS, with explicit asset binding."""
from __future__ import annotations

import hashlib
import math
import re
import sqlite3
import subprocess
import unicodedata
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel

from backend.domains.vault.citations import apple_books as books

DOCUMENTS = Path.home() / "Library/Containers/com.apple.iBooksX/Data/Documents"
ASSET = re.compile(r"[A-Za-z0-9._:-]{1,256}")
MAX_ANNOTATIONS = 5000
MAX_TEXT = 2_000_000


class ReadingUnavailable(Exception):
    """Do not replace saved data when the local source cannot be read."""


class Annotation(BaseModel):
    key: str
    quote: str
    note: str
    location: str


class ReadingSnapshot(BaseModel):
    asset: str
    progress: float | None
    finished: bool | None
    annotations: list[Annotation] | None


class ReadingRequest(BaseModel):
    table_id: str
    page_id: str
    action: Literal["preview", "open"]


class ReadingResponse(BaseModel):
    status: Literal["ready", "opened", "unavailable", "unmatched", "changed", "open_failed"]
    snapshot: ReadingSnapshot | None


@dataclass(frozen=True)
class Asset:
    key: str
    name: str
    epub_id: str
    title: str
    author: str
    store: str
    progress: float | None
    finished: bool | None


def _database(folder: str) -> Path:
    root = DOCUMENTS / folder
    if root.resolve(strict=True) != root:
        raise ReadingUnavailable
    candidates = [p for p in root.iterdir() if p.name.startswith(folder)
                  and p.suffix == ".sqlite" and not p.is_symlink() and p.is_file()]
    if not candidates:
        raise ReadingUnavailable
    # Core Data can leave older stores behind after migration. Never combine stores.
    def modified(p: Path) -> int:
        wal = Path(str(p) + "-wal")
        return max(p.stat().st_mtime_ns, wal.stat().st_mtime_ns if wal.is_file() else 0)
    return max(candidates, key=modified)


def _rows(folder: str, table: str, required: tuple[str, ...], optional: tuple[str, ...],
          asset: str = "") -> list[sqlite3.Row]:
    try:
        path = _database(folder)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            columns = {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
            if not set(required).issubset(columns):
                raise ReadingUnavailable
            fields = list(required) + [key if key in columns else f"NULL AS {key}" for key in optional]
            query = f"SELECT {','.join(fields)} FROM {table}"
            if asset:
                query += " WHERE ZANNOTATIONASSETID = ?"
                for deleted in ("ZANNOTATIONDELETED", "ZDELETED", "ZANNOTATIONISDELETED"):
                    if deleted in columns:
                        query += f" AND COALESCE({deleted},0)=0"
                query += " ORDER BY ZANNOTATIONCREATIONDATE, Z_PK LIMIT ?"
                return db.execute(query, (asset, MAX_ANNOTATIONS + 1)).fetchall()
            return db.execute(query).fetchall()
    except (OSError, sqlite3.Error, UnicodeError) as error:
        raise ReadingUnavailable from error


def _text(value: object) -> str:
    return str(value).strip() if isinstance(value, (str, int)) else ""


def _filename(value: str) -> str:
    if value.startswith("file:"):
        value = unquote(urlsplit(value).path)
    path = Path(value)
    if path.is_absolute() and path.parent != books.ROOT:
        return ""
    return unicodedata.normalize("NFC", path.name)


def catalog() -> list[Asset]:
    rows = _rows("BKLibrary", "ZBKLIBRARYASSET", ("ZASSETID", "ZTITLE"),
                 ("ZPATH", "ZEPUBID", "ZAUTHOR", "ZSTOREID", "ZREADINGPROGRESS",
                  "ZISFINISHED", "ZCONTENTTYPE", "ZISSAMPLE", "ZISDELETED", "ZISHIDDEN", "ZISEPHEMERAL"))
    assets = []
    for row in rows:
        key = _text(row["ZASSETID"])
        if (not ASSET.fullmatch(key) or row["ZISSAMPLE"] or row["ZISDELETED"]
                or row["ZISHIDDEN"] or row["ZISEPHEMERAL"] or row["ZCONTENTTYPE"] not in (None, 1, 3)):
            continue
        value = row["ZREADINGPROGRESS"]
        progress = float(value) if isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 1 else None
        finished = bool(row["ZISFINISHED"]) if row["ZISFINISHED"] in (0, 1) else None
        store = _text(row["ZSTOREID"]) or key
        assets.append(Asset(key, _filename(_text(row["ZPATH"])), _text(row["ZEPUBID"]),
                            _text(row["ZTITLE"]), _text(row["ZAUTHOR"]),
                            store if re.fullmatch(r"[1-9][0-9]{0,19}", store) else "", progress, finished))
    return assets


def store_books(paths: dict[str, Path]) -> dict[str, Asset]:
    local = {unicodedata.normalize("NFC", p.name) for p in paths.values()}
    assets = catalog()
    keys = Counter(a.key for a in assets)
    stores = Counter(a.store for a in assets)
    return {"store-" + hashlib.sha256(asset.key.encode()).hexdigest(): asset
            for asset in assets if asset.store and asset.title and asset.name not in local
            and keys[asset.key] == 1 and stores[asset.store] == 1}


def _read_annotations(asset: str) -> list[Annotation]:
    rows = _rows("AEAnnotation", "ZAEANNOTATION",
                 ("Z_PK", "ZANNOTATIONASSETID", "ZANNOTATIONSELECTEDTEXT", "ZANNOTATIONNOTE"),
                 ("ZANNOTATIONUUID", "ZANNOTATIONLOCATION", "ZANNOTATIONCREATIONDATE"), asset)
    if len(rows) > MAX_ANNOTATIONS:
        raise ReadingUnavailable
    items: dict[str, Annotation] = {}
    total = 0
    for row in rows:
        quote = _text(row["ZANNOTATIONSELECTEDTEXT"])
        note = _text(row["ZANNOTATIONNOTE"])
        if not (quote or note):
            continue
        location = _text(row["ZANNOTATIONLOCATION"])
        total += len(location) + len(quote) + len(note)
        if total > MAX_TEXT:
            raise ReadingUnavailable
        key = _text(row["ZANNOTATIONUUID"]) or _text(row["Z_PK"])
        items[key] = Annotation(key=key, quote=quote, note=note, location=location)
    return list(items.values())


def _pinned(data: dict[str, object]) -> str:
    saved = data.get("apple_books_reading")
    return _text(data.get("apple_books_asset")) or (_text(saved.get("asset")) if isinstance(saved, dict) else "")


def _match(data: dict[str, object], assets: list[Asset]) -> Asset | None:
    pinned = _pinned(data)
    if pinned:
        matches = [a for a in assets if a.key == pinned]
    else:
        name = unicodedata.normalize("NFC", _text(data.get("apple_books_source")))
        identifier = _text(data.get("apple_books_identifier"))
        matches = [a for a in assets if (a.name and a.name == name) or (a.epub_id and a.epub_id == identifier)]
        if any(a.epub_id and identifier and a.epub_id != identifier for a in matches):
            return None
    if len(matches) != 1 or sum(a.key == matches[0].key for a in assets) != 1:
        return None
    return matches[0]


def _launch(target: str) -> ReadingResponse:
    try:
        subprocess.run(["/usr/bin/open", "-b", "com.apple.iBooksX", target], check=True,
                       capture_output=True, timeout=10)
        return ReadingResponse(status="opened", snapshot=None)
    except (OSError, subprocess.SubprocessError):
        return ReadingResponse(status="open_failed", snapshot=None)


def read(data: dict[str, object], action: str) -> ReadingResponse:
    name = _text(data.get("apple_books_source"))
    path = None
    try:
        if not data.get("apple_books_asset"):
            path = next((p for p in books.inventory().values() if p.name == name), None)
            if path is not None:
                verified = False
                if data.get("apple_books_digest"):
                    current = books.inspect_book("", path)
                    if current.status != "cloud" and current.digest != data["apple_books_digest"]:
                        return ReadingResponse(status="changed", snapshot=None)
                    verified = current.status != "cloud"
                if action == "open" and (verified or not _pinned(data)):
                    return _launch(str(path))
    except (OSError, ValueError):
        pass
    try:
        assets = catalog()
        asset = _match(data, assets)
    except ReadingUnavailable:
        return ReadingResponse(status="unavailable", snapshot=None)
    if not asset:
        return ReadingResponse(status="unmatched", snapshot=None)
    if action == "open":
        # A filename can be reused after a download disappears. Require the
        # library to bind that exact path uniquely to the saved asset.
        if path is not None:
            owners = [a.key for a in assets if a.name == unicodedata.normalize("NFC", path.name)]
            if owners == [asset.key]:
                return _launch(str(path))
        if asset.store and sum(a.store == asset.store for a in assets) == 1:
            return _launch(f"ibooks://assetid/{asset.store}")
        return ReadingResponse(status="open_failed", snapshot=None)
    try:
        notes = _read_annotations(asset.key)
    except ReadingUnavailable:
        notes = None
    if notes is None and asset.progress is None and asset.finished is None:
        return ReadingResponse(status="unavailable", snapshot=None)
    return ReadingResponse(status="ready", snapshot=ReadingSnapshot(
        asset=asset.key, progress=asset.progress, finished=asset.finished, annotations=notes))
