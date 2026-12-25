"""The only generated content allowed in the resource's Markdown body."""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import re

OPEN = "<resource-thesis>"
CLOSE = "</resource-thesis>"
PROMPT = (
    " At the end of the summary field, append <resource-thesis> on its own line, then 4 to 6 "
    "short plain-text sentences, one per line, then </resource-thesis> on its own line. "
    "This paragraph must explain the source's main thesis and how it is supported, not list categories or notes. "
    "Use the language of the source; omit the tagged paragraph if the source does not establish a clear thesis. "
    "Do not include headings, lists, quotations, links, citations, or markup in this paragraph."
)
MANAGED = re.compile(
    r"(?m)^<!-- gnosi:resource-thesis ([a-f0-9]{64}) -->\n\n"
    r"(?P<body>[\s\S]*?)\n\n<!-- /gnosi:resource-thesis -->$"
)
_ABSTRACT_PROP_NAMES = frozenset({"abstract", "abstract note", "resum", "resumen", "résumé", "resume"})
_ABSTRACT_HEADING_RE = re.compile(r"^(?:abstract|resumen|resum|résumé)\b[:.\s-]*$", re.I)


def extract(summary: object) -> tuple[str, ...]:
    """Accept an explicitly authored, short plain-text thesis or cohesive abstract."""
    if not isinstance(summary, str) or summary.count(OPEN) != 1 or summary.count(CLOSE) != 1:
        return ()
    _, _, tail = summary.partition(OPEN)
    value, _, after = tail.partition(CLOSE)
    if after.strip():
        return ()
    return _validate(value.strip().splitlines())


def _clean_plain_paragraph(raw: str) -> str:
    text = re.sub(r"-\s*\n\s*", "", raw)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _has_forbidden_markup(line: str) -> bool:
    return bool(
        re.search(r"[`<>\[\]{}#|*_~]", line)
        or re.match(r"^(?:[-+•]|\d+[.)])\s", line)
        or "://" in line
    )


def _validate(lines: list[str]) -> tuple[str, ...]:
    cleaned = [line.strip() for line in lines if line.strip()]
    if not cleaned:
        return ()
    if len(cleaned) == 1:
        para = _clean_plain_paragraph(cleaned[0])
        words = len(para.split())
        if not 20 <= words <= 350 or _has_forbidden_markup(para):
            return ()
        return (para,)
    if not 4 <= len(cleaned) <= 6 or not 30 <= sum(len(line.split()) for line in cleaned) <= 180:
        return ()
    if any(len(line) > 260 or _has_forbidden_markup(line) for line in cleaned):
        return ()
    return tuple(cleaned)


def extract_from_metadata(metadata: Mapping[object, object] | None) -> tuple[str, ...]:
    """Return the resource's own Abstract/Resum metadata field when already present."""
    if not isinstance(metadata, Mapping):
        return ()
    for key, value in metadata.items():
        if str(key).strip().casefold() not in _ABSTRACT_PROP_NAMES:
            continue
        if not isinstance(value, str) or not value.strip():
            continue
        para = _clean_plain_paragraph(value)
        words = len(para.split())
        if 20 <= words <= 350 and not _has_forbidden_markup(para):
            return (para,)
    return ()


def extract_from_source(origins: list[dict[str, object]]) -> tuple[str, ...]:
    """Copy an explicit Abstract/Resumen/Resum/Résumé section from the opening pages of a source."""
    collected: list[str] = []
    for origin in origins:
        segments = origin.get("segments")
        if not isinstance(segments, list):
            continue
        for seg in segments[:20]:
            if not isinstance(seg, dict):
                continue
            raw_loc = seg.get("locator")
            loc: dict[str, object] = raw_loc if isinstance(raw_loc, dict) else {}
            page = loc.get("page")
            if isinstance(page, int) and page > 3:
                continue
            raw_path = loc.get("section_path")
            titles = [
                str(node.get("title") or "").strip()
                for node in (raw_path if isinstance(raw_path, list) else [])
                if isinstance(node, dict) and node.get("title")
            ]
            if any(_ABSTRACT_HEADING_RE.match(t) for t in titles):
                txt = str(seg.get("text") or "").strip()
                if txt and not _ABSTRACT_HEADING_RE.match(txt):
                    collected.append(txt)
    if not collected:
        return ()
    para = _clean_plain_paragraph(" ".join(collected))
    words = len(para.split())
    if 25 <= words <= 350 and not _has_forbidden_markup(para):
        return (para,)
    return ()


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def update_body(body: str, thesis: tuple[str, ...]) -> str:
    """Upsert only an unmodified generated block as one cohesive plain-text paragraph."""
    lines = _validate(list(thesis))
    if not lines:
        return body
    rendered = " ".join(lines)
    block = f"<!-- gnosi:resource-thesis {_digest(rendered)} -->\n\n{rendered}\n\n<!-- /gnosi:resource-thesis -->"
    if "gnosi:resource-thesis" not in body:
        return block + ("\n\n" + body if body else "")
    match = MANAGED.search(body)
    if (not match or body.count("gnosi:resource-thesis") != 2
            or match.start() != 0 or _digest(match["body"]) != match[1]):
        return body
    return body[:match.start()] + block + body[match.end():]
