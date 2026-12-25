"""The only generated content allowed in the resource's Markdown body."""

from __future__ import annotations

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


def extract(summary: object) -> tuple[str, ...]:
    """Accept an explicitly authored, short plain-text thesis, not the argument map."""
    if not isinstance(summary, str) or summary.count(OPEN) != 1 or summary.count(CLOSE) != 1:
        return ()
    _, _, tail = summary.partition(OPEN)
    value, _, after = tail.partition(CLOSE)
    if after.strip():
        return ()
    return _validate(value.strip().splitlines())


def _validate(lines: list[str]) -> tuple[str, ...]:
    lines = [line.strip() for line in lines]
    if not 4 <= len(lines) <= 6 or not 30 <= sum(len(line.split()) for line in lines) <= 125:
        return ()
    if any(not line or len(line) > 205 or re.search(r"[`<>\[\]{}#|*_~]", line)
           or re.match(r"^(?:[-+•]|\d+[.)])\s", line) or "://" in line for line in lines):
        return ()
    return tuple(lines)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def update_body(body: str, thesis: tuple[str, ...]) -> str:
    """Upsert only an unmodified generated block, preserving all authored text."""
    lines = _validate(list(thesis))
    if not lines:
        return body
    rendered = "  \n".join(lines)
    block = f"<!-- gnosi:resource-thesis {_digest(rendered)} -->\n\n{rendered}\n\n<!-- /gnosi:resource-thesis -->"
    if "gnosi:resource-thesis" not in body:
        return block + ("\n\n" + body if body else "")
    match = MANAGED.search(body)
    if (not match or body.count("gnosi:resource-thesis") != 2
            or match.start() != 0 or _digest(match["body"]) != match[1]):
        return body
    return body[:match.start()] + block + body[match.end():]
