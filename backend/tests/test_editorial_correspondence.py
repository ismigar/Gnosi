import pytest

from backend.domains.llm_wiki.editorial_correspondence import correspondence
from backend.domains.llm_wiki.editorial_relation import adjudicate, relation

FIELDS = "Les dades oficials inclouen almenys el títol, la data i el preu."
NOTE = ("Les dades oficials són limitades: un estudi que registrés almenys el títol, la data i el preu"
        " de tots els concerts seria una aportació útil.")
QUOTE = "Forman parte de los datos oficiales el título, la fecha y el precio."
SOURCE = QUOTE + " Un estudio que registre al menos estos tres elementos de todos los conciertos sería una contribución útil."
REQUEST = "Mario prega a Sergio que expliqui el seu argument perquè el seu discurs té una estructura diferent."
REPLY = "Mari prefereix escoltar Sergi perquè organitza el discurs de manera diferent."
DIALOGUE = "Mario: Preferimos escucharte, pero tu discurso tiene una estructura diferente. Sergio: Respondo a tus peticiones."


def test_quoted_and_reported_list_require_the_following_example():
    for text in [FIELDS, f"El text remarca aquesta limitació quan afirma: «{QUOTE}»"]:
        assert relation(text, NOTE, [SOURCE])["kind"] == "reformulation"
        assert not correspondence(text, NOTE, [QUOTE])
        assert not correspondence(text, NOTE, [SOURCE.replace("tres", "cuatro")])
        assert not correspondence(text, NOTE.replace("la data i ", ""), [SOURCE])
        assert not correspondence(text, NOTE.replace("el preu", "la ciutat"), [SOURCE])
        assert not correspondence(text, NOTE.replace("registrés", "no registrés"), [SOURCE])
        assert not correspondence(text, NOTE, [SOURCE.replace("Forman", "No forman")])
        assert not correspondence(text, NOTE, [SOURCE.replace("sería", "no sería")])


def test_displaced_quote_and_source_veto():
    context = "Otro texto. " + SOURCE
    assert adjudicate(FIELDS, NOTE, NOTE, "Otro texto.", context,
                      "contradiction", "supported", {})["kind"] != "reformulation"
    assert adjudicate(FIELDS, NOTE, NOTE, QUOTE, context, "contradiction", "uncertain", {})["kind"] == "unverified"


def test_dialogue_requires_response_and_ordered_distinct_roles():
    assert relation(REQUEST, REPLY, [DIALOGUE])["kind"] == "reformulation"
    swapped = REPLY.replace("Mari ", "Sergi ").replace("Sergi perquè", "Mari perquè")
    assert not correspondence(REQUEST, swapped, [DIALOGUE])
    assert not correspondence(REQUEST, REPLY, [DIALOGUE.split(" Sergio:")[0]])
    assert not correspondence(REQUEST, REPLY, [DIALOGUE + " Mari: ¿Qué?"])
    assert not correspondence(REQUEST, REPLY, [DIALOGUE + " Otro: Respondo a tus peticiones."])
    assert not correspondence(REQUEST, REPLY, [DIALOGUE.replace("Preferimos", "No preferimos")])


@pytest.mark.parametrize("basis", ["certeza", "certeza política"])
def test_scope_is_an_edit_not_equivalence(basis):
    source = f"La decisión no está basada sobre el temor, sino sobre una {basis} que requiere una consulta."
    draft = "Aquesta decisió no parteix del temor, sinó d’una consulta."
    note = "La consulta no substitueix el temor: és allò que exigeix la certesa decisòria."
    verdict = relation(draft, note, [source])
    assert verdict["kind"] == ("scope_shift" if basis == "certeza" else "ambiguous")
    assert not correspondence(draft, note, [source.replace("requiere", "excluye")])


def test_full_context_veto_cannot_be_bypassed_by_excerpt():
    assert adjudicate(FIELDS, NOTE, NOTE, SOURCE, "No " + SOURCE,
                      "contradiction", "supported", {})["kind"] != "reformulation"


def test_recipient_denies_request():
    source = DIALOGUE.replace("Sergio: Respondo a tus peticiones.",
                              "Pablo: Gracias Mario, ahora te explicaré mi argumento. Sergio: No me pedís nada a mí.")
    assert not correspondence(REQUEST, REPLY, [source])


@pytest.mark.parametrize("reply", ["¿Me pedís a mí que hable? No, se lo pedís a Pablo.",
                                   "¿Respondo a tus peticiones?", "Me obligáis. No, retiro lo dicho."])
def test_question_or_retracted_answer_is_not_evidence(reply):
    assert not correspondence(REQUEST, REPLY, [DIALOGUE.replace("Respondo a tus peticiones.", reply)])
