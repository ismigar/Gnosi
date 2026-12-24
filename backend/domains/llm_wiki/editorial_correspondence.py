"""Narrow Spanish/Catalan evidence patterns. No publication or approval decisions."""
import re

from .parallel_contrast import _fold

# Keep distinctions between predicates and between the members of a list.
_TRANSLATE = dict(nombre="nom", frecuencia="frequencia", horas="hores", actividad="activitat",
                  datos="dades", oficiales="oficials", fecha="data", lugar="lloc", precio="preu",
                  direccion="adreca", duracion="durada", titulo="titol", ciudad="ciutat",
                  conciertos="concerts", tesis="tesi", contribucion="aportacio", estudio="estudi", informe="informe",
                  cantidad="quantitat", categoria="categoria", numero="numero", y="i")
_ARTICLES = {"la", "el", "les", "els", "las", "los", "l"}
_UNSAFE = re.compile(r"[?¿!%<>≤≥±=\d]|\b(no|mai|sense|sin|nomes|solo|excepte|menys|potser|tampoc|pero)\b")


def _fields(text: str) -> tuple[str, ...]:
    words = [_TRANSLATE.get(w, w) for w in re.findall(r"\w+", text) if w not in _ARTICLES]
    return tuple("de" if w == "d" else w for w in words)


def _list_match(target: str, note: str, source: str, quote: str) -> bool:
    """Compare category, ordered fields and the adjacent example independently."""
    if "," not in note or _UNSAFE.search(note + " " + target):
        return False
    # Require the proposal to remain conditional, including its scope and evaluation.
    proposal = re.fullmatch(r"(?:de moment, )?(?:les |els )?([\w ]+) son limitad[ae]s: "
                            r"un(?:a)? (\w+) que (?:recollis|registres|inclogues) almenys (.+?)"
                            r" de tot(?:es les|s els) (\w+) (?:ja )?(?:faria|seria) (.+?)[.]?", note)
    if not proposal:
        return False
    category, document, fields, population, evaluation = proposal.groups()
    src = re.search(r"(?:^|[.!?]\s+)(?:tened tambien en cuenta que )?"
                    r"(?:forman parte de|se incluyen en) (?:los|las) ([\w ]+?) ((?:el|la|los|las) [^.]+)\.\s+"
                    r"un(?:a)? (\w+) que (?:proporcione|recoja|registre|incluya) al menos estos"
                    r" (tres|cuatro|cinco) elementos de tod(?:as las|os los) (\w+)"
                    r" (?:ya )?(?:constituiria|seria) ([^.]+)\.", source)
    if not src or _UNSAFE.search(src[0].lstrip(".?! ")):
        return False
    if quote and src[0].lstrip(".?! ").split(".")[0] not in quote:
        return False
    heading, original, study, count, group, value = src.groups()
    if (_fields(category) != _fields(heading) or _fields(document) != _fields(study)
            or _fields(population) != _fields(group) or _fields(evaluation) != _fields(value)):
        return False

    def members(text: str) -> list[tuple[str, ...]]:
        return [_fields(item) for item in re.split(r", | [iy] ", text)]

    values = members(fields)
    if (members(original) != values or len(set(values)) != len(values) or not all(values)
            or len(values) != {"tres": 3, "cuatro": 4, "cinco": 5}[count]):
        return False
    quoted = re.fullmatch(r"(?:la font|el text|l[’']autor) (?:subratlla|remarca|assenyala)"
                          r" aquesta limitacio quan afirma: «(.+)»[.]?", target)
    if quoted:
        return quoted[1] == src[0].lstrip(".?! ").split(".")[0] + "."
    claim = re.fullmatch(r"(?:les |els )?([\w ]+) (?:aporten|inclouen|recullen) almenys (.+)", target)
    if not claim or claim[1] != category:
        return False
    listing = re.sub(r" de (?:la |el )?" + re.escape(population[:-1]) + r"(?=,)", "", claim[2])
    return members(listing) == values


def _name(value: str) -> str:
    # Classical -io / -i and the Catalan doubled nasal. Require unique,
    # ordered speakers in the same source dialogue as well.
    return re.sub("nn", "n", value.removesuffix("o") if value.endswith("io") else value)


def _dialogue(target: str, note: str, source: str, quote: str) -> bool:
    if "perque" not in note or _UNSAFE.search(note + " " + target):
        return False
    request = re.fullmatch(r"(\w+) (?:demana|prega|sol·licita) a (\w+) que (?:desenvolupi|expliqui) (?:les seves idees|el seu argument|el seu punt de vista)"
                           r" perque (?:considera que )?(?:el seu discurs|la seva exposicio) (?:segueix un cami diferent|te una estructura diferent)"
                           r"(?: del dels altres debatents)?[.]?", target)
    response = re.fullmatch(r"(\w+) (?:prefereix|s[’']estima mes) (?:sentir|escoltar) (\w+) perque"
                            r" (?:ordena|organitza) (?:el discurs|la seva exposicio) (?:d[’']una manera diferent|de manera diferent)[.]?", note)
    if not request or not response:
        return False
    pair = tuple(map(_name, request.groups()))
    if pair[0] == pair[1] or pair != tuple(map(_name, response.groups())):
        return False
    speakers = re.findall(r"\b(\w+):", source)
    if any({s for s in speakers if _name(s) == _name(n)} != {n} for n in request.groups()):
        return False
    turn = re.search(r"\b" + re.escape(request[1]) + r": (?:nosotros )?preferimos (?:preguntarte(?:las|lo)? a ti|escucharte)[;,]"
                     r"[^:]*?pero (?:tu discurso|tu exposicion) (?:sigue como un guion|tiene una estructura) diferente\.", source)
    if not turn or (quote and turn[0] not in quote) or len(pair[0]) < 4 or len(pair[1]) < 4:
        return False
    # Require an attributed response to the request, not just another name.
    replies = re.findall(r"\b(\w+): ([^:]+?)(?=\b\w+:|$)", source[turn.end():])
    answers = []
    for speaker, text in replies:
        # A denial or a passing mention of a request does not identify its recipient.
        # Inspect the entire turn for a denial, including one after a question.
        if re.search(r"\b(?:no(?! solo\b)|nunca|jamas|nadie|nada|tampoco)\b", text):
            continue
        for clause in re.findall(r"(?:^|(?<=[.!?;]))([^.!?;]+)(?:[.!;]|$)", text):
            if "¿" in clause or re.search(r"\b(?:sin|si acaso)\b", clause):
                continue
            if re.fullmatch(r"[¡ ]*(?:y vaya que si )?(?:me obligais|respondo a (?:tu|tus|vuestra|vuestras)"
                            r" (?:pregunta|peticion|preguntas|peticiones))", clause.strip()):
                answers.append(speaker)
                break
    return answers == [request[2]]


def _scope(target: str, note: str, source: str, quote: str) -> bool:
    # "X is not based on Y but on Z, which requires W" does not assert
    # "W does not replace Y". Preserve the source contrast for editing.
    m = re.search(r"\b(\w+) (?:personal )?no esta (?:construid[ao]|basad[ao]) sobre (?:la|el) (\w+),"
                  r" sino sobre una (\w+) que requiere una (?:permanente )?(\w+)", source)
    n = re.fullmatch(r"(?:la|el) (\w+) no substitueix (?:la|el) (\w+): es allo que exigeix"
                     r" (?:la|el) (\w+) (\w+)(?: del \w+)?[.]?", note)
    if not m or not n or (quote and m[0] not in quote):
        return False
    def stem(w: str) -> str:
        return w.replace("duda", "dubte").replace("certeza", "certesa")[:5]
    subject, rejected, basis, need = map(stem, m.groups())
    return ((need, rejected, basis, subject) == tuple(map(stem, n.groups()))
            and " no parteix " in target and " sino " in target
            and {subject, rejected, need} <= {stem(w) for w in re.findall(r"\w+", target)})


def correspondence(target: str, note: str, passages: list[str], *, quote: str = "") -> tuple[str, str] | None:
    target, note = _fold(target), _fold(note)
    if not any(w in note for w in ("almenys", "perque", "no substitueix")):
        return None
    quote = _fold(quote)
    for passage in passages:
        source = _fold(passage)
        if _list_match(target, note, source, quote):
            return "reformulation", "ordered_fields"
        if _dialogue(target, note, source, quote):
            return "reformulation", "dialogue_roles"
        if _scope(target, note, source, quote):
            return "scope_shift", "changed_negated_predicate"
    return None
