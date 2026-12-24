"""Run in the offline replay environment."""

from repair_holdout import strip_refs
from replay_repair37 import audit


def test_reference_groups_need_bound_indices():
    assert strip_refs("Test (3,4,5).", [3, 4, 5]) == "Test."
    decimal = "La puntuació mitjana (1,3). La màxima (3)."
    assert strip_refs(decimal, [1, 3]) == decimal
    for marker in ["(3–5)", "(3,5)", "(1998)", "(3–9999999)"]:
        line = f"Test {marker}."
        assert strip_refs(line, [3, 4]) == line


def test_overall_yes_does_not_cover_lost_claim():
    first = "La revisió va precisar les condicions inicials."
    second = "Les objeccions van forçar una rectificació."
    edition = dict(
        edits=[
            dict(pages=[4], title="La revisió", body_md=first, citations=[dict(quote="Original")])
        ]
    )
    claims = [dict(page=4, claim=t) for t in (first, second)]
    replies = iter(["YES", "NO", "YES"])
    (record,) = audit(edition, claims, lambda query: next(replies))
    assert record["pending"] and record["losses"] == [second]


def test_range_needs_local_pages_and_endpoints():
    from repair_holdout import bind_ranges

    ev = [dict(page=3), dict(page=4), dict(page=3)]
    note = dict(body="A (1,3). B (1–3).", page=3, ids=[1, 3])
    bind_ranges(note, ev)
    assert note["ids"] == [1, 3]
    ev[1]["page"] = 3
    bind_ranges(note, ev)
    assert note["ids"] == [1, 2, 3]
    assert strip_refs("La xifra (3).", [3]) == "La xifra (3)."
