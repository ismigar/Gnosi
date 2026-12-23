"""Offline recovery, attribution and verification panel boundaries."""
from copy import deepcopy
import json

import pytest

from backend.services.reading_source_fields import units
from backend.services.reading_source_recovery import anchors, restore_links
from backend.services.reading_source_trial import _REVIEW, _VERIFY, _run
from backend.services.reading_source_wire import compact
from backend.tests.test_llm_wiki_pdf_annotations import _TEST_QUOTE, _demo_pdf
from backend.tests.test_reading_source_trial import draft


def refs(ids):
    return dict(citations=[dict(page=1, quote=x) for x in ids])


def test_recover_only_from_original_anchors_without_cascading():
    before = [refs("ab"), refs("d")]
    ideas = [refs("abc"), refs("d")]
    notes, additions = restore_links(ideas, before)
    assert before == [refs("ab"), refs("d")]
    assert notes == [refs("abc"), refs("d")]
    assert anchors(ideas, notes) == [[1], [2]]
    assert additions == [dict(note=1, page=1, quote="c")]
    assert restore_links(ideas, notes) == (notes, [])
    with pytest.raises(ValueError):
        restore_links(ideas + [refs("bce")], before)


@pytest.mark.parametrize("drafts", [["ab", "bc"], ["a"], ["abde"], ["xy"]])
def test_unresolved_overlap_never_invents_a_target(drafts):
    with pytest.raises(ValueError):
        restore_links([refs("abc")], [refs(x) for x in drafts])


@pytest.mark.parametrize("role", [_REVIEW, _VERIFY])
@pytest.mark.parametrize("defect", ["none", "foreign", "missing", "incomplete"])
def test_split_preserves_global_ids_context_and_negative_checks(role, defect):
    notes = [dict(title=f"Topic {i}", body_md="It may rain. " * 9, thesis=["Rain is possible."],
                  citations=[dict(page=1, quote=_TEST_QUOTE)]) for i in range(2)]
    data = dict(notes=notes, source=[dict(page=1, text=_TEST_QUOTE)])
    if role == _VERIFY:
        data["original"] = deepcopy(notes)
    seen = []

    def transport(prompt, schema, phase):
        packet = json.loads(prompt)
        keys = packet["check_units"]
        assert keys == schema["properties"]["checks"]["items"]["properties"]["target"]["enum"]
        assert set().union(*(n["sentences"] for n in packet["notes"])) == units(notes).keys()
        assert 0 < len(keys) <= 8 and not set(keys).intersection(seen)
        if seen and defect == "foreign":
            keys.append(seen[0])
        if seen and defect == "missing":
            keys.pop()
        if seen and defect == "incomplete":
            return '{"checks":['
        seen.extend(keys)
        return json.dumps(dict(checks=[
            dict(cover="direct", target=key, source="S1", status="contradiction" if key == "N1S1" else "faithful",
                 reason="Compared with source") for key in keys]))

    if defect == "none":
        result = json.loads(compact(transport)(role, data))
        assert set(seen) == units(notes).keys()
        assert [x["unit"] for x in result["checks"] if x["status"] == "contradiction"] == ["N1S1"]
    else:
        with pytest.raises(ValueError):
            compact(transport)(role, data)


@pytest.mark.parametrize("omit", ["review", "verify", None])
def test_proposed_link_requires_two_explicit_checks(tmp_path, monkeypatch, omit):
    from backend.services import reading_source_trial as trial

    pdf = _demo_pdf(tmp_path, context_repetitions=0)
    words = _TEST_QUOTE.split()
    quotes = [" ".join(words[:2]), " ".join(words[2:4]), " ".join(words[4:])]
    monkeypatch.setattr("backend.services.reading_source_wire._split", lambda _: quotes)
    # Isolate the source-link contract from independent PDF prose quality tests.
    monkeypatch.setattr(trial, "_check", lambda *args: dict(edits=args[-1]))
    roles = []

    def transport(prompt, schema, role):
        roles.append(role)
        data = json.loads(prompt)
        if role == "inventory":
            return json.dumps(dict(ideas=[dict(claim="Source", context="Document", spans=["S1", "S2", "S3"])]))
        if role == "read":
            note = draft()["notes"][0]
            del note["citations"]
            return json.dumps(dict(notes=[dict(note, spans=["S1", "S2"])]))
        assert data["proposed_links"] == [dict(note=1, span="S3")]
        assert data["notes"][0]["spans"] == ["S1", "S2", "S3"]
        if role == "verify":
            assert data["original"][0]["spans"] == ["S1", "S2"]
        return json.dumps(dict(checks=[
            dict(cover="direct", target=key, source="S1" if role == omit else "S3", status="faithful", reason="Supported")
            for key in data["check_units"]]))

    ask = compact(transport)
    result = _run(pdf, 1, 1, "en", ask, ask, planned=True)
    assert len(result["draft"][0]["citations"]) == 2
    if omit:
        assert result["issue"] == "Unconfirmed evidence link" and "edition" not in result
        assert roles[-1] == omit
    else:
        assert result["status"] == "candidate" and not result["automatic_approval"]


def test_repeated_span_cannot_create_a_majority_or_break_a_tie():
    with pytest.raises(ValueError, match="Ambiguous"):
        restore_links([refs("aab")], [refs("a")])
    with pytest.raises(ValueError, match="Ambiguous"):
        restore_links([refs("aabc")], [refs("ab"), refs("bc")])
    distinct = refs("aab")
    distinct["citations"][1]["page"] = 2
    before = dict(citations=distinct["citations"][:2])
    restored, added = restore_links([distinct], [before])
    assert restored == [distinct] and added == [dict(note=1, page=1, quote="b")]
