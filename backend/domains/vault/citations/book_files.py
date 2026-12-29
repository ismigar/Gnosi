"""Use the Recursos files field's pattern for imported editions."""
from __future__ import annotations

import hashlib
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path

from backend.domains.vault.files.property_service import numbered_candidate
from backend.utils.safe_io import sanitize_vault_title


def book_authors(text: str) -> list[dict[str, str]]:
    """Catalogue entries use given-name first, or an inverted comma-separated name."""
    authors = []
    for value in re.split(r"[;&]", text):
        if not value.strip():
            continue
        family, comma, given = value.partition(",")
        parts = family.split()
        if not comma and len(parts) > 1:
            given = parts.pop(0)
        if parts:
            authors.append({"nom": given.strip(), "cognom1": parts[0], "cognom2": " ".join(parts[1:])})
    return authors


def book_stem(pattern: str, data: Mapping[str, object], fallback: str) -> str:
    fields = {k.casefold(): v for k, v in data.items()}
    for key in ("autoria", "authors", "autoría"):
        if fields.get(key):
            fields["autoria"] = fields[key]
            break

    def expand(match: re.Match[str]) -> str:
        token = match[1].strip().casefold()
        field, _, accessor = token.partition(".")
        value = fields.get(token, fields.get(field) if accessor else None)
        if isinstance(value, str) and accessor:
            value = book_authors(value)
        if not isinstance(value, list):
            return str(value or "")
        result = []
        for author in value:
            if isinstance(author, dict):
                names = {"cognom": ("cognom1", "cognom2"), "cognoms": ("cognom1", "cognom2"),
                         "": ("nom", "cognom1", "cognom2")}.get(accessor, (accessor,))
                result.append(" ".join(str(author[k]) for k in names if author.get(k)))
            else:
                result.append(str(author))
        return ", ".join(filter(None, result))

    name = re.sub(r"\{([^{}]+)\}", expand, pattern)
    name = re.sub(r"\s*-\s*-\s*", " - ", name).strip(" \t-–—_")
    # These filenames are also used as unescaped reader paths.
    name = re.sub(r"[#?%]", " ", name or fallback)
    safe = sanitize_vault_title(" ".join(name.split()), fallback="book", max_len=200)
    return safe.encode()[:232].decode("utf-8", "ignore").rstrip(" .")


def store_book(folder: Path, stem: str, extension: str, payload: bytes) -> Path:
    """Never overwrite a different edition. An interrupted registration can reuse verified bytes."""
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(1, 1001):
        target = numbered_candidate(folder, stem, extension, index)
        try:
            stream = target.open("xb")
        except FileExistsError:
            info = target.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_size == len(payload):
                with os.fdopen(os.open(target, os.O_RDONLY | os.O_NOFOLLOW), "rb") as saved:
                    if hashlib.file_digest(saved, "sha256").digest() == hashlib.sha256(payload).digest():
                        return target
            continue
        with stream:
            stream.write(payload)
        return target
    raise FileExistsError("Too many conflicting edition names")
