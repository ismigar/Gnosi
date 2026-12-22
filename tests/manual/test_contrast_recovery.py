"""Unseen synthetic cases for the additive, offline contrast pass."""
from contrast_recovery import candidates, native_spacing, signals


def choices(*quotes, body="Context general.", drafts=(), reasons=()):
    pool = [dict(page=3, quote=q) for q in quotes]
    return list(candidates(dict(body_md=body), pool, drafts, reasons, ""))


def test_restore_whitespace_only_and_never_resolve_ambiguous_spelling():
    assert native_spacing("le gal action", "A legal action.") == "legal action"
    assert native_spacing("le gal action", "legal action and legal action") == "le gal action"
    assert native_spacing("no proof", "new proof") == "no proof"


def test_decision_keeps_antecedent_and_condition_together():
    first = "La pluja determina el trajecte."
    second = "Es lo que determina si viajamos o no, según si la ruta sigue abierta."
    kind, text, links = choices(first, second)[0]
    assert kind == "decision"
    assert first in text and second.rstrip(".") in text
    assert [c["quote"] for c in links] == [first, second]


def test_conditions_and_alternatives_are_not_interchangeable():
    assert not signals("Se puede ir antes del concierto.")
    assert not choices("Only a few houses are open in the afternoon.")
    source = "Only one route to the river is available rather than two."
    assert choices(source)[0][1] == f"«{source[:-1]}»."
    assert not choices(source, body=source)


def test_dont_import_stale_feedback_or_editorial_instructions():
    quote = "No es el número de casos sino la calidad de la investigación."
    for feedback in ("Cal afegir el motiu.", "El nombre de casos és l'únic criteri rellevant."):
        rows = choices(quote, reasons=["Falta «la calidad de la investigación»: "+feedback])
        assert rows == [("source contrast", f"«{quote[:-1]}».", [dict(page=3, quote=quote)])]
    assert not choices(quote, reasons=["Falta «una referència diferent»: La causa és la qualitat."])


def test_no_combining_labels_from_different_passages():
    clue = "The result is presumably correct unless a prior step was false."
    assert not choices(clue, "Sample (D) supports claim (C).", "Restriction (R) is qualified (Q).")


def test_saved_comparison_needs_joint_evidence_and_unambiguous_owner():
    pair = ("de ayer; mientras el uno habla, el otro escucha; mientras el uno duda, "
            "el otro sabe que la causa de su enfado sigue intacta.")
    context = "Las preguntas sobre la causa del maestro revelan su enfado."
    other = "La duda sobre la causa del alumno explica el enfado."
    assert choices(pair, context)[0][0] == "linked contrast"
    assert all(kind != "linked contrast" for kind, *_ in choices(pair, context, other))
