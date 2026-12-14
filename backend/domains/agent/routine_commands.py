"""Small, closed grammar for complete requests. Never infer a write from a substring."""
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
import re
from typing import Any

from backend.domains.agent.format_commands import LANGUAGES, _normalize

PHRASES = {
    "hello": ("Bon dia", "Buenos días", "Hello", "Bonjour"),
    "date": ("Quina data és avui", "Qué fecha es hoy", "What's today's date", "Quelle est la date aujourd'hui"),
    "time": ("Quina hora és", "Qué hora es", "What time is it", "Quelle heure est-il"),
    "words": ("Quantes paraules té aquesta pàgina", "Cuántas palabras tiene esta página",
              "Count the words on this page", "Combien de mots contient cette page"),
    "headings": ("Llista els encapçalaments", "Lista los encabezados", "List the headings", "Liste les titres de cette page"),
    "tasks": ("Llista les tasques pendents de la pàgina", "Lista las tareas pendientes de la página",
              "List open tasks on this page", "Liste les tâches ouvertes de cette page"),
    "page_tags": ("Quines etiquetes té aquesta pàgina", "Qué etiquetas tiene esta página",
                  "List the tags on this page", "Liste les étiquettes de cette page"),
    "count": ("Quantes files té aquesta taula", "Cuántas filas tiene esta tabla",
              "How many rows are in this table", "Combien de lignes contient cette table"),
    "rows": ("Llista les files de la taula", "Lista las filas de la tabla", "List the table rows", "Liste les lignes du tableau"),
    "tables": ("Llista les taules del vault", "Lista las tablas del vault", "List vault tables", "Liste les tables du vault"),
    "tags": ("Llista les etiquetes del vault", "Lista las etiquetas del vault", "List vault tags", "Liste les étiquettes du vault"),
    "contacts": ("Llista els meus contactes", "Lista mis contactos", "List my contacts", "Liste mes contacts"),
}
INDEX = {_normalize(phrase): (key, lang) for key, phrases in PHRASES.items()
         for lang, phrase in zip(LANGUAGES, phrases)}
INDEX.update({"hola": ("hello", "ca"), "quantes files hi ha": ("count", "ca"),
              "compta les paraules": ("words", "ca"), "llista les taules": ("tables", "ca"),
              "count the rows": ("count", "en"), "count the words": ("words", "en")})
TOOLS = {"check_tag": "read_page", "words": "read_page", "headings": "read_page", "tasks": "read_page", "page_tags": "read_page",
         "rows": "query_context_table", "count": "query_context_table", "tags": "list_tags",
         "tables": "list_vault_tables", "contacts": "list_contacts", "tagged": "find_pages_by_tag",
         "undo": "restore_page_version", "tag": "add_tags"}


@dataclass(frozen=True)
class Routine:
    operation: str
    language: str
    value: str = ""
    ref: dict[str, Any] = field(default_factory=dict)
    reused: bool = False

    @property
    def tool(self) -> str:
        return TOOLS.get(self.operation, "")

    def arguments(self) -> dict[str, Any]:
        if self.tool == "read_page":
            return {"page_id_or_title": self.ref["ref"]}
        if self.tool == "query_context_table":
            return {"source_id": self.ref["id"], "limit": 25}
        if self.operation == "undo":
            return {"page_id_or_title": self.ref["ref"], "timestamp": "last_agent_edit"}
        if self.operation == "tag":
            return {"page_id_or_title": self.ref["ref"], "tags": [self.value], "verify_id": True}
        if self.operation == "tagged":
            return {"tag": self.value, "limit": 25}
        return {"limit": 25}


def _calculate(text: str) -> Routine | None:
    match = re.fullmatch(r"(?:(quant (?:fan|es)|cuanto es|what is|combien font|calcula|calculate) )?"
                         r"(-?[0-9]{1,10}(?:\.[0-9]{1,4})?) *([+*×/-]) *(-?[0-9]{1,10}(?:\.[0-9]{1,4})?)", text)
    if not match:
        return None
    prefix, first, symbol, second = match.groups()
    if not prefix and symbol in "/-" and " " not in text:
        return None
    a, b = Decimal(first), Decimal(second)
    if symbol == "/" and not b:
        return None
    result = {"+": a+b, "-": a-b, "*": a*b, "×": a*b}.get(symbol)
    if result is None:
        result = a / b
    lang = {"what is": "en", "calculate": "en", "cuanto es": "es", "combien font": "fr"}.get(prefix, "ca")
    sign = "≈" if symbol == "/" and Fraction(result) * Fraction(b) != Fraction(a) else "="
    return Routine("math", lang, f"{first} {symbol} {second} {sign} {result:f}")


def parse_routine(message: str, refs: list[dict[str, Any]]) -> Routine | None:
    if len(message) > 180 or "\n" in message.strip():
        return None
    text = _normalize(message).replace("’", "'").removeprefix("¿")
    clean = re.sub(r"[!?.]$", "", text)
    key, lang = INDEX.get(clean, ("", ""))
    value = ""
    tag = re.fullmatch(r"(.+?) #([\w-]{1,64})[.!]?", message.strip())
    if tag:
        prefix = _normalize(tag[1]).replace("’", "'")
        key, lang = _TAG_PREFIX.get(prefix, ("", ""))
        value = tag[2]
    if not key:
        return _calculate(clean)
    kind = {"read_page": "page", "add_tags": "page", "query_context_table": "table"}.get(TOOLS.get(key, ""))
    matches = [r for r in refs if r.get("type") == kind]
    if kind:
        if len(matches) != 1 or not matches[0].get("ref") or not matches[0].get("id"):
            return None
        return Routine(key, lang, value, matches[0])
    return Routine(key, lang, value)


_TAG_PREFIX = {_normalize(p): (key, lang) for key, phrases in {
    "tag": ("Afegeix l'etiqueta", "Añade la etiqueta", "Add tag", "Ajoute l'étiquette"),
    "tagged": ("Cerca les notes amb", "Busca las notas con", "Find notes tagged", "Cherche les notes avec"),
}.items() for lang, p in zip(LANGUAGES, phrases)}


def apply_routine_plan(plan: dict[str, Any], selection: dict[str, Any]) -> None:
    op = selection["operation"]
    tool = TOOLS.get(op, "")
    domains = ["contacts"] if op == "contacts" else ["vault"] if tool else []
    plan.update(mode="action" if op in {"tag", "undo"} else "lookup" if tool else "conversation",
                route="Brain" if tool else "General", domains=domains, execution="foreground",
                language=selection["language"], output_strategy="local_" + op,
                required_tool=tool, allowed_tool_count=len(selection["tools"]),
                allowed_tool_names=[t["name"] for t in selection["tools"]],
                interpretation={"operation": "local_" + op, "confidence": 1.0, "abstain": False})
    plan["budgets"] = {**plan.get("budgets", {}), "max_model_calls": 0, "max_tool_calls": int(bool(tool))}
