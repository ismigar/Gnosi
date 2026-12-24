import pytest

from quater_replay import consolidate
from quater_selection import declarative, formulations, overlap, replacement, splice


def test_reviewer_instructions_are_not_published():
    assert not declarative("Falta context: cal afegir més dades.")
    assert not declarative("Afegeix aquesta frase.")
    assert declarative("Falta una distinció: la pluja no és neu. Cal afegir el detall.") == "La pluja no és neu."


def test_binding_scoped_correction():
    reason = "“Les flors són verdes” és erroni (blaves). Cal substituir-ho per “blaves”."
    assert replacement(reason, "Les flors són verdes, les fulles blaves.") == "Les flors són blaves, les fulles blaves."
    assert not replacement(reason, "Les flors són verdes.")
    assert not replacement(reason, "Les flors són verdes. Les flors són verdes. Altres de blaves.")


def test_keep_uncertainty_and_existing_wording():
    old = "El govern no garanteix necessàriament el suport de tota la comunitat durant la reforma."
    new = "Segons Vidal, el govern no garanteix el suport de tota la comunitat durant la reforma."
    assert splice(old, new) == "Segons Vidal, " + old[0].lower() + old[1:]


def test_cross_language_retrieval_and_negative_scope():
    assert "nacional" in overlap({"nacional"}, {"nacionales"})
    sentence = ("El grup de treball descriu detalladament les dificultats de les noves ciutats, "
                "dificultats que les altres comunitats no tenen.")
    assert list(formulations(sentence))[-1].endswith("Les altres comunitats no tenen aquestes dificultats.")
    assert list(formulations(sentence.replace("no tenen", "tenen"))) == [sentence.replace("no tenen", "tenen")]


def test_rollback_and_unresolved_review_are_independent():
    def edit(p, body):
        return dict(pages=[p], replaces=[p], body_md=body)
    start = dict(edition=dict(edits=[edit(1, "old"), edit(2, "old")]))
    candidates = {1: [(edit(1, "bad"), dict(tag="a")), (edit(1, "good"), dict(tag="b"))], 2: []}
    alerts = [dict(page=1), dict(page=2)]
    result = consolidate(start, alerts, candidates,
                         lambda e: ["conflict"] if e["edits"][0]["body_md"] == "bad" else [],
                         lambda e: dict(issues=[]))
    assert result["pending"] == [2] and not result["automatic_approval"]
    assert result["edition"]["edits"][0]["body_md"] == "good"
    assert start["edition"]["edits"][0]["body_md"] == "old"
    with pytest.raises(ValueError, match="complete"):
        consolidate(start, alerts, candidates, lambda e: [], lambda e: dict(issues=["conflict"]))


def test_reviewer_request_stays_open_even_with_lexical_overlap():
    from quater_selection import options

    reason = "Falta context: Afegeix una frase sobre la protesta estudiantil."
    source = ("review", dict(page=1, reason=reason), "issues")
    edit = dict(body_md="Una altra qüestió.", pages=[1], citations=[], replaces=[1])
    alert = dict(page=1, finding=reason, contrasts=[])
    choices = list(options(edit, alert, [source], [dict(page=1, quote="La protesta estudiantil.")]))
    assert choices == []
    result = consolidate(dict(edition=dict(edits=[edit])), [alert], {1: choices},
                         lambda e: [], lambda e: dict(issues=[]))
    assert result["pending"] == [1]


def test_diagram_support_requires_joint_labels():
    from quater_selection import label_links

    pool = [dict(quote="Region (XY)."), dict(quote="XY connects with A."), dict(quote="XY and AB.")]
    assert label_links("El circuit (XY) activa la zona (A).", pool) == [pool[1]]
