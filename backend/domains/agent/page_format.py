"""Lossless, page-scoped Markdown formatting for explicit chat commands."""
from __future__ import annotations

import re
import yaml
from backend.services.agent_reliability import mark, read_once_more
from collections.abc import Callable
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.token import Token

from backend.domains.agent.gnosi_mutation import _page_lock
from backend.domains.agent.gnosi_support import _vault, _write_page as _write_page
from backend.domains.vault.pages.revision import read_page_revision
from backend.domains.vault.registry.state import RegistryData
from backend.platform.files.availability import MetadataUnavailable


class UnsafeFormat(ValueError):
    """The requested edit would also change unrelated Markdown structure."""


def _list_changes(tokens: list[Token], lines: list[str], numbered: bool) -> int:
    counters: list[int] = []
    count = 0
    for token in tokens:
        if token.type in {"bullet_list_open", "ordered_list_open"}:
            counters.append(0)
        elif token.type in {"bullet_list_close", "ordered_list_close"}:
            counters.pop()
        elif token.type == "list_item_open" and token.map:
            counters[-1] += 1
            index = token.map[0]
            match = re.match(r"^( *)([-*+]|\d{1,9}[.)])(?=\s|$)", lines[index])
            if not match:
                raise UnsafeFormat
            if re.match(r"\s*\[[ xX]\](?:\s|$)", lines[index][match.end():]):
                continue
            count += 1
            marker = f"{counters[-1]}." if numbered else "-"
            delta = len(marker) - len(match[2])
            lines[index] = match[1] + marker + lines[index][match.end():]
            for i in range(index + 1, token.map[1]):
                if lines[i].strip() and lines[i].startswith(" " * (match.end() + 1)):
                    lines[i] = " " * max(0, delta) + lines[i][max(0, -delta):]
    return count


def _heading_changes(tokens: list[Token], lines: list[str], operation: str) -> int:
    count = 0
    for i, token in enumerate(tokens):
        if token.type != "heading_open" or not token.map:
            continue
        index = token.map[0]
        match = re.fullmatch(r"( {0,3})(#{1,6})([ \t]+)(.*?)([ \t]+#+[ \t]*|[ \t]*)(\n?)", lines[index])
        if not match or not match[4]:
            raise UnsafeFormat
        prefix, marks, gap, title, suffix, end = match.groups()
        if operation.startswith("h"):
            marks = "#" * int(operation[1])
        else:
            children = [t for t in tokens[i + 1].children or [] if t.type != "text" or t.content]
            if not any(t.type == "strong_open" for t in children):
                title = f"**{title}**"
            elif not (children[0].type == "strong_open" and children[-1].type == "strong_close"):
                raise UnsafeFormat
        lines[index] = prefix + marks + gap + title + suffix + end
        count += 1
    return count


def _strip_body(tokens: list[Token], lines: list[str]) -> int:
    count = 0
    for i, token in enumerate(tokens):
        if token.type != "inline" or not token.map or tokens[i - 1].type == "heading_open":
            continue
        spans = sum(t.type == "strong_open" for t in token.children or [])
        if not spans:
            continue
        changed = 0
        for line in range(*token.map):
            if any(char in lines[line] for char in ('`', '\\', '<')):
                raise UnsafeFormat
            lines[line], n = re.subn(r"(\*\*|__)(.+?)\1", r"\2", lines[line])
            changed += n
        if changed != spans:
            raise UnsafeFormat
        count += spans
    return count


def _shape(tokens: list[Token]) -> list[object]:
    # Compare parsed content as well as line edits. Merging adjacent blocks,
    # dropping links, or turning a nested list into prose must abort the save.
    result: list[object] = []
    for token in tokens:
        kind = re.sub("^(bullet|ordered)_list", "list", token.type)
        if token.type == "inline":
            for child in token.children or []:
                if child.type in {"strong_open", "strong_close"}:
                    continue
                if child.type == "text":
                    result.extend(child.content)
                else:
                    result.append((child.type, child.content, child.attrs))
        else:
            result.append((kind, token.content, token.info if kind != "list_item_open" else ""))
    return result


def _require_bold_headings(tokens: list[Token]) -> None:
    for i, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        depth = 0
        for child in tokens[i + 1].children or []:
            if child.type in ("strong_open", "strong_close"):
                depth += child.nesting
            elif depth == 0 and (child.type != "text" or child.content.strip()):
                raise UnsafeFormat


class AmbiguousList(UnsafeFormat):
    """A singular or qualified request cannot silently expand to other lists."""


def _scoped_operation(tokens: list[Token], operation: str) -> str:
    if operation != "notes_numbered" and not operation.startswith("single_"):
        return operation
    lists = [i for i, t in enumerate(tokens) if t.type in ("ordered_list_open", "bullet_list_open")]
    if len(lists) > 1:
        raise AmbiguousList
    if lists and operation == "notes_numbered":
        i = lists[0]
        # Only a directly adjacent top-level Notes heading identifies the list.
        # A heading inside a quote or a previous container cannot grant scope.
        if (i < 3 or tokens[i].level or tokens[i - 3].level
                or [t.type for t in tokens[i - 3:i]] != ["heading_open", "inline", "heading_close"]):
            raise AmbiguousList
        heading = tokens[i - 2].content.strip().casefold()
        if heading.startswith("**") and heading.endswith("**"):
            heading = heading[2:-2]
        if heading not in {"notes", "notas", "llista de notes", "lista de notas", "list of notes", "liste de notes"}:
            raise AmbiguousList
    return operation.removeprefix("single_").removeprefix("notes_")


def transform(body: str, operation: str) -> tuple[str, int]:
    parser = MarkdownIt("commonmark")
    tokens = parser.parse(body)
    operation = _scoped_operation(tokens, operation)
    lines = body.splitlines(keepends=True)
    count = 0
    if operation in {"numbered", "bullet", "numbered_strip"}:
        count = _list_changes(tokens, lines, operation != "bullet")
    elif operation in {"bold_headings", "only_headings"} or re.fullmatch("h[1-6]", operation):
        count = _heading_changes(tokens, lines, operation)
    elif operation != "strip":
        raise UnsafeFormat
    if operation == "numbered_strip":
        _heading_changes(tokens, lines, "bold_headings")
    if operation in {"strip", "numbered_strip", "only_headings"}:
        removed = _strip_body(tokens, lines)
        if operation == "strip":
            count = removed or sum(t.type == "paragraph_open" for t in tokens)
    updated = "".join(lines)
    if updated != body:
        after = parser.parse(updated)
        if _shape(tokens) != _shape(after):
            raise UnsafeFormat
    if operation in {"bold_headings", "only_headings", "numbered_strip"}:
        _require_bold_headings(parser.parse(updated))
    return updated, count


def _lossless_keys(node: yaml.Node, seen: set[int]) -> bool:
    if id(node) in seen:
        return False
    seen.add(id(node))
    if isinstance(node, yaml.MappingNode):
        keys: set[str] = set()
        for key, value in node.value:
            if key.tag != "tag:yaml.org,2002:str" or key.value in keys or not _lossless_keys(value, seen):
                return False
            keys.add(key.value)
    if isinstance(node, yaml.SequenceNode):
        return all(_lossless_keys(item, seen) for item in node.value)
    return True


def intact_header(text: str) -> bool:
    """Rescue parsing is suitable for display only. Do not rewrite ambiguous metadata."""
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not match:
        return False
    try:
        tree = yaml.compose(match[1], Loader=yaml.SafeLoader)
        return isinstance(tree, yaml.MappingNode) and _lossless_keys(tree, set()) and isinstance(yaml.safe_load(match[1]), dict)
    except (yaml.YAMLError, ValueError, RecursionError, OverflowError):
        return False


def _read(path: Path) -> tuple[RegistryData, str, str, str]:
    from backend.api.vault_routes import parse_frontmatter
    result = read_once_more(lambda: read_page_revision(path, parse_frontmatter, root=_vault()))
    if not intact_header(result[2]):
        raise UnsafeFormat
    return result


Reader = Callable[[Path], tuple[RegistryData, str, str, str]]
Writer = Callable[[Path, RegistryData, str], str | None]


def _verify(path: Path, identifier: str, expected: str, read: Reader) -> str:
    # A transient cloud read may recover. Never repeat the write.
    try:
        meta, saved, _, revision = read(path)
    except (OSError, MetadataUnavailable) as exc:
        if isinstance(exc, MetadataUnavailable) or exc.errno is not None or isinstance(exc, PermissionError):
            raise
        meta, saved, _, revision = read(path)
    return revision if meta.get("id") == identifier and saved == expected else ""


def format_page(path: Path, identifier: str, operation: str) -> dict[str, Any]:
    if not path.resolve().is_relative_to(_vault()) or path.is_symlink():
        return {"error": "scope"}
    try:
        if operation in {"numbered_bold", "resume"}:
            from backend.domains.agent.edit_receipts import sequence
            return sequence(path, identifier, operation)
        return commit_format(path, identifier, operation, _read, _write_page)
    except UnsafeFormat:
        return {"error": "verification"}


def commit_format(path: Path, identifier: str, operation: str, read: Reader, write: Writer) -> dict[str, Any]:
    """Run the same transaction for the Vault and disposable replay storage."""
    with _page_lock(path):
        result = _commit_locked(path, identifier, operation, read, write)
        result.pop("revision", None)
        return result


def _commit_locked(path: Path, identifier: str, operation: str, read: Reader, write: Writer,
                   required_revision: str = "") -> dict[str, Any]:
    metadata, body, _, revision = read(path)
    if required_revision and revision != required_revision:
        return {"error": "conflict"}
    if metadata.get("id") != identifier:
        return {"error": "scope"}
    try:
        expected, count = transform(body, operation)
        if not count:
            return {"error": "empty"}
        if transform(expected, operation)[0] != expected:
            raise UnsafeFormat
    except AmbiguousList:
        return {"error": "ambiguous"}
    except UnsafeFormat:
        return {"error": "unsafe"}
    if read(path)[3] != revision:
        return {"error": "conflict"}
    committed = write(path, metadata, expected) if expected != body else revision
    verified = _verify(path, identifier, expected, read)
    if not verified or (committed and committed != verified):
        return {"error": "verification"}
    if expected != body:
        mark("write_verified")
    return {"status": "updated" if expected != body else "unchanged",
            "id": identifier, "verified": True, "operation": operation, "count": count, "revision": verified}
