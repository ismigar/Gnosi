"""Recover a scoped local operation or an existing encrypted stream, never provider calls."""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from cryptography.fernet import InvalidToken

from backend.domains.agent.format_commands import FormatCommand, LANGUAGES, _normalize
from backend.domains.agent.routine_commands import Routine, parse_routine
from backend.services import agent_stream_journal as journal
from backend.services.agent_steps import Scope, Turn, active, digest, get, load, put, transaction

PAGE = {"headings", "words", "tasks", "page_tags", "tag"}
TABLE = {"count", "rows"}
PLAIN = {"date", "time", "math", "hello", "contacts", "tags", "tables", "tagged"}
COMMANDS = (
    ("repren", "repren l'operacio", "continua l'operacio", "repren la tasca", "repren l'ultima peticio",
     "continua on ho has deixat", "repren la peticio", "repren l'ultima tasca"),
    ("reanuda", "reanuda la operacion", "continua la operacion", "reanuda la tarea", "reanuda la ultima peticion"),
    ("resume", "resume the operation", "continue the operation", "resume the task", "resume the last request",
     "continue where you left off"),
    ("reprends", "reprends l'operation", "continue l'operation", "reprends la tache", "reprends la derniere demande"),
)


def language(message: str) -> str:
    if len(message) > 180 or "\n" in message.strip():
        return ""
    text = _normalize(message).replace("’", "'")
    text = re.sub(r"^(?:si us plau|por favor|please|s'il vous plait),? ", "", text)
    text = re.sub(r"(?:,? (?:si us plau|por favor|please|s'il vous plait))?[.!]?$", "", text)
    return next((lang for lang, group in zip(LANGUAGES, COMMANDS) if text in group), "")


def _sources(refs: list[dict[str, Any]]) -> str:
    return digest([(r["type"], r["id"], r["ref"], r.get("scope") or {}) for r in refs])


def checkpoint(db: sqlite3.Connection, turn: Turn, request: Any, workspace: Any, agent: str, session: str, excluded: bool) -> None:
    if (not excluded and turn.operation and not request.attachments and not request.mentions
            and not request.notebook_id and request.active_skill_ids is None):
        from backend.domains.agent.restart import register
        register(db, turn, workspace, agent, session, request.turn_id or "")
    if language(request.message):
        return
    refs = [r.model_dump() for r in request.context_refs]
    item: dict[str, Any] = {"trace": turn.trace, "op": turn.operation, "role": workspace.role,
                            "sources": _sources(refs), "target": turn.target}
    if excluded or request.notebook_id or request.mentions or request.attachments or request.active_skill_ids is not None:
        item["op"] = "excluded"
    elif turn.operation in {"tag", "tagged", "math"}:
        cmd = parse_routine(request.message, refs)
        if cmd and cmd.operation == turn.operation:
            raw = json.dumps([turn.scope.chat, turn.trace, cmd.value]).encode()
            try:
                item["arg"] = journal._fernet().encrypt(raw).decode()
            except (OSError, ValueError):
                item["op"] = "excluded"
    elif not turn.operation:
        from backend.domains.agent.routes.shared import chat_stream_scope
        item["stream"] = journal.scope_digest(chat_stream_scope(workspace, agent, session))
    put(db, turn.scope.chat, "recovery", item)


def _argument(item: dict[str, Any], chat: str) -> str:
    try:
        owner, trace, value = json.loads(journal._fernet().decrypt(item["arg"].encode(), ttl=86400))
        return str(value) if owner == chat and trace == item["trace"] else ""
    except (InvalidToken, KeyError, ValueError, OSError):
        return ""


def recover(scope: Scope, lang: str, refs: list[dict[str, Any]]) -> Routine | FormatCommand:
    from backend.services.agent_execution_scope import current_scope
    item = load(scope.chat, "recovery")
    stop = Routine("recovery_missing", lang)
    if item and item.get("role") != current_scope().role:
        return stop
    op = item.get("op")
    if not item or op in {"numbered_bold", "resume"}:
        edit = load(scope.chat, "edit")
        page = edit.get("page")
        if edit.get("kind") != "sequence" or not page:
            return stop
        if item and (edit.get("trace") != item["trace"] or page != item["target"]):
            return stop
        if refs and [r["ref"] for r in refs if r["type"] == "page"] != [page]:
            return stop
        return FormatCommand("resume", lang, page, True)
    if item.get("sources") != _sources(refs):
        return stop
    op = item["op"]
    if op in PAGE | TABLE | PLAIN:
        ref = {}
        if op in PAGE | TABLE:
            kind = "table" if op in TABLE else "page"
            matches = [r for r in refs if r["type"] == kind]
            if len(matches) != 1 or matches[0]["ref"] != item["target"]:
                return stop
            ref = matches[0]
        value = _argument(item, scope.chat) if op in {"math", "tag", "tagged"} else ""
        if op in {"math", "tag", "tagged"} and not value:
            return stop
        if op == "tag" and (not item.get("ready") or item.get("counts")):
            op = "check_tag"
        return Routine(op, lang, value, ref, reused=True)
    if not op:
        return Routine("recover_result", lang, item["trace"], reused=True)
    return stop


def tag_ready(identifier: str, tag: str, revision: str) -> bool:
    """Only resume a pending write against its original page revision, under the page lock."""
    turn = active()
    if not turn or turn.operation != "tag":
        return True
    with transaction() as db:
        item = get(db, turn.scope.chat, "recovery")
        if item.get("trace") == turn.trace and item.get("op") == "excluded":
            return True
        if (item.get("op") != "tag" or item.get("target") != identifier
                or _argument(item, turn.scope.chat) != tag or item.get("counts")):
            return False
        if item.get("trace") == turn.trace:
            item["ready"] = revision
            put(db, turn.scope.chat, "recovery", item)
            return True
        return bool(revision and item.get("ready") == revision)


def _message(item: dict[str, Any]) -> str:
    from backend.domains.agent.routine_checks import problem
    events = journal.replay(item["trace"], item["stream"])
    for raw in reversed(events):
        event = json.loads(raw)
        if event.get("type") in {"confirmation_required", "clarification", "tool_start"}:
            break
        if event.get("type") != "message" or event.get("role") != "ai" or event.get("trace_id") != item["trace"]:
            continue
        text = event.get("content")
        status = (event.get("verification") or {}).get("status")
        if (isinstance(text, str) and text.strip() and status not in {"limited", "failed"}
                and not problem("general", "", text, False) and (event.get("evidence_security") or {}).get("status", "clear") == "clear"):
            return text
        break
    return ""


def result(cmd: Routine, *, progress_only: bool = False) -> tuple[str, bool]:
    """Report only recorded results, never imply that the entire task completed."""
    i = LANGUAGES.index(cmd.language)
    turn = active()
    if turn and cmd.operation == "recover_result":
        item = load(turn.scope.chat, "recovery")
        from backend.services.agent_execution_scope import current_scope
        if item.get("trace") == cmd.value and item.get("role") == current_scope().role:
            counts = item.get("counts", {})
            lines: list[str] = []
            if counts:
                labels = (("Notes creades", "Files o tasques creades", "Edicions desades"),
                          ("Notas creadas", "Filas o tareas creadas", "Ediciones guardadas"),
                          ("Notes created", "Rows or tasks created", "Saved edits"),
                          ("Notes créées", "Lignes ou tâches créées", "Modifications enregistrées"))[i]
                lines = [f"{label} · {counts[key]}" for key, label in zip(("page", "row", "edit"), labels) if counts.get(key)]
                lines.append(("He recuperat els passos desats. No he repetit cap acció. Revisa si queda feina pendent.",
                              "He recuperado los pasos guardados sin repetir acciones. Revisa si queda trabajo pendiente.",
                              "Recovered saved steps without repeating actions. Check for unfinished work.",
                              "Étapes enregistrées récupérées sans répéter les actions. Vérifiez le travail restant.")[i])
            if not progress_only and item.get("stream") and not item.get("attempt"):
                try:
                    text = _message(item)
                except (ValueError, OSError, sqlite3.Error, TypeError, AttributeError):
                    text = ""
                if text:
                    heading = ("Resposta anterior recuperada", "Respuesta anterior recuperada",
                               "Recovered previous response", "Réponse précédente récupérée")[i]
                    return "\n\n".join([*lines, heading, text]), False
            if lines:
                return "\n\n".join(lines), True
    if progress_only:
        return "", True
    return (("No puc reprendre la petició amb aquest context. No he repetit cap acció ni he cridat el model.",
             "No puedo reanudar la petición en este contexto. No he repetido acciones ni llamado al modelo.",
             "Cannot resume in this context. No actions repeated or model calls made.",
             "Impossible de reprendre dans ce contexte. Aucune action répétée ni appel au modèle.")[i], True)


def progress(db: sqlite3.Connection, turn: Turn, kind: str) -> None:
    item = get(db, turn.scope.chat, "recovery")
    if item.get("trace") != turn.trace:
        if turn.operation != "tag" or item.get("op") != "tag" or item.get("target") != turn.target:
            return
    if kind == "attempt":
        item["attempt"] = item.get("attempt", 0) + 1
    else:
        if kind in {"page", "row"} and item.get("attempt"):
            item["attempt"] -= 1
        counts = item.setdefault("counts", {})
        counts[kind] = counts.get(kind, 0) + 1
    put(db, turn.scope.chat, "recovery", item)
