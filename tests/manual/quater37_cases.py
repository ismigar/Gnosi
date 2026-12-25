"""Regression cases for independent recovery without private sources."""

from claim_recovery37 import anchors, numeric_context, retains_values, fit
from replay_quater37 import preserves


def test_retrieve_cognates_on_the_correct_page():
    a = dict(page=1, quote="La comparación histórica reconoce la pluralidad de las instituciones.")
    b = dict(page=2, quote="La comparació històrica entre institucions.")
    c = dict(page=1, quote="El tribunal suspendió la audiencia.")
    assert anchors(b["quote"], dict(citations=[b, c, a], pages=[1])) == [a, c]


def test_numeric_roles_and_markers_are_not_interchangeable():
    source = [dict(quote="Les dades corresponen a 1990–1995.")]
    x = numeric_context("Les dades corresponen a 1995–1990.", [], source)
    assert not x["matches"]
    assert numeric_context("Període 1990–1995.", [], source)["matches"] == [1]
    ctx = numeric_context("El percentatge és del 2,5 % (2–4).", [2, 3, 4], [])
    assert ctx["possible_references"] and ("2,5", "%") in ctx["values"]
    assert not numeric_context("Són valors (2–4).", [2, 4], [])["possible_references"]
    for text, edition, ids in [
        ("Les edats possibles són (2–4).", "Les edats possibles.", [2, 3, 4]),
        ("Període 1990–1995.", "Període 1995–1990.", []),
        ("La quota és 3/2.", "El valor és 2/3.", []),
    ]:
        ledger = [dict(claim=text, numeric=numeric_context(text, ids, [dict(quote=text)]))]
        assert not retains_values(ledger, dict(losses=[]), edition)
    claim = "La quota és del 2,5 %."
    ledger = [dict(claim=claim, numeric=numeric_context(claim, [], [dict(quote=claim)]))]
    assert not retains_values(ledger, dict(losses=[]), "El valor és 2,5 kg.")
    assert retains_values(ledger, dict(losses=[]), "La proporció és del 2,5 %.")


def test_selective_rewrite_needs_two_independent_retention_checks():
    old = dict(
        body_md="El text es conserva. “El vent és més fort al vespre”.", pages=[1], citations=[]
    )
    new = dict(old, body_md="El text es conserva. Al vespre el vent bufa amb més força.")
    excerpt = "“El vent és més fort al vespre”."
    replies = iter(["YES", "NO"])
    assert not preserves(old, new, excerpt, lambda _: next(replies))
    assert preserves(old, new, excerpt, lambda _: "YES")
    assert not preserves(old, dict(new, citations=[{}]), excerpt, lambda _: "YES")
    assert not preserves(
        old, dict(new, body_md="Es perd la introducció."), excerpt, lambda _: "YES"
    )


def test_no_cutting_a_number_to_make_room():
    body = "“La temperatura de la sala va baixar fins als 12 graus”."
    assert not list(fit(body, "x" * 1240))


def test_embedded_evidence_cannot_be_voted_away():
    from claim_recovery37 import parts

    claim = "La tradició es conserva perquè «les famílies la transmeten»."
    prefix = "La tradició es conserva durant moltes generacions. "
    old = dict(body_md=prefix + claim, pages=[1], citations=[])
    new = dict(old, body_md=prefix + "La tradició té arrels antigues.")
    assert claim not in [part[0] for part in parts(old["body_md"])]
    assert not preserves(old, new, claim, lambda _: "YES")


def test_keep_middle_sentence_of_multiline_quotation():
    from claim_recovery37 import parts

    sentence = "La pauta cultural es conserva durant moltes generacions."
    for start, stop in [("“", "”"), ("«", "»"), ('"', '"')]:
        prefix = start + "La pauta cultural es conserva. "
        suffix = " La transmissió no és automàtica." + stop
        old = dict(body_md=prefix + sentence + suffix, pages=[1], citations=[])
        new = dict(old, body_md=prefix + "Una altra idea." + suffix)
        assert sentence not in [part[0] for part in parts(old["body_md"])]
        assert not preserves(old, new, sentence, lambda _: "YES")


def test_unrelated_addition_does_not_close_a_second_loss():
    from replay_quater37 import contributions

    line = "El refugi acull gats i gossos abandonats."
    other = "El refugi necessita pinso per passar l’hivern."
    before = dict(losses=[line, other])
    assert not contributions(before, dict(losses=[]), line, lambda _: "YES")
    assert not contributions(before, dict(losses=[other]), line, lambda _: "NO")
    assert contributions(before, dict(losses=[other]), line, lambda _: "YES")


def test_preserve_quoted_draft_evidence_and_only_add_verbatim_spans():
    from replay_quater37 import keeps_literals

    before = "“El canvi afecta la feina i la salut”."
    assert not keeps_literals(
        before, "El canvi afecta la feina.", ["Cal tenir en compte «la feina i la salut»."]
    )
    link = dict(page=2, quote="La feina canvia, però la jornada es manté.")
    old = dict(body_md=before, pages=[2], citations=[link])
    extra = dict(page=2, quote="però la jornada es manté.")
    new = dict(old, body_md=before + " “[…] però la jornada es manté”.", citations=[link, extra])
    assert preserves(old, new, "", None)
    assert not preserves(old, dict(new, citations=[link, dict(extra, page=3)]), "", None)
    assert not preserves(old, dict(new, citations=[extra]), "", None)


def test_shared_words_cannot_confirm_unrelated_details():
    from replay_quater37 import contributions

    a = "El refugi del poble acull gossos abandonats."
    b = "El refugi del poble ofereix cursos gratuïts."
    assert not contributions(
        dict(losses=[a, b]), dict(losses=[]), a + " Ofereix ajuda.", lambda _: "YES"
    )
