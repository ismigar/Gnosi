from decimal import Decimal

import pytest

from reading_blind_gate import assess, canonical_hash, project


def cohort(n):
    schedule, results, rows = {}, {}, {}
    for i in range(n):
        k = str(i)
        schedule[k] = dict(work=k, pdf=k, first=1, pilot=i < 4, ideas={"x": "essential"})
        edition = dict(edits=[dict(citations=[{}])])
        value = dict(draft=[dict(body_md="Claim.")], status="candidate", pdf_sha256=k, first=1, last=4, automatic_approval=False,
                     edition=edition, edition_hash=canonical_hash(edition), trace=[dict(role="verify")])
        value["seal"] = canonical_hash(value)
        results[k] = value
        rows[k] = dict(reviewed=True, seal=value["seal"], coverage={"x": 1}, integrity=True, checked=1,
                       wrong=0, contradictions=0, supported=1, rejected=0)
    freeze = canonical_hash(schedule)
    for row in rows.values():
        row["freeze"] = freeze
    return schedule, results, rows, freeze


def test_a_missed_reading_cannot_disappear_or_override_a_critical_error():
    args = cohort(4)
    rows = args[2]
    rows["0"]["integrity"] = False
    assert assess(*args)["eligible"]
    rows["0"]["wrong"] = 1
    assert not assess(*args)["eligible"]
    del rows["0"]
    with pytest.raises(ValueError):
        assess(*args)


def test_combined_thresholds_and_stale_answers():
    args = cohort(12)
    assert assess(*args)["eligible"]
    args[2]["0"]["rejected"] = 1
    assert not assess(*args)["eligible"]
    args[2]["0"].update(rejected=0, coverage={"x": 0})
    assert not assess(*args)["eligible"]
    args[1]["1"]["edition"]["edits"].clear()
    with pytest.raises(ValueError):
        assess(*args)


def test_no_free_projection_from_abstentions():
    rates = dict(spent_usd=Decimal("0.04"), pages=500, eur_per_usd=Decimal("1.25"))
    with pytest.raises(ValueError):
        project(completed_pages=0, **rates)
    assert project(completed_pages=4, **rates)["exceeds_ceiling"]
    assert project(completed_pages=16, **rates)["within_target"]


def test_abstention_does_not_inflate_supported_claim_denominator():
    args = cohort(12)
    result, row = args[1]["0"], args[2]["0"]
    for field in ("seal", "edition", "edition_hash"):
        del result[field]
    result.update(status="abstained")
    row.update(checked=0, coverage={"x": 0})
    row["seal"] = result["seal"] = canonical_hash(result)
    with pytest.raises(ValueError):
        assess(*args)
    row["rejected"] = 1
    assert assess(*args)["rejected"] == 1
    del result["draft"], result["seal"]
    row["seal"] = result["seal"] = canonical_hash(result)
    with pytest.raises(ValueError):
        assess(*args)
