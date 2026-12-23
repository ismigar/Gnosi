"""Cross-language trial must distinguish additive constructions from restrictions."""
import pytest

from backend.domains.llm_wiki.claim_alignment import incompatible
from backend.domains.llm_wiki.parallel_contrast import bilingual_trial, preserves_contrast


ADDITION = ("En el sector industrial, los sistemas locales no solo se han conservado, "
            "sino que se han ampliado.")
TARGET = "El sector industrial va conservar i ampliar els sistemes locals."
CONCESSION = ("El programa cultural municipal, si bien su objetivo no es sólo la cultura: "
              "garantiza proyectos sociales regionales.")
TRANSLATION = ("El programa cultural municipal, però el seu objectiu no es limita a la cultura: "
               "garanteix projectes socials regionals.")
RESERVE = ("Si se tienen en cuenta las diferencias entre datos y hechos, no podemos rechazar de plano "
           "las afirmaciones de la comisión regional (aunque sí la validez general de esas afirmaciones).")
LIMITED = ("La diferència entre dades i fets impedeix rebutjar del tot les tesis de la comissió regional, "
           "però en rebutja la validesa general.")


@pytest.mark.parametrize("source,target", [(ADDITION, TARGET), (CONCESSION, TRANSLATION), (RESERVE, LIMITED)])
def test_positive_alignment_is_scoped(source, target):
    assert not preserves_contrast(source, target)
    with bilingual_trial():
        assert preserves_contrast(source, target)
        assert not incompatible(target, [source])
    assert not preserves_contrast(source, target)


@pytest.mark.parametrize("source,target", [
    (ADDITION, TARGET.replace("ampliar", "reduir")),
    (ADDITION, TARGET.replace("conservar i ampliar", "ampliar i conservar")),
    (ADDITION, TARGET.replace("local", "estatal")),
    (ADDITION, TARGET.replace("va", "no va")),
    (ADDITION.replace("no solo", "solo"), TARGET),
    (ADDITION.replace("ampliado", "ampliado si hay financiación"), TARGET),
    (ADDITION, TARGET.replace("els", "només els")),
    (CONCESSION, TRANSLATION.replace("no es limita", "es limita")),
    (CONCESSION, TRANSLATION.replace("cultura", "indústria")),
    (RESERVE, LIMITED.replace("impedeix", "permet")),
    (RESERVE, LIMITED.replace("dades", "projectes")),
    (RESERVE, LIMITED.replace("general", "regional")),
    (RESERVE, LIMITED.replace("rebutja", "accepta")),
    (RESERVE, LIMITED.replace("comissió", "comissió 12")),
    (RESERVE, LIMITED.replace("fets", "fets si hi ha acord")),
    ("El contrato es válido solo si hay autorización.", "El contracte és vàlid."),
])
def test_changed_or_unproven_relationship(source, target):
    with bilingual_trial():
        assert not preserves_contrast(source, target)


def test_amounts_and_limits_still_apply():
    with bilingual_trial():
        assert incompatible("La garantia dura 60 dies.", ["La garantia dura 30 dies si pagues."])
        assert incompatible("La garantia dura 30 dies.", ["La garantia dura 30 dies si pagues."])


@pytest.mark.parametrize("source,target", [
    (ADDITION.replace("ampliado.", "ampliado a menos que falle la auditoría."), TARGET),
    (ADDITION, TARGET.replace("sector industrial", "cap del sector industrial")),
    (CONCESSION, TRANSLATION.replace("garanteix", "veta")),
    (ADDITION.replace("ampliado.", "ampliado cuando hay financiación."), TARGET),
    (CONCESSION, TRANSLATION.replace("garanteix", "prohibeix")),
    (ADDITION, TARGET.replace("sector industrial", "director del sector industrial")),
])
def test_unmatched_limit_action_or_actor_remains_blocked(source, target):
    with bilingual_trial():
        assert incompatible(target, [source])


def test_offline_addition_does_not_change_live_review_context():
    from backend.domains.llm_wiki.claim_final import check_final_notes
    from backend.domains.llm_wiki.parallel_contrast import trial_active

    for source, pending in [(ADDITION, False), (ADDITION.replace("no solo", "solo"), True)]:
        note = dict(title="Sistemes locals", body_md=TARGET, citations=[dict(quote=source)])
        live = dict(note)
        check_final_notes([live], [], "Catalan")
        assert live.get("review_status") == "pending"
        with bilingual_trial():
            check_final_notes([note], [], "Catalan")
        assert (note.get("review_status") == "pending") == pending
        assert not trial_active()


@pytest.mark.parametrize("source,target", [
    ("Debemos determinar si el consejo municipal aprueba la propuesta o el consejo regional rechaza la propuesta.",
     "Cal determinar si el consell municipal rebutja la proposta o el consell regional aprova la proposta."),
    ("We define a read-only storage system for public records.",
     "Definim els read-only storage systems per a documents privats."),
])
def test_shared_terms_do_not_clear_changed_predicates_or_qualifiers(source, target):
    from backend.domains.llm_wiki.claim_final import check_final_notes

    note = dict(title="Dictamen", body_md=target, citations=[dict(quote=source)])
    check_final_notes([note], [], "ca")
    assert note.get("review_status") == "pending"
    assert note["claim_findings"]["body_md"]["issues"] == ["claim_alignment"]
    with bilingual_trial():
        assert incompatible(target, [source])


@pytest.mark.parametrize("source,target", [
    ("Debemos determinar si el comité regional confirma el programa cultural o el comité regional modifica el programa cultural.",
     "Està prohibit determinar si el comitè regional confirma el programa cultural o el comitè regional modifica el programa cultural."),
    (CONCESSION.rstrip(".") + " bajo autorización.", TRANSLATION),
    (ADDITION.replace("locales", "locales certificados"), TARGET),
    (RESERVE.replace("comisión regional", "comisión regional de expertos"), LIMITED),
])
def test_review_cannot_discard_obligations_or_source_qualifiers(source, target):
    from backend.domains.llm_wiki.claim_final import check_final_notes

    note = dict(title="Dictamen", body_md=target, citations=[dict(quote=source)])
    check_final_notes([note], [], "ca")
    assert note.get("review_status") == "pending"
    assert note["claim_findings"]["body_md"]["issues"] == ["claim_alignment"]
    with bilingual_trial():
        assert incompatible(target, [source])


@pytest.mark.parametrize("source,target", [
    (ADDITION.replace("locales", "locales de la comisión regional"),
     TARGET.replace("locals", "locals i la comissió regional")),
    (CONCESSION[:-1] + " de abril a octubre.", TRANSLATION[:-1] + " a l’abril i a l’octubre."),
    (CONCESSION[:-1] + " entre abril y octubre.", TRANSLATION[:-1] + " a l’abril i a l’octubre."),
    (RESERVE, LIMITED.replace("tesis de la comissió", "tesis i la comissió")),
])
def test_review_distinguishes_ranges_and_coordinated_objects(source, target):
    from backend.domains.llm_wiki.claim_final import check_final_notes

    note = dict(title="Dictamen", body_md=target, citations=[dict(quote=source)])
    check_final_notes([note], [], "ca")
    assert note.get("review_status") == "pending"
    assert note["claim_findings"]["body_md"]["issues"] == ["claim_alignment"]
    with bilingual_trial():
        assert incompatible(target, [source])


@pytest.mark.parametrize("source,target", [
    (CONCESSION[:-1] + " (abril–octubre).", TRANSLATION[:-1] + " (abril, octubre)."),
    (CONCESSION.replace("proyectos sociales regionales", "la ruta regional Madrid → Barcelona"),
     TRANSLATION.replace("projectes socials regionals", "la ruta regional Madrid ← Barcelona")),
])
def test_review_does_not_ignore_relationship_symbols(source, target):
    from backend.domains.llm_wiki.claim_final import check_final_notes

    note = dict(title="Dictamen", body_md=target, citations=[dict(quote=source)])
    check_final_notes([note], [], "ca")
    assert note.get("review_status") == "pending"
    with bilingual_trial():
        assert incompatible(target, [source])


@pytest.mark.parametrize("source,target", [
    ("La mujer dona la beca municipal a Marta.", "La beca municipal la dona Joan a Marta."),
    ("La mujer da la beca a la candidata regional.", "El consell la dona a la candidata regional."),
])
def test_ambiguous_clitic_does_not_establish_a_source_actor(source, target):
    from backend.domains.llm_wiki.claim_final import check_final_notes
    from backend.domains.llm_wiki.synthesis_grounding import supported_saved

    note = dict(title="Dictamen", body_md=target, citations=[dict(quote=source)])
    check_final_notes([note], [], "ca")
    assert note.get("review_status") == "pending"
    assert not supported_saved(target, [note])
