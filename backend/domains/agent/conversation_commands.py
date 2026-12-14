"""Resolve only complete local requests. Previous turns supply operations, never grants or targets."""
import re
from typing import Any

from backend.domains.agent.format_commands import COMMANDS, LANGUAGES, FormatCommand, _normalize, _PHRASES
from backend.domains.agent.routine_commands import INDEX, Routine
from backend.services.agent_steps import DAY, Scope, active, digest, load, put, transaction

READ = {"words", "headings", "tasks", "page_tags", "rows", "count"}
EXAMPLES = (
    ("repeat", "Fes el mateix", "Haz lo mismo", "Do the same", "Fais pareil"),
    ("repeat", "Ara amb aquesta", "Ahora con esta", "Now with this one", "Maintenant avec celle-ci"),
    ("undo", "Desfés l'últim canvi", "Deshaz el último cambio", "Undo the last change", "Annule la dernière modification"),
    ("undo", "Desfés", "Deshaz", "Undo", "Annule"),
    ("resume", "Reprèn l'operació", "Reanuda la operación", "Resume the operation", "Reprends l'opération"),
    ("resume", "Continua l'operació", "Continúa la operación", "Continue the operation", "Continue l'opération"),
    ("numbered_bold", "Numera les llistes i posa els títols en negreta", "Numera las listas y pon los títulos en negrita",
     "Number the lists and bold the headings", "Numérote les listes et mets les titres en gras"),
    ("numbered", "Numrea les llistes", "Numrea las listas", "Nubmer the lists", "Numéorte les listes"),
    ("numbered", "Numera les llistess", "Numera las listass", "Number the listss", "Numérote les listess"),
    ("headings", "Ensenya'm els títols", "Enséñame los títulos", "Show me the headings", "Montre-moi les titres"),
    ("tasks", "Què queda pendent a la pàgina", "Qué queda pendiente en la página", "What's pending on this page",
     "Que reste-t-il à faire sur cette page"),
    ("count", "Compta les files", "Cuenta las filas", "Count rows", "Compte les lignes"),
    ("words", "Recompte de paraules", "Recuento de palabras", "Word count", "Nombre de mots"),
)
MATCH = {_normalize(text): (op, lang) for op, *examples in EXAMPLES for lang, text in zip(LANGUAGES, examples, strict=True)}
MATCH.update({"ara amb aquest": ("repeat", "ca"), "undo last change": ("undo", "en")})
TEACH = ("apren", "aprende", "learn", "apprends")
FORGET = ("oblida", "olvida", "forget", "oublie")
QUOTE = r'«([\w \x27-]{2,64})»'


def correction(key: str) -> Routine | None:
    key = re.sub(r"^quan digui («[^»]+»),? vull dir ", r"apren \1 = ", key)
    prefix = key.split(" ")[0]
    if prefix not in TEACH + FORGET:
        return None
    forget = prefix in FORGET
    lang = LANGUAGES[(FORGET if forget else TEACH).index(prefix)]
    matched = re.fullmatch(prefix + " " + QUOTE + ("" if forget else " *= *" + QUOTE), key)
    if not matched:
        return Routine("clarify", lang) if "«" in key else None
    phrase = matched[1].strip()
    if not phrase or phrase in MATCH or phrase in INDEX or phrase in _PHRASES:
        return Routine("clarify", lang)
    if forget:
        return Routine("forget", lang, digest(phrase))
    op = INDEX.get(matched[2], MATCH.get(matched[2], ("", "")))[0]
    return Routine("remember", lang, digest(phrase) + ":" + op) if op in READ else Routine("clarify", lang)


def control(cmd: Routine) -> str:
    i = LANGUAGES.index(cmd.language)
    if cmd.operation == "clarify":
        return ("Indica quina operació vols fer i sobre quina font.", "Indica la operación y la fuente.",
                "Specify the operation and source.", "Précisez l’opération et la source.")[i]
    turn = active()
    if not turn or turn.operation != cmd.operation:
        return ""
    key, _, op = cmd.value.partition(":")
    with transaction() as db:
        if cmd.operation == "forget":
            db.execute("DELETE FROM agent_steps WHERE owner=? AND slot=?", (turn.scope.profile, "alias:" + key))
            return ("He oblidat l’expressió.", "He olvidado la expresión.", "Expression forgotten.", "Expression oubliée.")[i]
        if op not in READ:
            return ""
        put(db, turn.scope.profile, "alias:" + key, {"op": op, "lang": cmd.language}, 180 * DAY)
    return ("He desat l’expressió per a aquest perfil.", "He guardado la expresión para este perfil.",
            "Expression saved for this profile.", "Expression enregistrée pour ce profil.")[i]


def interpret(key: str, scope: Scope, refs: list[dict[str, Any]]) -> Routine | FormatCommand | None:
    key = key.replace("’", "'")
    key = re.sub(r"^(?:si us plau|por favor|please|s'il vous plait),? ", "", key)
    key = re.sub(r",? (?:si us plau|por favor|please|s'il vous plait)$", "", key)
    teaching = correction(key)
    if teaching:
        return teaching
    op, lang = MATCH.get(key, ("", ""))
    if not op and key.endswith("?") and MATCH.get(key[:-1], ("",))[0] in READ:
        op, lang = MATCH[key[:-1]]
    reused = False
    if not op:
        if not re.fullmatch(r"[\w '-]{2,64}", key):
            return None
        alias = load(scope.profile, "alias:" + digest(key))
        if alias.get("op") not in READ or alias.get("lang") not in LANGUAGES:
            return None
        op, lang, reused = alias["op"], alias["lang"], True
    if op == "repeat":
        last = load(scope.chat, "last")
        op, reused = last.get("op", ""), True
        if op not in READ and op not in COMMANDS and op != "numbered_bold":
            return Routine("clarify", lang)
    kind = "table" if op in {"rows", "count"} else "page"
    matches = [r for r in refs if r.get("type") == kind]
    ref = matches[0] if len(matches) == 1 and matches[0].get("id") and matches[0].get("ref") else {}
    if op in {"resume", "undo"}:
        item = load(scope.chat, "edit")
        page = item.get("page")
        if not page or item.get("kind") != ("edit" if op == "undo" else "sequence") or (matches and ref.get("ref") != page):
            return Routine("clarify", lang)
        if op == "undo":
            return Routine("undo", lang, ref={"ref": page})
        return FormatCommand(op, lang, page, True)
    if not ref:
        return Routine("clarify", lang)
    if op in READ:
        return Routine(op, lang, ref=ref, reused=reused)
    return FormatCommand(op, lang, ref["ref"], reused)
