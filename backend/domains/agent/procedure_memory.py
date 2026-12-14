"""Rebind a known, verified procedure to new references. No stored text, arguments or grants."""
from typing import Any
import re
import sqlite3

from backend.domains.agent.format_commands import FormatCommand, LANGUAGES, _normalize, chat_format_options
from backend.domains.agent.routine_commands import Routine, TOOLS, parse_routine

# Intentionally finite equivalents. No free-text matching, model-generated recipes, or implicit writes.
_EQUIVALENTS = {
    "local_headings": ("Mostra els encapçalaments", "Muestra los encabezados", "Show the headings", "Affiche les titres de cette page"),
    "local_words": ("Compta les paraules de la pàgina", "Cuenta las palabras de la página", "Count words on this page", "Compte les mots de cette page"),
    "local_tasks": ("Mostra les tasques pendents de la pàgina", "Muestra las tareas pendientes de la página",
                    "Show open tasks on this page", "Affiche les tâches ouvertes de cette page"),
    "local_rows": ("Mostra les files de la taula", "Muestra las filas de la tabla", "Show the table rows", "Affiche les lignes du tableau"),
    "local_count": ("Compta les files de la taula", "Cuenta las filas de la tabla", "Count the table rows", "Compte les lignes du tableau"),
    "local_page_tags": ("Mostra les etiquetes de la pàgina", "Muestra las etiquetas de la página",
                        "Show the tags on this page", "Affiche les étiquettes de cette page"),
    "format_numbered": ("Posa números a les llistes", "Pon números a las listas", "Number all the lists", "Numérote toutes les listes"),
}
_ALIASES = {_normalize(text): (strategy, lang) for strategy, phrases in _EQUIVALENTS.items()
            for lang, text in zip(LANGUAGES, phrases, strict=True)}


def _known(scope: dict[str, str], agent: str, profile: str, strategy: str, tool: str) -> bool:
    from backend.services.agent_quality_telemetry import _database_connection, _hash_identity, _scope
    from backend.services.agent_reliability import _digest
    safe = _scope(scope)
    try:
        with _database_connection() as db:
            row = db.execute("""SELECT signal, verification_status, error_code FROM agent_quality_events
                WHERE vault_scope=? AND workspace_id=? AND user_id=? AND agent_hash=?
                AND output_strategy=? AND required_tool=? AND signal IN ('turn','error')
                AND json_extract(diagnostics_json,'$.profile')=? ORDER BY updated_at DESC LIMIT 1""",
                (*safe.values(), _hash_identity(safe, "agent", agent), strategy, tool, _digest(profile))).fetchone()
        return bool(row and row["signal"] == "turn" and row["verification_status"] == "passed" and not row["error_code"])
    except (sqlite3.Error, OSError, RuntimeError):
        return False


def options(request: Any, excluded: bool, scope: dict[str, str], agent: str, profile: str) -> dict[str, Any]:
    from backend.domains.agent.recovery import language as resume_language, recover
    from backend.services.agent_steps import Scope
    lang = resume_language(request.message)
    if lang:
        if excluded or request.attachments or request.mentions or request.notebook_id or request.active_skill_ids is not None:
            return {"format_command": Routine("recovery_missing", lang)}
        try:
            return {"format_command": recover(Scope.from_request(scope, agent, profile, request.session_id),
                                              lang, [r.model_dump() for r in request.context_refs])}
        except (OSError, sqlite3.Error, ValueError, RuntimeError, KeyError):
            return {"format_command": Routine("recovery_missing", lang)}
    direct = chat_format_options(request, excluded)
    if direct or excluded or request.attachments or request.mentions or request.notebook_id or request.active_skill_ids is not None:
        return direct
    if len(request.message) > 180 or "\n" in request.message.strip():
        return {}
    refs = [r.model_dump() for r in request.context_refs]
    key = re.sub(r"[.!]$", "", _normalize(request.message))
    from backend.domains.agent.conversation_commands import interpret
    command = interpret(key, Scope.from_request(scope, agent, profile, request.session_id), refs)
    if command:
        return {"format_command": command}
    if key not in _ALIASES:
        # Distinguish a missing/ambiguous explicit source from a general request.
        probe = parse_routine(request.message, [{"type": k, "id": k, "ref": k} for k in ("page", "table")])
        if probe and probe.ref and key not in {"count the words", "compta les paraules", "quantes files hi ha", "count the rows"}:
            return {"format_command": Routine(probe.operation, probe.language)}
        return {}
    strategy, language = _ALIASES[key]
    prefix, operation = strategy.split("_", 1)
    tool = "replace_in_page" if prefix == "format" else TOOLS[operation]
    kind = "table" if tool == "query_context_table" else "page"
    matches = [r for r in refs if r.get("type") == kind and r.get("ref") and r.get("id")]
    if len(matches) != 1 or not _known(scope, agent, profile, strategy, tool):
        return {}
    if prefix == "format":
        return {"format_command": FormatCommand(operation, language, matches[0]["ref"], reused=True)}
    return {"format_command": Routine(operation, language, ref=matches[0], reused=True)}
