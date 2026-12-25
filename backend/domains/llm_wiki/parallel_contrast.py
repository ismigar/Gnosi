"""Recognize narrow Spanish/Catalan discourse correspondences, with ordered arguments."""
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
import re
import unicodedata


_TRIAL: ContextVar[tuple[str, ...] | None] = ContextVar("parallel_contrasts", default=None)


@contextmanager
def bilingual_trial(headings: Sequence[str] = ()) -> Iterator[None]:
    token = _TRIAL.set(tuple(_fold(h) for h in headings))
    try:
        yield
    finally:
        _TRIAL.reset(token)


def trial_active() -> bool:
    return _TRIAL.get() is not None


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c) and c not in "\x02\xad")


# Cognates plus common predicate translations. Shared articles do not prove a correspondence.
_GROUPS = (
    "desarrollado desenvolupat desenvoluparen desenvolupar", "conservado conservaren conservat conservar",
    "aumentado augmentaren augmentat augmentar", "reducido reduiren reduit reduir",
    "ampliado ampliaren ampliat ampliar", "mejorado milloraren millorat millorar",
    "juzgar jutjar", "tomar prendre", "hacer fer actuar",
    "aprovechar aprofitar", "momento moment", "caso cas", "bien be rectamente rectament",
    "objetivo objectiu", "proyectos projectes", "humanos humans", "ideas idees",
    "criterios criteris", "opiniones opinions", "disparidades discrepancies discrepancia",
    "hombre home", "prudente prudent", "rey rei", "filosofo filosof", "platon plato", "sabe sap",
    "eclesiastico eclesiastica", "humanismo humanisme", "elementos elements", "muchos molts",
    "valores valors", "revoluciones revolucions", "eleccion eleccio", "comision comissio",
    "sistemas sistemes", "locales locals", "sociales socials", "regionales regionals",
    "heredero hereu", "derechos drets", "justa justicia", "conviene conve",
    "decision decidir", "garantiza garanteix", "estadounidense nord-americana",
    "diferencias diferencies diferencia", "hacemos fem", "narramos expliquem narrem",
    "acciones accions actes", "datos dades", "hechos fets", "rechazar descartar rebutjar",
    "validez validesa", "afirmaciones afirmacions tesis",
)
_STEMS = {word: group.split()[0] for group in _GROUPS for word in group.split()}


# Articles can vary across languages. Keep case markers, conjunctions and
# possessives so the same nouns cannot be attached to a different predicate.
_ARTICLES = frozenset("el els l la les los las".split())
_CONNECTORS = {"y": "i", "su": "seu", "del": "de", "dels": "de"}


def _anchors(text: str) -> list[str]:
    return [_CONNECTORS.get(w, _STEMS.get(w, w)) for w in re.findall(r"[^\W_]+(?:-[^\W_]+)*|[^\w\s]|_", text.strip().removesuffix("."))
            if w not in _ARTICLES]


def _aligned(source: str, target: str, minimum: int) -> bool:
    left, right = _anchors(source), _anchors(target)
    # Matching only a subsequence could drop a restriction from either side.
    return len(set(right)) >= minimum and left == right


def _preamble(prefix: str, clauses: Sequence[str]) -> bool:
    # A preceding contrast separated by a colon requires its own independent evidence.
    if not prefix:
        return True
    lead, sep, rest = prefix.partition(", ")
    if not sep or not lead.startswith(("acabada ", "acabat ")):
        return False
    for clause in clauses:
        original = _fold(clause)
        head, boundary, tail = original.partition(" tras el fin ")
        if (boundary and head.count(" no ") == rest.count(" no ") == 2
                and _aligned(head, rest.replace(" simplement ", " ").replace(" esdevingue ", " "), 2)
                and _aligned(tail, lead.split(" ", 1)[1], 2)):
            return True
    return False


def _addition(source: str, target: str, clauses: Sequence[str]) -> bool:
    # Negative concord in "no solo ... sino que" does not impose exclusivity.
    pair = re.fullmatch(r"(.+?) no solo (?:se )?han (\w+), sino que (?:incluso )?(?:se )?han (\w+)(.*)", source)
    if not pair:
        return False
    # Allow a bare coordinated assertion or a comparative continuation.
    if pair[4].strip(" .") and not pair[4].startswith((" mas que ", " menos que ")):
        return False
    # Compare the actual coordinated verbs in order. Never infer a missing second action.
    first, second = (_STEMS.get(pair[i]) for i in (2, 3))
    if first not in {"conservado", "desarrollado", "aumentado", "reducido", "ampliado", "mejorado"}:
        return False
    if second not in {"conservado", "desarrollado", "aumentado", "reducido", "ampliado", "mejorado"} or first == second:
        return False
    for match in re.finditer(r"\b(\w+) i (\w+)\b", target):
        if (_STEMS.get(match[1]), _STEMS.get(match[2])) != (first, second):
            continue
        lead, tail = target[:match.start()], target[match.end():]
        prefix, _, lead = lead.rpartition(":")
        if not _preamble(prefix, clauses):
            continue
        if re.search(r"\b(?:no|mai|sense|ni)\b", lead + tail):
            continue
        subject, sep, obj = pair[1].partition(", ")
        # Spanish can introduce the topic with "en". Catalan uses the
        # periphrastic past immediately before the two coordinated verbs.
        if (sep and _aligned(subject.removeprefix("en "), lead.rstrip().removesuffix(" va"), 2) and _aligned(obj + " " + pair[4], tail, 2)
                and len(re.findall(r"\bno\b", source)) == 1):
            return True
    return False


def _concession(source: str, target: str) -> bool:
    # Preserve the topic before the concession, the limited object and the additional predicates.
    src = re.fullmatch(r"(.+), si bien (.+?) no es solo (.+?): (.+)", source)
    dst = re.fullmatch(r"(.+), pero (.+?) no es limita (?:a |al )(.+?): (.+)", target)
    if not src or not dst or len(re.findall(r"\bno\b", source)) != 1 or len(re.findall(r"\bno\b", target)) != 1:
        return False
    if re.search(r"\b(?:mai|sense|ni|tampoc|nunca|jamas)\b", target):
        return False
    topic = dst[1]
    for heading in _TRIAL.get() or ():
        if topic.startswith(heading + " presenta "):
            topic = topic[len(heading + " presenta "):]
            break
    return (_aligned(src[1], topic, 3) and _aligned(src[2], dst[2], 1)
            and _aligned(src[3], dst[3], 1) and _aligned(src[4], dst[4], 3))


def _qualification(source: str, target: str) -> bool:
    # Compare premise, non-rejection, object and the explicitly rejected scope separately.
    src = re.fullmatch(r"si se tien(?:e|en) en cuenta (.+?), no podemos (\w+) de plano (.+?) "
                       r"\(aunque si (.+?)\)\.?", source)
    dst = re.fullmatch(r"(.+?) impedeix (\w+) del tot (.+?), pero en (\w+) (.+?)\.?", target)
    if not src or not dst or len(re.findall(r"\bno\b", source)) != 1 or re.search(r"\b(?:no|mai|sense|ni)\b", target):
        return False
    if not (_STEMS.get(src[2]) == _STEMS.get(dst[2]) == "rechazar" and dst[4] in {"rebutja", "descarta"}):
        return False
    # The Spanish tail may point back to the same noun with a demonstrative.
    scope = _anchors(src[4])
    translated = _anchors(dst[5])
    subject = _anchors(src[3])
    if len(translated) != 2 or not subject:
        return False
    if scope != translated and scope != [*translated, "de", "esas", subject[0]]:
        return False
    return _aligned(src[1], dst[1], 3) and _aligned(src[3], dst[3], 3)


def preserves_contrast(source: str, claim: str, clauses: Sequence[str] = ()) -> bool:
    """Only for non-numeric bilingual clauses. Other gates still apply independently."""
    if not trial_active() or max(len(source), len(claim)) > 1200:
        return False
    without_notes = re.sub(r"(?<=[a-z]\.)\d+ (?=[A-Z])", " ", source)
    if re.search(r"\d|[%<>]", claim + without_notes):
        return False
    # Keep genuine conditions and nested restrictions on the strict path.
    if re.search(r"\b(?:si|nomes|unicament|excepte|tret|sempre que|solament|llevat|sols)\b", _fold(claim)):
        return False
    if re.search(r"\b(?:except\w*|salvo|siempre que|solamente|sin|nunca|ni)\b", _fold(source)):
        return False
    s, t = _fold(source), _fold(claim)
    if re.search(r"\b(?:cuando|quan|hasta|fins|salvo|segun|unless|sauf|except\w*|condicion|condicio|"
                 r"a menos que|a no ser que|sempre|siempre|mentre|mientras|subjecte|sujeto|tret|depen\w*)\b", s + " " + t):
        return False
    if len(re.findall(r"\bsi\b", source.casefold())) > 1 or s.count("solo") > 1:
        return False
    if "no solo" in s and not re.search(r"\bsi\b", s):
        return _addition(s, t, clauses)
    if ", si bien " in s:
        return _concession(s, t)
    return ("aunque sí " in source.casefold() and not re.search(r"\bsolo\b", s)
            and _qualification(s, t))

def preserved_compound(source: str, claim: str) -> bool:
    """A borrowed English technical noun (e.g. read-only memory) retains its modifier."""
    from .claim_alignment import CONDITION

    if not trial_active() or len(CONDITION.findall(source)) != 1 or len(CONDITION.findall(claim)) != 1:
        return False
    if re.search(r"\b(?:not|no|never|without|sense|unless|except|if|may|might|could|can|cannot)\b|\d", source+" "+claim, re.I):
        return False
    # A shared noun phrase cannot justify a separate qualifier on either side.
    noun = r"([a-z]+-only [a-z]+ (?:system|model|interface|protocol|network|device))s?[.!]?"
    left = re.fullmatch(r"(?:In particular, )?[Ww]e (define|deﬁne|formalize) (?:an? |the )?" + noun, source.strip())
    right = re.fullmatch(r"(?:Els autors )?(defineixen|formalitzen|Definim|Formalitzem) (?:els |el |un |uns )?"
                         + noun, claim.strip())
    if not left or not right or left[2] != right[2]:
        return False
    return (left[1] == "formalize") == right[1].casefold().startswith("formalitz")
