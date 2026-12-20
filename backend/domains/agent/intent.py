"""Deterministic multilingual intent and authorization classification."""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

from backend.domains.agent.write_intent import (
    _explicit_brain_write_tool_names,
    _mask_quoted_text,
    _reader_context_analysis_requested,
)

AUTO_SIMPLE_KEYWORDS = {
    "resumen",
    "resume",
    "traduce",
    "translate",
    "corrige",
    "fix",
    "explica",
    "explain",
    "titulo",
    "title",
    "idea",
    "ideas",
    "email",
    "tweet",
}


AUTO_COMPLEX_KEYWORDS = {
    "arquitectura",
    "architecture",
    "refactor",
    "debug",
    "analiza",
    "analyze",
    "investiga",
    "plan",
    "diseña",
    "design",
    "migración",
    "migration",
    "seguridad",
    "security",
    "sql",
    "backend",
    "frontend",
    "api",
    "performance",
    "rendimiento",
}


def _obvious_route(message: str, has_context: bool = False) -> Optional[str]:
    """Route obvious requests without paying for a supervisor model call."""
    text = (message or "").strip().lower()
    if not text:
        return "General"
    has_mention = "@[" in text or "selected mentions context:" in text
    table_action = any(
        word in text
        for word in (
            "table",
            "tables",
            "taula",
            "taules",
            "tabla",
            "tablas",
        )
    ) and any(
        word in text
        for word in (
            "replace",
            "replaces",
            "reemplaza",
            "reemplazar",
            "substitueix",
            "substituir",
            "actualitza",
            "actualizar",
            "update",
            "actualitza",
            "títol",
            "títols",
            "titulo",
            "títulos",
            "title",
            "titles",
            "fila",
            "files",
            "row",
            "rows",
            "registre",
            "registres",
        )
    )
    tool_intent = any(
        word in text
        for word in (
            "calendar",
            "calendari",
            "calendario",
            "meeting",
            "reunió",
            "reunion",
            "reuniones",
            "mail",
            "email",
            "correu",
            "correo",
            "notion",
            "zotero",
            "weather",
            "temps",
            "tiempo",
            "search",
            "cerca",
            "busca",
            "find",
        )
    )
    if (
        has_mention
        or table_action
        or tool_intent
        or (
            has_context
            and any(
                word in text
                for word in (
                    "document",
                    "documento",
                    "documentació",
                    "nota",
                    "pdf",
                    "vault",
                    "font",
                    "source",
                    "dades",
                    "datos",
                )
            )
        )
    ):
        return "Brain"
    if any(
        word in text
        for word in (
            "code",
            "codi",
            "código",
            "python",
            "typescript",
            "javascript",
            "bug",
            "error",
            "test",
            "api",
            "backend",
            "frontend",
        )
    ):
        return "Coder"
    if text.startswith(
        (
            "hola",
            "hello",
            "hi",
            "bon dia",
            "gràcies",
            "gracias",
            "merci",
            "explica",
            "explain",
            "resume",
            "resum",
            "traduce",
            "tradueix",
        )
    ):
        return "General"
    return None


def _normalized_request_text(message: str) -> str:
    """Normalize multilingual request text for deterministic routing only."""
    decomposed = unicodedata.normalize("NFKD", str(message or "").casefold())
    return " ".join(
        re.sub(
            r"[^a-z0-9]+",
            " ",
            "".join(character for character in decomposed if not unicodedata.combining(character)),
        ).split()
    )


_FORMATTING_LIST_PHRASES = re.compile(
    r"\b(?:"
    r"(?:numbered|ordered|unordered|bulleted?|bullet)\s+lists?"
    r"|(?:llista|lista|liste)s?\s+(?:numerad[ae]s?|ordenad[ae]s?|no\s+ordenad[ae]s?|"
    r"non\s+ordonnees?|numerotees?|amb\s+vinyetes|con\s+vinetas|a\s+puces|"
    r"de\s+punts|de\s+puntos)"
    r"|(?:numera|renumera|ordena|reordena|formata|formatea|formate|format|"
    r"number|renumber|reorder)\s+(?:la|aquesta|esta|this|the|cette)\s+"
    r"(?:llista|lista|list|liste)s?"
    r")\b"
)


def _without_formatting_list_phrases(text: str) -> str:
    """Mask Markdown/prose list formatting phrases so they do not trigger inventory scans."""
    return " ".join(_FORMATTING_LIST_PHRASES.sub(" ", text).split())


def _inventory_or_lookup_mode(text: str) -> str:
    from backend.domains.agent.table_schema import schema_request_arguments
    if schema_request_arguments(text) is not None:
        return "inventory"
    search_text = _without_formatting_list_phrases(text)
    record_terms = re.search(
        r"\b(?:registre|registres|registro|registros|record|records|"
        r"recurs|recursos|resource|resources|ressource|ressources|"
        r"font|fonts|fuente|fuentes|source|sources|"
        r"nota|notes|notas|article|articles|articulo|articulos|"
        r"tasca|tasques|tarea|tareas|task|tasks|"
        r"projecte|projectes|proyecto|proyectos|project|projects|"
        r"area|areas|arees|pagina|pagines|paginas|page|pages|"
        r"taula|taules|tabla|tablas|table|tables|fila|files|row|rows)\b",
        search_text,
    )
    inventory_signal = re.search(
        r"\b(?:quin|quina|quins|quines|que|which|what|combien|quels|quelles|"
        r"quant|quants|quantes|cuanto|cuantos|cuantas|how many|count|total|"
        r"tot|tots|totes|todo|todos|todas|tous|toutes|all|every|entire|"
        r"llista|llistar|lista|listar|list|liste|lister|enumera|enumerate|"
        r"troba|cerca|busca|find|search|trouve|cherche)\b",
        search_text,
    )
    age_lookup = re.search(
        r"\b(?:quants anys te|cuantos anos tiene|how old is|quel age a)\b",
        search_text,
    )
    strong_inventory_operation = re.search(
        r"\b(?:llista|llistar|lista|listar|list|liste|lister|enumera|enumerate|"
        r"quants|quantes|cuantos|cuantas|how many|count|combien|"
        r"troba tots|troba totes|busca todos|busca todas|find all|search all|"
        r"what do i have|mostra(?: m)?|ensenya(?: m)?|muestra(?: me)?|"
        r"show(?: me)?|display|dona(?: m)?|dame|give(?: me)?|"
        r"affiche(?: moi)?)\b"
        r"|\b(?:quins|quines)\b.{0,64}\btinc\b"
        r"|\bque\b.{0,64}\btengo\b"
        r"|\bwhich\b.{0,64}\bdo i have\b"
        r"|\b(?:quels|quelles)\b.{0,64}\bai je\b",
        search_text,
    )
    if age_lookup:
        return "lookup"
    if re.match(
        r"^(?:com\s+(?:puc|podria|es\s+pot|cal)|"
        r"como\s+(?:puedo|podria|se\s+puede)|"
        r"how\s+(?:to|do\s+i|can\s+i|could\s+i|should\s+i)|"
        r"comment\s+(?:puis\s+je|peut\s+on|faire))\b",
        text,
    ):
        return "lookup"
    if strong_inventory_operation:
        asks_how = re.search(
            r"\b(?:mostra|ensenya|muestra|show|display|dona|dame|give|"
            r"affiche)\b.{0,24}\b(?:com|como|how|comment)\b",
            text,
        )
        return "lookup" if asks_how and not record_terms else "inventory"
    integration = re.search(
        r"\b(?:notion|zotero|mail|email|correu|correo|calendar|calendari|"
        r"calendario|contact|contacte|contacto|reader|weather|meteo|web|"
        r"internet)\b",
        text,
    )
    if integration and inventory_signal:
        return "lookup"
    if record_terms and inventory_signal:
        return "inventory"
    if re.search(
        r"\b(?:qui|que|quin|quan|on|com|who|what|when|where|how|"
        r"quien|cuando|donde|como|quel|quelle|quand|ou|comment|"
        r"troba|cerca|busca|find|search|trouve|cherche)\b",
        text,
    ):
        return "lookup"
    return "conversation"


def request_disallows_tools(message: str) -> bool:
    """Respect explicit tool restrictions outside quoted source material."""
    unquoted = re.sub(r'"[^"\n]*"|«[^»]*»|`[^`]*`', " ", str(message or ""))
    text = _normalized_request_text(unquoted)
    return bool(re.search(
        r"\b(?:no (?:utilitzis|utilitzeu|utilitzar|utilices|utilice|uses|usar) "
        r"(?:cap )?(?:eines|herramientas)|sense (?:utilitzar )?eines|"
        r"sin (?:usar )?herramientas|do not use (?:any )?tools|"
        r"don t use (?:any )?tools|without tools|no tools|"
        r"n utilise (?:aucun outil|pas d outils)|sans outils)\b",
        text,
    ))


_ACTION_CLAUSE_SPLIT_RE = re.compile(r"[.!?\n;]+")

_ACTION_NEGATION_PREFIX_RE = re.compile(
    r"^(?:(?:si us plau|por favor|please|s il vous plait)\s+)?"
    r"(?:(?:do not|don t|never|not|no|mai|nunca|jamais|ne)\b|"
    r"n\s+(?=[a-z]+.*\b(?:pas|jamais|plus|rien|aucun|aucune)\b))"
)

_ACTION_DENIAL_CLAUSE_RE = re.compile(
    r"^(?:(?:pero|but|mais|si us plau|por favor|please|s il vous plait|"
    r"actually|realment|realmente|vraiment)\s+)*"
    r"(?:(?:do not|don t|never|not|no|mai|nunca|jamais|ne)\b|"
    r"n\s+(?=[a-z]+.*\b(?:pas|jamais|plus|rien|aucun|aucune)\b))"
)

_ACTION_DENIAL_SEGMENT_SPLIT_RE = re.compile(r"[,—–]|\s-\s")

_ACTION_SCOPE_EXPANSION_RE = re.compile(
    r"^(?:no\s+(?:nomes|solo|solament|solamente)|not\s+(?:just|only)|pas\s+(?:seulement|uniquement))\b"
)

_ACTION_DENIAL_SUFFIX_RE = re.compile(
    r"\b(?:pero|but|mais)\s+(?:(?:si us plau|por favor|please|s il vous plait)\s+)?"
    r"(?:(?:do not|don t|never|not|no|mai|nunca|jamais|sense|sin|sans|ne)\b|"
    r"n\s+[a-z]+.*\b(?:pas|jamais|plus|rien|aucun|aucune)\b)"
    r"|\b(?:do not|don t)\s+actually\b"
    r"|\bwithout\s+(?:actually\s+)?(?:modifying|changing|editing|touching|updating|deleting|applying|saving|doing)\b"
    r"|\b(?:sense|sin|sans)\s+(?:(?:rien|res|nada)\s+)?"
    r"(?:tocar|modificar|canviar|cambiar|editar|aplicar|desar|guardar|"
    r"modifier|changer|toucher|appliquer|enregistrer|fer|hacer|faire)\b"
)

_ACTION_LOCAL_NEGATION_RE = re.compile(
    r"(?:^|\b)(?:do not|cannot|[a-z]+n t|never|not|no|mai|nunca|jamais|sans|sense|sin|ne|n)\s+"
    r"(?:(?:actually|realment|realmente|vraiment|la|le|les|lo|los|las|els|el|en|hi|li|ls|cap|ningun|ninguna|aucun|aucune)\s+){0,3}$"
)

_ACTION_META_CONTEXT_RE = re.compile(
    r"\b(?:"
    r"com\s+(?:puc|podria|es\s+pot|cal|funciona)|"
    r"como\s+(?:puedo|podria|se\s+puede|funciona)|"
    r"how\s+(?:to|do\s+i|can\s+i|could\s+i|would\s+i|should\s+i)|"
    r"comment\s+(?:puis\s+je|peut\s+on|faire|[a-z]+er\b)|"
    r"com\s+(?:aplicar|posar|editar|modificar|crear|eliminar|actualitzar|etiquetar|organitzar|arxivar)\b|"
    r"como\s+(?:aplicar|poner|editar|modificar|crear|eliminar|actualizar|etiquetar|organizar|archivar)\b|"
    r"(?:mostra|ensenya|muestra|show|display|dona|dame|give|affiche|tell)"
    r"(?:\s+(?:m|me|moi))?\s+(?:com|como|how|comment)\b|"
    r"(?:explica|explain|explique|analitza|analiza|analyze|analyse)\b|"
    r"(?:per\s+que|por\s+que|why|que\s+significa|what\s+does|"
    r"what\s+happens|what\s+would\s+happen|que\s+passaria|que\s+pasaria|"
    r"que\s+se\s+passerait)\b|"
    r"(?:can|could)\s+(?:this|the)\s+agent\b|"
    r"(?:pot|puede)\s+(?:aquest|este|el|l)\s*agent(?:e)?\b|"
    r"(?:est\s+ce\s+qu(?:e)?|l\s+agent\s+peut\s+il)\b|"
    r"(?:abans\s+(?:que|de|d)|antes\s+de|before\s+you|avant\s+(?:de|d))\b|"
    r"(?:can\s+(?:i|we)|could\s+(?:i|we)|may\s+(?:i|we)|should\s+(?:i|we)|"
    r"did\s+(?:i|you|we)|do\s+(?:i|we)\s+(?:need|have)\s+to|"
    r"ai\s+je|dois\s+je|devrais\s+je|faut\s+il|hauria\s+d|deberia)\b|"
    r"(?:is\s+it\s+possible|es\s+possible|es\s+posible|est\s+il\s+possible)\b|"
    r"(?:if\s+(?:i|you|we)|si\s+(?:jo|tu|yo|je|j|on|vous|nosaltres|nosotros))\b|"
    r"(?:don\s+t\s+know\s+how|no\s+se\s+com|no\s+se\s+como|je\s+ne\s+sais\s+pas\s+comment)\b"
    r")"
)

_ACTION_QUESTION_START_RE = re.compile(
    r"^(?:quin|quina|quins|quines|que|qui|on|quan|com|quants|quantes|"
    r"cual|cuales|quien|quienes|donde|cuando|como|cuanto|cuantos|cuantas|"
    r"which|what|who|where|when|how|whose|would|"
    r"quel|quelle|quels|quelles|ou|quand|comment|combien|"
    r"puc|puedo|puis\s+je|em\s+pots|puedes|peux\s+tu|can\s+you|could\s+you|"
    r"he\s+d|hauria\s+d|cal|debo|deberia|tengo\s+que)\b"
)

_READ_OR_ANALYSIS_LEAD_RE = re.compile(
    r"^(?:(?:si us plau|por favor|please|s il vous plait)\s+)?"
    r"(?:llista|llistar|lista|listar|list|liste|lister|enumera|enumerate|"
    r"mostra|ensenya|muestra|show|display|dona|dame|give|affiche|montre|montrer|"
    r"troba|cerca|busca|find|search|trouve|cherche|"
    r"resumeix|resum|resume|summari[sz]e|synthese|sintetitza|sintetiza|"
    r"compara|compare|analitza|analiza|analyze|analyse|"
    r"explica|explain|explique|interpreta|interpret)\b"
)

_COORDINATED_IMPERATIVE_SPLIT_RE = re.compile(
    r"\b(?:i|y|and|et|then|despres|despues|luego|puis|ensuite)\b"
)

_ACTION_UNAMBIGUOUS_VERB_RE = re.compile(
    r"\b(?:"
    # Destructive / lifecycle
    r"delete|remove|restore|"
    r"elimina(?:r|s|i|is|lo|la|los|las)?|esborra(?:r|s|i|is)?|"
    r"borra(?:r|s|lo|la|los|las)?|arxiva(?:r|s|i|is)?|archiva(?:r|s)?|"
    r"restaura(?:r|s|i|is)?|buidar|vaciar|supprime(?:r|z)?|restaure(?:r|z)?|vider|"
    # Communication / scheduling
    r"send|publish|schedule|invite|"
    r"envia(?:r|s|i|is|le|les|lo|la)?|manda(?:r|s|le|les)?|"
    r"publica(?:r|s|i|is)?|programar|convida(?:r|s|i|is)?|invita(?:r|s)?|"
    r"envoie(?:r|z)?|publie(?:r|z)?|planifie(?:r|z)?|invite(?:r|z)?|"
    # Create / add / write / save
    r"create|add|append|insert|write|save|"
    r"crea(?:r|s|i|is|le|les)?|afegeix(?:i|is)?|afegir|"
    r"anad(?:e|ir|ele|eles|elo|ela)?|agrega(?:r|s|le|les)?|"
    r"escriu(?:re)?|escribe|escribir|desa(?:r|s|i|is)?|"
    r"guarda(?:r|s|lo|la)?|redacta(?:r|s|i|is)?|"
    r"cree(?:r|z)?|ajoute(?:r|z)?|ecris|ecrire|enregistre(?:r|z)?|redige(?:r|z)?|"
    # Apply / assign / put / organize / transform
    r"apply|assign|untag|uncheck|unpin|rename|move|reformat|"
    r"renumber|reorder|organize|organise|convert|cleanup|merge|split|"
    r"unlink|populate|strip|migrate|refactor|restructure|"
    r"aplica(?:r|s|i|is|le|les|lo|la|los|las)?|applique(?:r|z)?|"
    r"assigna(?:r|s|i|is)?|asigna(?:r|s|le|les)?|attribue(?:r|z)?|"
    r"posa(?:r|s|i|is)?|pon(?:er|le|les|lo|la|los|las)?|mets|mettre|"
    r"definis|definir|definissez|"
    r"actualitza(?:r|s|i|is)?|actualiza(?:r|s|le|les)?|"
    r"edita(?:r|s|i|is)?|edite(?:r|z)?|"
    r"modifica(?:r|s|i|is)?|modifie(?:r|z)?|"
    r"canvi(?:a|ar|i|is|eu)?|cambi(?:a|ar|e|es|ale|ales)?|"
    r"substitueix(?:i|is)?|substituir|reemplaza(?:r|s)?|remplace(?:r|z)?|"
    r"reanomena(?:r|s|i|is)?|renombra(?:r|s)?|renomme(?:r|z)?|"
    r"mou(?:re)?|mueve|mover|deplace(?:r|z)?|"
    r"duplica(?:r|s|i|is)?|duplique(?:r|z)?|"
    r"formata(?:r|s|i|is)?|formatea(?:r|s)?|formate(?:r|z)?|"
    r"numera(?:r|s|i|is)?|renumera(?:r|s|i|is)?|numerote(?:r|z)?|"
    r"ordena(?:r|s|i|is)?|reordena(?:r|s|i|is)?|trie(?:r|z)?|"
    r"organitza(?:r|s|i|is)?|organiza(?:r|s)?|organise(?:r|z)?|"
    r"converteix(?:i|is)?|convertir|convierte|convertis|"
    r"neteja(?:r|s|i|is)?|limpia(?:r|s)?|nettoie|nettoyer|"
    r"corregeix(?:i|is)?|corregir|corrige|corriges|"
    r"fusiona(?:r|s|i|is)?|fusionne(?:r|z)?|combina(?:r|s|i|is)?|combine(?:r|z)?|"
    r"separa(?:r|s|i|is)?|divideix|dividir|divide|divise(?:r|z)?|"
    r"vincula(?:r|s|i|is)?|enllaca(?:r|s|i|is)?|enlaza(?:r|s)?|"
    r"omple|omplir|emplena(?:r|s|i|is)?|rellena(?:r|s)?|remplis|remplir|"
    r"treu(?:re)?|quita(?:r|s)?|retira(?:r|s)?|retire(?:r|z)?|"
    r"deixa(?:r|s|i|is)?|deja(?:r|s)?|laisse(?:r|z)?|"
    r"sincronitza(?:r|s|i|is)?|sincroniza(?:r|s)?|migra(?:r|s)?|"
    r"reestructura(?:r|s|i|is)?|termine(?:r|z)?"
    r")\b"
)

_ACTION_CLAUSE_INITIAL_VERB_RE = re.compile(
    r"^(?:(?:si us plau|por favor|please|s il vous plait)\s+)?"
    r"(?:empty|buida|vacia|vide|completa|duplicate|programa|store|number)\b"
)

_ACTION_NOUN_GUARD_RE = re.compile(
    r"(?<!\bthe\s)(?<!\ba\s)(?<!\ban\s)(?<!\bmy\s)(?<!\bthis\s)(?<!\bthat\s)"
    r"(?<!\btheir\s)(?<!\bits\s)(?<!\byour\s)(?<!\bour\s)(?<!\bhis\s)(?<!\bher\s)"
    r"(?<!\bwith\s)(?<!\bof\s)(?<!\bto\s)(?<!\bin\s)(?<!\bon\s)(?<!\bfor\s)"
    r"(?<!\bfrom\s)(?<!\babout\s)(?<!\ball\s)(?<!\bevery\s)(?<!\bno\s)(?<!\bany\s)"
    r"(?<!\bel\s)(?<!\bla\s)(?<!\bels\s)(?<!\bles\s)(?<!\bl\s)"
    r"(?<!\bseu\s)(?<!\bseva\s)(?<!\bseus\s)(?<!\bseves\s)(?<!\bsu\s)(?<!\bsus\s)"
    r"(?<!\bson\s)(?<!\bsa\s)(?<!\bses\s)(?<!\bleur\s)(?<!\bleurs\s)"
    r"(?<!\bun\s)(?<!\buna\s)(?<!\buns\s)(?<!\bunes\s)(?<!\bcap\s)"
    r"(?<!\bdel\s)(?<!\bdels\s)(?<!\bamb\s)(?<!\bde\s)(?<!\ben\s)(?<!\bper\s)"
    r"(?<!\bpor\s)(?<!\bpara\s)"
    r"(?<!\blos\s)(?<!\blas\s)(?<!\bcon\s)(?<!\ble\s)(?<!\bdes\s)(?<!\bdu\s)"
    r"(?<!\bavec\s)(?<!\bpour\s)(?<!\bningun\s)(?<!\bninguna\s)(?<!\baucun\s)(?<!\baucune\s)"
    r"\b(?:"
    r"update|edit|modify|change|replace|archive|set|put|tag|mark|complete|completar|"
    r"copy|format|sort|clean|fix|link|fill|draft|pin|star|flag|sync|"
    r"etiqueta(?:r|s|i|is)?|marca(?:r|s|i|is|le|les|lo|la|los|las)?|"
    r"marque(?:r|z)?|copia(?:r|s|i|is)?|copie(?:r|z)?"
    r")\b"
)


def _has_affirmative_action_verb(segment: str) -> bool:
    if _ACTION_CLAUSE_INITIAL_VERB_RE.match(segment):
        return True
    for pattern in (_ACTION_UNAMBIGUOUS_VERB_RE, _ACTION_NOUN_GUARD_RE):
        for match in pattern.finditer(segment):
            before = segment[max(0, match.start() - 48):match.start()]
            if not _ACTION_LOCAL_NEGATION_RE.search(before):
                return True
    return False


def _is_action_order(message: str) -> bool:
    """Recognize affirmative natural-language action orders across clauses."""
    masked = _mask_quoted_text(str(message or ""))
    normalized_full = _normalized_request_text(masked)
    if (
        not normalized_full
        or re.search(r"\b(?:you\s+|^\s*)(?:cannot|[a-z]+n't)\b", masked, re.IGNORECASE)
        or _ACTION_META_CONTEXT_RE.search(normalized_full)
        or _ACTION_NEGATION_PREFIX_RE.match(normalized_full)
        or _ACTION_DENIAL_SUFFIX_RE.search(normalized_full)
    ):
        return False
    raw_clauses = [raw for raw in _ACTION_CLAUSE_SPLIT_RE.split(masked) if raw.strip()]
    normalized_clauses = [_normalized_request_text(raw) for raw in raw_clauses]
    for raw in raw_clauses:
        for segment in _ACTION_DENIAL_SEGMENT_SPLIT_RE.split(raw):
            normalized_segment = _normalized_request_text(segment)
            if (
                normalized_segment
                and not _ACTION_SCOPE_EXPANSION_RE.match(normalized_segment)
                and _ACTION_DENIAL_CLAUSE_RE.match(normalized_segment)
            ):
                return False
    for clause in normalized_clauses:
        if not clause:
            continue
        if _ACTION_QUESTION_START_RE.match(clause):
            continue
        if _READ_OR_ANALYSIS_LEAD_RE.match(clause):
            parts = _COORDINATED_IMPERATIVE_SPLIT_RE.split(clause)
            for tail in parts[1:]:
                tail_clean = tail.strip()
                if (
                    tail_clean
                    and not _ACTION_NEGATION_PREFIX_RE.match(tail_clean)
                    and not _READ_OR_ANALYSIS_LEAD_RE.match(tail_clean)
                    and _has_affirmative_action_verb(tail_clean)
                ):
                    return True
            continue
        if _has_affirmative_action_verb(clause):
            return True
    return False


def _request_mode(message: str) -> str:
    """Classify the operation independently from the request's subject."""
    text = _normalized_request_text(message)
    if request_disallows_tools(message):
        return "conversation"
    if not text:
        return "conversation"
    if _reader_context_analysis_requested(message):
        return "analysis"
    if _explicit_brain_write_tool_names(message) or _is_action_order(message):
        return "action"
    if re.search(
        r"\b(?:quins|quines|cuales|which|llista|lista|list|tots|totes|"
        r"todos|todas|all)\b.{0,80}\b(?:contenen|contienen|contain|contains|"
        r"mencionen|mencionan|mention|parlen|parlent|hablan|discuss)\b",
        text,
    ):
        return "inventory"
    if re.search(
        r"\b(?:analitza|analitzar|analiza|analizar|analyze|analyse|"
        r"resumeix|resum|resume|summari[sz]e|synthese|sintetitza|sintetiza|"
        r"compara|compare|classifica|clasifica|classify|"
        r"explica|explain|explique|interpreta|interpret|"
        r"diu|diuen|dice|dicen|say|says|parlent|cont[eé]nen|contienen|contain|contains|"
        r"tendencies|tendencias|trends|themes|temes|temas|"
        r"connexions|conexiones|connections|relations|"
        r"idees principals|ideas principales|main ideas|pros and cons)\b",
        text,
    ):
        return "analysis"
    if re.match(r"^(?:hola|hello|hi|bon dia|bona tarda|bona nit|salut|bonjour)\b", text) and (
        len(text.split()) <= 6
    ):
        return "conversation"
    return _inventory_or_lookup_mode(text)
