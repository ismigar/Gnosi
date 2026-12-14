"""Finite, replayable user commands. Never infer edit authority from page text."""
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

# Complete utterances only. Do not remove quotes, negations, questions or qualifiers.
COMMANDS: dict[str, tuple[str, ...]] = {
    "numbered": (
        "Fes que les llistes siguin numerades", "Haz que las listas sean numeradas",
        "Number the lists", "Numérote les listes",
    ),
    "notes_numbered": ("Numera la llista de notes", "Haz que la lista de notas sea numerada",
                       "Number the list of notes", "Numérote la liste de notes"),
    "single_numbered": ("Fes la llista numerada", "Haz que la lista sea numerada",
                        "Number the list", "Numérote la liste"),
    "single_numbered_strip": ("Deixa en negreta només els títols i fes la llista numerada",
                              "Deja en negrita solo los títulos y numera la lista",
                              "Keep only headings bold and number the list",
                              "Garde seulement les titres en gras et numérote la liste"),
    "bullet": ("Posa les llistes amb vinyetes", "Pon las listas con viñetas",
               "Make the lists bulleted", "Mets les listes à puces"),
    "bold_headings": ("Posa els títols en negreta", "Pon los títulos en negrita",
                      "Make the headings bold", "Mets les titres en gras"),
    "strip": ("Treu la negreta del cos", "Quita la negrita del cuerpo",
              "Remove bold from the body", "Retire le gras du corps du texte"),
    "only_headings": ("Deixa només els títols en negreta", "Deja solo los títulos en negrita",
                      "Bold only the headings", "Mets uniquement les titres en gras"),
    "numbered_strip": ("Deixa en negreta només els títols i fes les llistes numerades",
                       "Deja en negrita solo los títulos y numera las listas",
                       "Keep only headings bold and number the lists",
                       "Garde seulement les titres en gras et numérote les listes"),
}
HEADINGS = ("Canvia els encapçalaments a H", "Cambia los encabezados a H",
            "Change the headings to H", "Passe les titres en H")
for level in range(1, 7):
    COMMANDS[f"h{level}"] = tuple(prefix + str(level) for prefix in HEADINGS)
LANGUAGES = ("ca", "es", "en", "fr")


def _normalize(value: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFD", value.casefold())
                            if not unicodedata.combining(c)).split())


_PHRASES = {_normalize(text): (op, lang) for op, samples in COMMANDS.items()
            for lang, text in zip(LANGUAGES, samples, strict=True)}
_PHRASES.update({
    "haz qie la lista de notas sea numerada": ("numbered", "es"),
    "deixa en negra nomes els titols i fes la llista numerada": ("numbered_strip", "ca"),
    "fes que la llista sigui numerada": ("numbered", "ca"),
    "fes la llista numerada": ("numbered", "ca"),
    "fes les llistes numerades": ("numbered", "ca"),
    "haz que las listas sean numeradas": ("numbered", "es"),
    "haz que la lista sea numerada": ("numbered", "es"),
    "numera las listas": ("numbered", "es"),
    "number the list": ("numbered", "en"),
    "numerote la liste": ("numbered", "fr"),
    "posa els encapcalaments en negreta": ("bold_headings", "ca"),
    "posa en negreta els titols": ("bold_headings", "ca"),
    "fes que les llistes siguin de vinyetes": ("bullet", "ca"),
})


@dataclass(frozen=True)
class FormatCommand:
    operation: str
    language: str
    page_id: str
    reused: bool = False


def parse_command(message: str, refs: list[dict[str, Any]]) -> FormatCommand | None:
    if len(message) > 180 or "\n" in message.strip():
        return None
    text = re.sub(r"^(?:si us plau|por favor|please|s[’']il vous plait),? ", "", _normalize(message))
    text = re.sub(r"(?:,? (?:si us plau|por favor|please|s[’']il vous plait))?[.!]?$", "", text)
    match = _PHRASES.get(text)
    if not match and re.fullmatch(r"numera (?:la llista|les llistes)(?: de notes)?", text):
        match = ("numbered", "ca")
    if not match and re.fullmatch(r"numera (?:la lista|las listas)(?: de notas)?", text):
        match = ("numbered", "es")
    if not match:
        return None
    pages = {str(ref.get("ref") or "").strip() for ref in refs if ref.get("type") == "page"}
    operation, language = match
    if re.search(r"\b(?:de notas|de notes|of notes)\b", text):
        operation = "notes_numbered"
    elif operation.startswith("numbered") and re.search(r"\b(?:llista|lista|list|liste)\b", text):
        operation = "single_" + operation
    return FormatCommand(operation, language, pages.pop() if len(pages) == 1 else "")


def chat_format_options(request: Any, excluded: bool) -> dict[str, Any]:
    if excluded or request.attachments or request.mentions or request.notebook_id:
        return {}
    command = parse_command(request.message, [ref.model_dump() for ref in request.context_refs])
    if not command and request.active_skill_ids is None:
        from backend.domains.agent.routine_commands import parse_routine
        routine = parse_routine(request.message, [ref.model_dump() for ref in request.context_refs])
        if routine:
            return {"format_command": routine}
    return {"format_command": command} if command else {}


def apply_format_plan(plan: dict[str, Any], selection: dict[str, Any]) -> None:
    if selection.get("mode") == "routine":
        from backend.domains.agent.routine_commands import apply_routine_plan
        apply_routine_plan(plan, selection)
        return
    if selection.get("mode") != "page_format":
        return
    plan.update(mode="action", route="Brain", domains=["vault"], execution="foreground",
                language=selection["language"], output_strategy="format_" + selection["operation"],
                required_tool="replace_in_page", allowed_tool_count=len(selection["tools"]),
                allowed_tool_names=[t["name"] for t in selection["tools"]],
                interpretation={"operation": "page_format", "confidence": 1.0, "abstain": False})
    plan["budgets"] = {**plan.get("budgets", {}), "max_model_calls": 0, "max_tool_calls": 1}
