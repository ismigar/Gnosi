"""Private 3.8 replay tests use invented data only."""

from units38 import (
    normal,
    continuations,
    split_units,
    alignment,
    numeric_proof,
    bilingual,
    supplements,
    adjacent,
)
from replay38 import prove


def test_search_preserves_exponents_and_joins_ocr():
    assert normal("A/b.sc/c.sc  ﬁna\x00  ca - sa x²") == "Abc fina casa x²"


def test_references_require_complete_id_set():
    lines = ["Una idea. (3, 5) Una segona. (6) Un exemple. (3, 6)"]
    assert split_units(lines, [3, 5, 6]) == ["Una idea.", "Una segona.", "Un exemple."]
    assert split_units(lines, [3, 4, 5, 6]) == lines
    assert split_units(["Període (12–14)."], [12, 13, 14]) == ["Període (12–14)."]


def test_join_only_contiguous_verified_edges():
    quote = "La natura transforma el paisatge durant les"
    edit = dict(pages=[4], citations=[dict(page=4, quote=quote)], body_md="Context.")

    def join(tail, head=quote):
        return list(continuations(edit, ["La natura transforma el paisatge."], {4: head, 5: tail}))

    body, c, _, _ = join("pluges. Altres temes.")[0]
    assert c == dict(page=5, quote="pluges.") and "durant les pluges" in body
    assert not join("pluges. pluges.")
    assert not join("pluges.", quote + " estacions.")
    assert not join("Un text nou.")
    assert not join("primeres 20 hores.")


def test_age_alignment_does_not_transfer_a_percentage():
    claim = "El 12,5 % de les persones de 20 a 30 anys i el 1 % dels majors de 65 anys."
    quote = "El 12,5 % de los comprendidos entre 20 y 30 años y el 1 % de los que tienen más de 65 años."
    assert alignment(
        claim,
        [
            dict(quote=q)
            for q in (quote, quote.replace("20 y 30", "30 y 20"), quote.replace("65", "60"))
        ],
    ) == [1]


def test_numbers_cannot_lose_conditions():
    for a, b in [
        ("3/2 + ε", "3/2"),
        ("3/2", "2/3"),
        ("12 arbres", "p.12"),
        ("x²", "x³"),
        ("2 %", "12 %"),
        ("resultat (4–7).", "4–7"),
    ]:
        assert not numeric_proof(a, [dict(quote=b)])


def test_bilingual_review_needs_real_literal_and_both_verdicts():
    s = "La natura transforma el paisatge."
    e = dict(pages=[3], body_md="“" + s[:-1] + "”.", citations=[dict(page=3, quote=s)])
    for replies in [("NO",), ("YES", "NO")]:
        it = iter(replies)
        assert not bilingual(s, e, lambda _: next(it))
    assert bilingual(s, e, lambda _: "YES") == e["citations"][0]
    assert not bilingual(s, dict(e, body_md="Un altre text."), lambda _: "YES")


def test_neighbour_is_not_global_search():
    q = "Martina i Ferran van escriure una carta."
    assert (
        len(
            list(
                adjacent(
                    dict(pages=[1]),
                    [dict(pages=[i], citations=[dict(page=i, quote=q)]) for i in [2, 3]],
                    q,
                )
            )
        )
        == 1
    )


def test_tangential_addition_cannot_close_a_claim():
    assert not prove(
        "La tempesta perjudica els cultius.",
        dict(citations=[]),
        "El carrer és llarg.",
        lambda _: "YES",
    )


def test_no_supplement_when_contrast_is_cut():
    q = "Les pluges ajuden, perquè afavoreixen els boscos i els camps, però tenen riscos."
    e = dict(citations=[dict(page=1, quote=q)], body_md="Origen.")
    assert not list(
        supplements(
            ["Afavoreixen els boscos, beneficien els animals."], e, "Beneficien els animals."
        )
    )


def test_symbolic_relation_rejects_reversal_even_with_positive_auditor():
    line = "El resultat satisfà la condició 2 < x."
    assert numeric_proof(line, [dict(quote=line)]) == [1]
    for expr in ["2 > x", "x < 2", "2 ≤ x", "12 < x", "2 = x"]:
        q = line.replace("2 < x", expr)
        links = [dict(page=1, quote=q)]
        assert not numeric_proof(line, links)
        assert not prove(line, dict(citations=links), "“" + q + "”", lambda _: "YES")


def test_unicode_relations_require_identical_operands_and_operator():
    for left, right in [("≪", "≫"), ("＜", "＞"), ("≦", "≧"), ("<", ">")]:
        line = f"El resultat satisfà la condició 2 {left} x."
        for op, ok in [(left, True), (right, False)]:
            q = line.replace(left, op)
            e = dict(pages=[1], citations=[dict(page=1, quote=q)], body_md="“" + q + "”")
            assert bool(numeric_proof(line, e["citations"])) == ok
            assert bool(bilingual(line, e, lambda _: "YES")) == ok
            assert prove(line, e, e["body_md"], lambda _: "YES") == ok


def test_ocr_tilde_needs_an_independent_word_stem_and_no_numbers():
    quote = "La foto~ grafia antiga."
    assert numeric_proof("La fotografia antiga.", [dict(quote=quote)]) == [1]
    assert not numeric_proof("La pintura antiga.", [dict(quote=quote)])
    assert not numeric_proof("La fotografia de 1980.", [dict(quote=quote + " 1980.")])
    assert not numeric_proof("El resultat és x.", [dict(quote="El resultat és x ~ y.")])
