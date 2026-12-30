"""Offline, additive migration. Run from repo root with python -m scripts.centralize_apple_books."""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import yaml

from backend.domains.vault.citations.book_files import book_stem
from backend.domains.vault.files.property_service import numbered_candidate
from backend.domains.vault.citations.apple_books import MAX_BYTES, MAX_FILES, ROOT, inspect_book


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package(path: Path) -> str:
    """Compare uncompressed members, independent of ZIP order and timestamps."""
    result = hashlib.sha256()
    with zipfile.ZipFile(path) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if len(members) > MAX_FILES or sum(item.file_size for item in members) > MAX_BYTES:
            return ""
        for member in sorted(members, key=lambda item: (item.filename != "mimetype", item.filename)):
            result.update(member.filename.encode() + b"\0" + hashlib.sha256(archive.read(member)).digest())
    return result.hexdigest()


def asset(path: Path) -> str:
    tag = subprocess.run(["/usr/bin/xattr", "-p", "com.apple.iBooks.assetID#S", str(path)],
                         capture_output=True, check=True)
    return tag.stdout.decode().strip().strip("\x00")


def migrate(page: Path, library: Path, backup: Path | None, table: str) -> str:
    raw = page.read_bytes()
    if not raw.startswith(b"---\n") or b"apple_books_source:" not in raw:
        return "other"
    meta = yaml.safe_load(raw.split(b"---\n", 2)[1])
    name = meta.get("apple_books_source", "")
    if meta.get("table_id") != table or not name or Path(name).name != name:
        return "other"
    source = ROOT / name
    suffix = source.suffix.lower()
    if suffix not in {".pdf", ".epub"} or source.is_symlink() or not source.exists():
        return "reference"
    if not (key := (meta.get("apple_books_reading") or {}).get("asset")) or asset(source) != key:
        return "unverified"
    book = inspect_book("", source, copy=True, download=True)
    if not book.content or asset(source) != key:
        return "unavailable"
    sha = hashlib.sha256(book.content).hexdigest()
    registry = library.parent / "BD/vault_db_registry.json"
    pattern = ""
    if registry.exists():
        tables = json.loads(registry.read_bytes())["tables"]
        props = next(t["properties"] for t in tables if t["id"] == table)
        field: dict[str, object] = next((p for p in props if p.get("name") == "Arxiu/s"), {})
        config = field.get("config")
        pattern = str(field.get("name_pattern") or (config.get("name_pattern") if isinstance(config, dict) else "") or "")
    stem = book_stem(pattern, {"Title": book.title, "Authors": book.author, "Any": book.year, **meta}, book.title)
    target = library / (stem + suffix)
    index = 1
    while target.exists() or target.is_symlink():
        index += 1
        target = numbered_candidate(library, stem, suffix, index)
    for path in library.iterdir():
        if path.suffix.lower() != suffix or path.is_symlink() or not path.is_file():
            continue
        if path.stat().st_size == len(book.content) and digest(path) == sha:
            target = path
            break
        if suffix == ".epub" and source.is_dir() and package(path) == book.digest:
            target, sha = path, digest(path)
            break
    url = "/api/vault/library/" + target.name
    if "apple_books_library" in meta or "apple_books_library_sha256" in meta:
        if meta.get("apple_books_library") == url and meta.get("apple_books_library_sha256") == sha and target.is_file() and not target.is_symlink() and digest(target) == sha:
            return "verified"
        return "conflict"
    additions = {"apple_books_library": url, "apple_books_library_sha256": sha}
    if "Arxiu/s" not in meta:
        additions["Arxiu/s"] = url
    prefix = "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in additions.items())
    updated = raw[:4] + prefix.encode() + raw[4:]
    assert yaml.safe_load(updated.split(b"---\n", 2)[1]) == {**meta, **additions}
    action = "reuse" if target.exists() else "copy"
    if backup:
        with (backup / page.name).open("xb") as saved:
            saved.write(raw)
        if action == "copy":
            with tempfile.NamedTemporaryFile(dir=library) as tmp:
                tmp.write(book.content)
                tmp.flush()
                os.fsync(tmp.fileno())
                os.link(tmp.name, target)
        if target.is_symlink() or digest(target) != sha:
            raise ValueError("Attachment changed")
        with tempfile.NamedTemporaryFile(dir=page.parent, delete=False) as tmp:
            tmp.write(updated)
            tmp.flush()
            os.fsync(tmp.fileno())
        pending = Path(tmp.name)
        try:
            if page.is_symlink() or page.read_bytes() != raw:
                raise ValueError("Resource changed")
            pending.replace(page)
        finally:
            pending.unlink(missing_ok=True)
    return action


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path)
    parser.add_argument("table")
    parser.add_argument("--apply-with-backup", type=Path)
    args = parser.parse_args()
    root = args.vault.resolve(strict=True)
    folder, library = root / "BD/Recursos", root / "Library"
    for directory in (folder, library):
        if directory.resolve(strict=True) != directory:
            raise ValueError("Indirect target")
    if args.apply_with_backup:
        args.apply_with_backup.mkdir(mode=0o700)
    totals: Counter[str] = Counter()
    for page in folder.glob("*.md"):
        if not page.is_symlink() and page.is_file():
            totals[migrate(page, library, args.apply_with_backup, args.table)] += 1
    print(totals)
