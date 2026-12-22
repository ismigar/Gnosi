"""Recognize narrow Spanish/Catalan discourse correspondences, with ordered arguments."""
from contextlib import contextmanager
from contextvars import ContextVar
import re
import unicodedata


_TRIAL = ContextVar("parallel_contrasts", default=False)


@contextmanager
def bilingual_trial():
    token = _TRIAL.set(True)
    try:
        yield
    finally:
        _TRIAL.reset(token)


def trial_active() -> bool:
    return _TRIAL.get()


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
    "objetivo objectiu", "proyectos projectes", "humanos humans", "ideas idees", "criterios criteris", "opiniones opinions", "disparidades discrepancies discrepancia",
    "diferencias diferencies diferencia", "hacemos fem", "narramos expliquem narrem",
    "acciones accions actes", "datos dades", "hechos fets", "rechazar descartar rebutjar",
    "validez validesa", "afirmaciones afirmacions tesis",
)
_STEMS = {word: group.split()[0] for group in _GROUPS for word in group.split()}


def _anchors(text: str) -> list[str]:
    return [_STEMS.get(w, w[:5]) for w in re.findall("[a-z]+", text)
            if w in _STEMS or (len(w) >= 5 and w not in {
                "aunque", "entre", "sobre", "tambien", "cuando", "incluso", "molts", "muchos", "siempre",
            })]


def _aligned(source: str, target: str, minimum: int) -> bool:
    left, right = _anchors(source), _anchors(target)
    common = set(left) & set(right)
    def ordered(seq):
        return list(dict.fromkeys(v for v in seq if v in common))
    return len(common) >= minimum and ordered(left) == ordered(right)


def _addition(source: str, target: str) -> bool:
    # Negative concord in "no solo ... sino que" does not impose exclusivity.
    pair = re.fullmatch(r"(.+?) no solo (?:se )?han (\w+), sino que (?:incluso )?(?:se )?han (\w+)(.*)", source)
    if not pair:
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
        if re.search(r"\b(?:no|mai|sense|ni)\b", lead.rsplit(":", 1)[-1] + tail):
            continue
        subject, sep, obj = pair[1].partition(", ")
        if (sep and _aligned(subject, lead.rsplit(":", 1)[-1], 2) and _aligned(obj, tail, 2)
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
    return all(_aligned(src[i], dst[i], count) for i, count in enumerate((3, 1, 1, 3), 1))


def _qualification(source: str, target: str) -> bool:
    # Compare premise, non-rejection, object and the explicitly rejected scope separately.
    src = re.fullmatch(r"si se tien(?:e|en) en cuenta (.+?), no podemos (\w+) de plano (.+?) "
                       r"\(aunque si (.+?)\)\.?", source)
    dst = re.fullmatch(r"(.+?) impedeix (\w+) del tot (.+?), pero en (\w+) (.+?)\.?", target)
    if not src or not dst or len(re.findall(r"\bno\b", source)) != 1 or re.search(r"\b(?:no|mai|sense|ni)\b", target):
        return False
    if not (_STEMS.get(src[2]) == _STEMS.get(dst[2]) == "rechazar" and dst[4] in {"rebutja", "descarta"}):
        return False
    return (_aligned(src[1], dst[1], 3) and _aligned(src[3], dst[3], 3)
            and _anchors(src[4])[:2] == _anchors(dst[5]) and len(_anchors(dst[5])) == 2)


def preserves_contrast(source: str, claim: str) -> bool:
    """Only for non-numeric bilingual clauses. Other gates still apply independently."""
    if not _TRIAL.get() or max(len(source), len(claim)) > 1200:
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
    if len(re.findall(r"\bsi\b", source.casefold())) > 1 or s.count("solo") > 1:
        return False
    if "no solo" in s and not re.search(r"\bsi\b", s):
        return _addition(s, t)
    if ", si bien " in s:
        return _concession(s, t)
    return ("aunque sí " in source.casefold() and not re.search(r"\bsolo\b", s)
            and _qualification(s, t))
