import pytest

from coverage316 import audit_notes, audit_sources, batches, source_check, summarize

UID = ("book", "claim")
CASE = dict(claims=[(UID, "El bosc és verd.")], quotes=["El bosc és verd i el riu és blau."])
DECISION = dict(id=1, ref=1, support="supported", reason="Verd")


def test_two_destinations_keep_local_gaps_and_contradictions():
    a = dict(reading="a", warning="w", pos=0, idea="x", verdict="missing")
    b = dict(a, warning="other", pos=1, verdict="present")
    c = dict(a, reading="b")
    reports, states = summarize([a, b, c])
    assert states == {("a", "x"): "present", ("b", "x"): "missing"}
    assert reports[0]["retained"] and not reports[0]["local"]
    reports, states = summarize([dict(a, verdict="contradiction"), b])
    assert states["a", "x"] == "contradiction" and not any(r["retained"] for r in reports)


def test_batches_keep_note_and_local_numbering():
    grouped = dict(claims=[("a", "A"), ("b", "B")])
    first, second = batches([CASE, grouped], size=2)
    assert first[1] == [UID] and second[1] == ["a", "b"]
    assert second[0][0]["claims"] == [(1, "A"), (2, "B")]


@pytest.mark.parametrize("changes", [dict(ref=True), dict(ref=2), dict(reason="El 31 %."), dict(reason=" ")])
def test_local_source_required(changes):
    with pytest.raises(ValueError):
        source_check(CASE, dict(DECISION, **changes))


def test_isolated_review_must_quote_source(monkeypatch, tmp_path):
    monkeypatch.setattr("coverage316.receipt", lambda *_: dict(results=[dict(DECISION, ref=2)]))

    def retry(*_):
        return dict(results=[dict(DECISION, passage="X"*30)])

    with pytest.raises(ValueError, match="isolated"):
        audit_sources(tmp_path, [CASE], retry)


def test_displaced_excerpt_cannot_be_approved(monkeypatch, tmp_path):
    note = dict(CASE, reading="book", pos=0, warning="w", note="És verd. És blau.")
    wrong = dict(id=1, coverage="present", excerpt=2, reason="Verd")
    replies = iter([dict(results=[dict(id=1, sentences=[1])]), dict(results=[wrong])])
    monkeypatch.setattr("coverage316.receipt", lambda *_: next(replies))
    with pytest.raises(ValueError):
        audit_notes(tmp_path, [note], {UID: DECISION}, lambda *_: dict(results=[wrong]))


def test_retry_only_omitted_id_and_keep_original_order():
    from coverage316 import complete
    from pilot316bis import locate

    cases = [dict(note="Plou.", claims=[(1, "A"), (2, "B"), (3, "C")])]
    response = dict(results=[dict(id=1), dict(id=3)])

    def retry(name, subset, request):
        assert subset[0]["claims"] == [(2, "B")]
        return dict(results=[dict(id=2)])

    assert [r["id"] for r in complete(cases, response, locate, "r", retry)["results"]] == [1, 2, 3]
    for ids in ((3, 1), (1, 1), (1, 4), (True, 2)):
        with pytest.raises(ValueError):
            complete(cases, dict(results=[dict(id=n) for n in ids]), locate, "r", retry)


def test_standalone_index_is_preserved_and_never_approved(monkeypatch, tmp_path):
    monkeypatch.setattr("coverage316.receipt", lambda *_: dict(results=[DECISION]))
    case = dict(CASE, claims=[(UID, "[15, 16]")])
    marker = audit_sources(tmp_path, [case], None)[UID]
    assert marker["marker"] and marker["ref"] is None and marker["original"] == DECISION
    note = dict(case, reading="book", pos=0, warning="w", note="Vegeu [15, 16].")
    replies = iter([dict(results=[dict(id=1, sentences=[1])]),
                    dict(results=[dict(id=1, coverage="present", excerpt=1, reason="Literal")])])
    monkeypatch.setattr("coverage316.receipt", lambda *_: next(replies))
    reports, states = summarize(audit_notes(tmp_path, [note], {UID: marker}, None))
    assert states[UID] == "marker" and not reports[0]["retained"] and not reports[0]["local"]
    monkeypatch.setattr("coverage316.receipt", lambda *_: dict(results=[DECISION]))
    assert "marker" not in audit_sources(tmp_path, [dict(CASE, claims=[(UID, "Creix [15, 16]")])], None)[UID]
