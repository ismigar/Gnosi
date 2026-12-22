"""Synthetic regressions for the private contextual reader."""

import json

import context37 as reader


def test_page_year_and_chapter_are_distinct():
    links = [dict(quote=q) for q in ["In 1978.", "Page 1978.", "Chapter 1978."]]
    for i, claim in enumerate(["L’any 1978.", "La pàgina 1978.", "El capítol 1978."], 1):
        assert reader.quantities(claim, [], links)["matches"] == [i]


def test_uncertain_indices_fail_closed():
    for tail in ["(40, 43)", "(9–11).", "(3)."]:
        assert reader.quantities("L’explicació " + tail, [], [])["possible_references"]


def test_neighbour_is_context_only(monkeypatch):
    monkeypatch.setattr(reader, "context", lambda *a: [[1, "adjacent"], [2, "actual"]])
    edit = dict(pages=[2], citations=[dict(page=1, quote="adjacent"), dict(page=2, quote="actual")])
    prompts = []

    def ask(query):
        prompts.append(json.loads(query[1]["content"]))
        return "NO"

    entry = reader.diagnose("Claim", edit, [], ask, "unused")
    assert prompts[0]["source"] == [[1, "actual"]]
    assert not list(reader.candidates(edit, [("Claim", "text")], [entry]))


def test_preserve_complete_contrast_and_page():
    text = "Els arbres creixen de pressa, però només si reben aigua."
    edit = dict(body_md="", pages=[1], citations=[dict(page=i, quote=text) for i in [1, 2]])
    assert list(reader.units(edit, [(text, None)])) == [(text, dict(page=1, quote=text))]


def test_later_candidate_can_win_without_verbosity_bias():
    partial = dict(losses=["P"], pending=True)
    full = dict(losses=[], pending=False)
    assert reader.rank(full, "un text molt més llarg", "abc") < reader.rank(partial, "x", "x")
    assert reader.rank(full, "x", "x") < reader.rank(full, "un text", "un text")


def test_reject_misattributed_quote_even_when_general_audit_agrees():
    edit = dict(pages=[1], citations=[dict(page=1, quote="Les flors creixen.")])
    assert not reader.grounded(
        edit, "Conclusió: “Les flors moren”.", ["Conclusió."], lambda _: "YES"
    )
    assert not reader.grounded(
        edit, "Conclusió: “Les flors creixen”.", ["Conclusió."], lambda _: "NO"
    )


def test_date_must_be_in_the_new_evidence():
    edit = dict(pages=[1], citations=[dict(page=1, quote="In 1978.")])
    assert not reader.grounded(edit, "La pàgina 1978.", ["L’any 1978."], lambda _: "YES")


def test_page_number_cannot_supply_a_count():
    claim = "Hi ha 12 arbres."
    for quote in [
        "Page 12.",
        "Capítol 12.",
        "La pàgina 12.",
        "pàg.12.",
        "p.12",
        "Cap.12.",
        "pp.10–12",
        "págs.8,12",
    ]:
        assert not reader.quantities(claim, [], [dict(quote=quote)])["matches"]
    edit = dict(pages=[1], citations=[dict(page=1, quote=claim)])
    assert not reader.grounded(edit, "Els arbres creixen a la pàgina 12.", [claim], lambda _: "YES")
    assert reader.grounded(edit, claim, [claim], lambda _: "YES")


def test_neighbour_is_not_grounding_for_an_addition():
    edit = dict(
        pages=[2],
        citations=[dict(page=1, quote="Les flors creixen."), dict(page=2, quote="Actual.")],
    )
    assert not reader.grounded(
        edit, "Les flors creixen: “Les flors creixen”.", ["Creixen."], lambda _: "YES"
    )
    assert not list(reader.candidates(edit, [], []))


def test_reject_partial_illustration_when_full_evidence_exists():
    claim = "La sequera perjudica els cereals i les oliveres."
    half = "La sequera perjudica els cereals."
    edit = dict(pages=[1], citations=[dict(page=1, quote=q) for q in [half, claim]])

    def check(q):
        return grounded(edit, claim[:-1] + ": “" + q[:-1] + "”.", [claim], lambda _: "YES")

    grounded = reader.grounded
    assert check(claim)
    assert not check(half)
