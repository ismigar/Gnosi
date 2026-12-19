"""Read-only integrity evidence from the owned, stopped test application."""
import json
import sqlite3
import sys
from pathlib import Path


def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    evidence = Path(sys.argv[2])
    if not (root / "data").is_dir():
        raise RuntimeError("Missing isolated Gnosi data")
    checked = []
    for location in (root / "data", root / "library", root / "profile"):
        if not location.is_dir():
            raise RuntimeError(f"Missing fixture location: {location.name}")
        for path in location.rglob("*"):
            if not path.is_file() or path.suffix not in {".db", ".sqlite", ".sqlite3"}:
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise RuntimeError("Unexpected SQLite symlink")
            with path.open("rb") as stream:
                if stream.read(16) != b"SQLite format 3\x00":
                    continue
            with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
                if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise RuntimeError(f"SQLite integrity failure: {path.name}")
            checked.append(str(path.relative_to(root)))
    if not checked or not any(name.startswith("data") for name in checked):
        raise RuntimeError("No isolated application SQLite stores were verified")
    with evidence.open("x", encoding="utf-8") as file:
        json.dump({"sqlite_integrity_ok": sorted(checked)}, file, indent=2)


if __name__ == "__main__":
    main()
