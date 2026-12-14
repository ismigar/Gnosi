"""Validate the exact source before answering. Render untrusted labels as inert text."""
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

from markdown_it import MarkdownIt

from backend.domains.agent.format_commands import LANGUAGES
from backend.domains.agent.routine_commands import Routine


def verified_tag(path: Path, identifier: str, tags: list[str]) -> dict[str, Any]:
    from backend.domains.agent.page_format import UnsafeFormat
    try:
        return _commit_tag(path, identifier, tags)
    except (UnsafeFormat, ValueError):
        return {"error": "verification"}


def _commit_tag(path: Path, identifier: str, tags: list[str]) -> dict[str, Any]:
    from backend.domains.agent.gnosi_mutation import _page_lock
    from backend.domains.agent.gnosi_support import _vault, _write_page
    from backend.domains.agent.page_format import _read
    if (path.is_symlink() or not path.resolve().is_relative_to(_vault()) or len(tags) != 1
            or not re.fullmatch(r"[\w-]{1,64}", tags[0])):
        return {"error": "scope"}
    with _page_lock(path):
        meta, body, _, revision = _read(path)
        if meta.get("id") != identifier:
            return {"error": "scope"}
        current = _tags(meta.get("tags"))
        expected = list(current)
        if tags[0] not in current:
            from backend.domains.agent.recovery import tag_ready
            if not tag_ready(identifier, tags[0], revision):
                return {"error": "conflict"}
            expected.extend(tags)
            meta["tags"] = list(expected)
            if _read(path)[3] != revision:
                return {"error": "conflict"}
            _write_page(path, meta, body)
        saved, after, _, _ = _read(path)
        if saved.get("id") != identifier or after != body or _tags(saved.get("tags")) != expected:
            return {"error": "verification"}
        if tags[0] not in current:
            from backend.services.agent_reliability import mark
            mark("write_verified")
        return {"verified": True, "id": identifier, "tag": tags[0]}


def _tags(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [s.strip().lstrip("#") for s in re.split("[,;]", raw) if s.strip()]
    if not isinstance(raw, list) or not all(isinstance(s, str) for s in raw):
        raise ValueError("Invalid tags")
    return list(raw)


def _labels(items: list[str], lang: int) -> str:
    if not items:
        return ("Cap resultat.", "Sin resultados.", "No results.", "Aucun résultat.")[lang]
    label = ("Resultats (màxim 25)", "Resultados (máximo 25)", "Results (up to 25)", "Résultats (25 maximum)")[lang]
    fence = chr(96) * 3
    lines = [" ".join(s.split())[:300].replace(chr(96), "'") for s in items[:25]]
    if not all(lines):
        raise ValueError("Missing label")
    return "\n".join([label, fence + "text", *lines, fence])


def _page(cmd: Routine, raw: str, lang: int) -> str:
    from backend.domains.vault.pages.foundation import parse_frontmatter
    from backend.domains.agent.page_format import intact_header
    if not intact_header(raw) or raw.endswith("[Page content truncated by Gnosi.]"):
        raise ValueError("Partial page")
    meta, body = parse_frontmatter(raw)
    if meta.get("id") != cmd.ref["ref"]:
        raise ValueError("Source mismatch")
    if cmd.operation == "check_tag":
        if cmd.value not in _tags(meta.get("tags")):
            raise ValueError("Tag not saved")
        return ("Etiqueta ja desada", "Etiqueta ya guardada", "Tag already saved", "Étiquette déjà enregistrée")[lang] + " · #" + cmd.value
    if cmd.operation == "page_tags":
        return _labels(_tags(meta.get("tags")), lang)
    tokens = MarkdownIt().parse(body)
    if cmd.operation == "headings":
        return _labels([tokens[i+1].content for i, t in enumerate(tokens) if t.type == "heading_open"], lang)
    if cmd.operation == "tasks":
        return _labels([t.content[4:].splitlines()[0] for i, t in enumerate(tokens)
                        if t.type == "inline" and t.content.startswith("[ ] ") and i >= 2
                        and tokens[i-2].type == "list_item_open"], lang)
    parts = [child.content for t in tokens for child in t.children or [] if child.type == "text"]
    text = re.sub(r"\[\[(?:[^|\]\n]+\|)?([^\]\n]+)\]\]", r"\1", " ".join(parts))
    return ("Paraules", "Palabras", "Words", "Mots")[lang] + " · " + str(len(re.findall(r"\w+(?:['’-]\w+)*", text)))


def _table(cmd: Routine, data: Any, lang: int) -> str:
    view = (cmd.ref.get("scope") or {}).get("view_id") or ""
    if (data["source_id"] != cmd.ref["id"] or data["table"]["id"] != cmd.ref["ref"]
            or ((data.get("active_view") or {}).get("id") or "") != view):
        raise ValueError("Source mismatch")
    count, records = data["matching_count"], data["records"]
    if (type(count) is not int or not isinstance(records, list) or count < len(records)
            or data["has_more"] is not (count > len(records)) or (count and not records)):
        raise ValueError("Invalid count")
    title = ("Files de la vista", "Filas de la vista", "View rows", "Lignes de la vue") if view else (
        "Files", "Filas", "Rows", "Lignes")
    result = f"{title[lang]} · {count}"
    if cmd.operation == "rows":
        result += "\n" + _labels([row["title"] for row in records], lang)
    return result


def answer(cmd: Routine, raw: str = "") -> str:
    lang = LANGUAGES.index(cmd.language)
    if not cmd.tool:
        return {"hello": ("Hola!", "¡Hola!", "Hello!", "Bonjour !")[lang], "math": cmd.value,
                "time": datetime.now().strftime("%H:%M"), "date": datetime.now().date().isoformat()}[cmd.operation]
    if cmd.tool == "read_page":
        return _page(cmd, raw, lang)
    data = json.loads(raw)
    if isinstance(data, dict) and "error" in data:
        raise ValueError("Tool failure")
    if cmd.tool == "query_context_table":
        return _table(cmd, data, lang)
    if cmd.operation == "tag":
        if data != {"verified": True, "id": cmd.ref["ref"], "tag": cmd.value}:
            raise ValueError("Unverified")
        return ("Etiqueta verificada", "Etiqueta verificada", "Tag verified", "Étiquette vérifiée")[lang] + " · #" + cmd.value
    if cmd.operation == "tables":
        data = data["tables"]
    if not isinstance(data, list):
        raise ValueError("Invalid inventory")
    key = {"tables": "name", "contacts": "name", "tags": "tag", "tagged": "title"}[cmd.operation]
    return _labels([item[key] for item in data], lang)
