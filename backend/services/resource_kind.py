"""Conservative document classification for new bibliographic records."""
from __future__ import annotations

import re
from collections.abc import Mapping

from backend.services.csl_type_resolver import resolve_zotero_type

_LABELS = (
    ("thesis", r"doctoral thesis|ph\.?d\.? thesis|doctoral dissertation|tesi doctoral|tesis doctoral|thèse de doctorat"),
    ("report", r"(?:(?:annual|technical|research|final|interim|progress|financial) report|report|informe|rapport|memòria anual|memoria anual)"),
    ("preprint", r"preprint"),
)


def resource_kind(metadata: Mapping[str, object], *, opening: str = "", default: str = "document") -> str:
    """Prefer specific provider types, then explicit front matter and identifiers."""
    raw = str(metadata.get("Item Type") or "").strip()
    if raw and resolve_zotero_type(raw) != "document":
        return raw
    if metadata.get("arXiv"):
        return "preprint"
    title = str(metadata.get("Title") or "")
    lines = (title, *opening[:1500].splitlines()[:12])
    for kind, pattern in _LABELS:
        if any(re.match(rf"^(?:{pattern})\b", line.strip().replace("_", " "), re.I) for line in lines):
            return kind
    if metadata.get("ISSN") and metadata.get("Llibre/Revista"):
        return "journalArticle"
    if metadata.get("ISBN") or re.search(r"\bISBN(?:-1[03])?\s*:?\s*[0-9][0-9 -]{8,}[0-9X]\b", opening, re.I):
        return "book"
    return raw or default
