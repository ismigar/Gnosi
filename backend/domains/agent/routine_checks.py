"""Structural signals only. No model, retry, persisted input, or semantic pass verdict."""
from __future__ import annotations

import json
import re
from typing import Any

from backend.domains.agent.format_commands import _normalize

_STARTS = {
    "translation": "tradueix|traduir|traduce|translate|traduis|traduisez",
    "summary": "resumeix|resum|resume|resumen|summarize|summarise|summary|fes un resum|haz un resumen",
    "extraction": "extreu|extrae|extract|extrais",
    "table": "fes una taula|haz una tabla|make a table|create a markdown table|fais un tableau",
    "writing": "redacta|escriu|write|draft|escribe|ecris|redige",
    "analysis": "analitza|analiza|analyse|analyze|compara|compare|explica|explain|explique",
    "lookup": "busca|cerca|troba|find|search|cherche|llista|lista|list",
    "calculation": "calcula|calculate|quant fan|cuanto es|calcule",
    "action": "crea|create|creer|elimina|delete|supprime|mou|move|mueve|deplace|marca|mark|afegeix|anade|add|ajoute|canvia|cambia|change|desa|guarda|save|actualitza|actualiza|update|modifica|rename|reanomena",
}
_FAMILIES = {key: re.compile(r"^(?:" + pattern + r")\b") for key, pattern in _STARTS.items()}
_ERROR = re.compile(r"^(?:❌\s*)?(?:error\s*:|internal server error|traceback \(most recent call last\)|"
                    r"no he pogut completar la peticio|no he podido completar la solicitud|i couldn't complete the request)")
_CLAIM = re.compile(r"^(?:fet\b|he (?:creat|creado|eliminat|eliminado|marcat|marcado|mogut|desat|afegit|canviat|actualitzat|guardado|anadido|cambiado|actualizado)\b|"
                    r"done\b|hecho\b|i (?:have )?(?:created|deleted|moved|marked|saved|updated|renamed|added|changed)\b|j'ai (?:ajoute|modifie|enregistre)\b)")


def family(message: str, plan: dict[str, Any]) -> str:
    prompt = _normalize(message[:256]).replace("’", "'")
    prompt = re.sub(r"^(?:please|si us plau|por favor|s'il vous plait),? ", "", prompt)
    if re.match(r"^(?:crea|create|creer|cree|creez)\b", prompt):
        persistent = re.search(
            r"\b(?:pagina|pagines|paginas?|pages?|notes?|notas?|fitx[ae]s?|fichas?|fiches?|folders?|carpet[ae]s?|dossiers?|"
            r"tasques|tasca|tareas?|tasks?|taches?|tags?|etiquet[ae]s?|etiquettes?|vault|gnosi|files?|fitxers?|"
            r"arxius?|archivos?|fichiers?|bookmarks?|marcadors?|records?|rows?|fila|filas?|column[ae]s?|columns?)\b", prompt)
        return "action" if persistent else "writing"
    for name, pattern in _FAMILIES.items():
        if pattern.match(prompt):
            return name
    return {"lookup": "lookup", "inventory": "lookup", "action": "action",
            "analysis": "analysis"}.get(str(plan.get("mode")), "general")


def _translated(source: str, result: str) -> bool:
    urls = re.findall(r"https?://[^\s)>\]]+", source)
    return all(link.rstrip(".,") in result for link in urls[:32])


def count_mismatch(message: str, text: str) -> bool:
    """Only enforce an explicit, exact list size. Ignore nested items and fenced examples."""
    prompt = _normalize(message.partition(":")[0][:240])
    if re.search(r"\b(?:maxim\w*|minim\w*|at most|at least|up to|fins a|hasta|entre|between|json)\b", prompt):
        return False
    match = re.search(r"\b(?:en|in|amb|with|con|de|of|avec) (?:exactament |exactly |exactamente |exactement )?"
                      r"([1-9]\d?) (?:punts|puntos|points|bullet points|bullets|items|elements|elementos)\b", prompt)
    if not match or not re.search(r"\b(?:llista|lista|list|liste|resumeix|resume|resum|resumen|summari[sz]e|summary|enumera)\b", prompt):
        return False
    from markdown_it import MarkdownIt
    tokens = MarkdownIt().parse(text)
    count = sum(t.type == "list_item_open" and t.level == 1 for t in tokens)
    return count != int(match[1])


def problem(kind: str, message: str, result: str, evidence: bool) -> str:
    text = result.strip()
    start = _normalize(text[:180]).replace("’", "'")
    if not text or _ERROR.match(start):
        return "routine_response"
    if re.search(r"\b(?:only json|json only|nomes json|solo json|uniquement json)\b", _normalize(message[:180])):
        try:
            json.loads(text)
        except (ValueError, RecursionError):
            return "routine_json"
    if count_mismatch(message, text):
        return "routine_count"
    if kind == "action" and _CLAIM.match(start) and not evidence:
        return "routine_action_evidence"
    if kind == "table" and "markdown" in _normalize(message[:160]):
        if not re.search(r"(?m)^[ \t]*\|?[ \t]*:?-{2,}:?[ \t]*\|[ \t]*:?-{2,}", text):
            return "routine_table"
    source = message.partition(":")[2].strip()
    if kind in {"translation", "summary"} and len(source) >= 60 and text == source:
        return "routine_copy"
    if kind == "translation" and source and not _translated(source, text):
        return "routine_link"
    return ""


def action_result(message: Any, metadata: dict[str, Any]) -> bool:
    if getattr(message, "status", "") == "error" or metadata.get("confirmation") != "explicit_request":
        return False
    try:
        data = json.loads(str(message.content))
    except (ValueError, RecursionError):
        return False
    return isinstance(data, dict) and not data.get("error") and data.get("status") in (
        "updated", "created", "appended", "deleted", "renamed", "saved", "success", "ok", "completed")


def kind_failed(state: Any, checks: Any) -> bool:
    return bool((isinstance(checks, dict) and checks.get("tool_results_successful") is False)
                or (state.routine_family == "action" and "tool" in state.diagnostics.flags))


def monitor(state: Any, content: str, metadata: dict[str, Any]) -> None:
    if not state.routine_family:
        return
    strategy = "routine_" + state.routine_family
    state.quality_plan["output_strategy"] = strategy
    verification = dict(state.quality_verification)
    issue = problem(state.routine_family, state.request_text, content,
                    state.action_observed or metadata.get("gnosi_action_observed") is True
                    or "write_verified" in state.diagnostics.flags)
    checks = verification.get("checks") or {}
    if not issue and kind_failed(state, checks):
        issue = "routine_tool"
    if not issue and verification.get("status") == "failed":
        issue = "routine_verification"
    if issue:
        verification["limitations"] = [issue, *list(verification.get("limitations") or [])[:7]]
        if verification.get("status") != "failed":
            verification["status"] = "limited"
        metadata["gnosi_verification"] = verification
    elif verification.get("status") in (None, "", "not_applicable"):
        verification["status"] = "checked"
    state.quality_verification = verification


def checked_content(state: Any, content: str) -> str:
    limitations = state.quality_verification.get("limitations") or []
    if not limitations:
        return content
    lang = state.turn_plan.get("language")
    if limitations[0] == "routine_count":
        warning = {"ca": "La llista no té el nombre de punts demanat.", "es": "La lista no tiene el número de puntos solicitado.",
                   "fr": "La liste ne contient pas le nombre de points demandé."}.get(lang, "The list does not have the requested number of items.")
        return warning + "\n\n" + content
    if state.routine_family == "action" and limitations[0] in {"routine_action_evidence", "routine_tool", "routine_verification"}:
        return {"ca": "No he pogut confirmar que s’hagi fet el canvi. Revisa el resultat abans de repetir-lo.",
                "es": "No he podido confirmar el cambio. Revisa el resultado antes de repetirlo.",
                "fr": "Je n’ai pas pu confirmer la modification. Vérifiez le résultat avant de réessayer."}.get(
                    lang, "I could not confirm the change. Check the result before retrying.")
    return content
