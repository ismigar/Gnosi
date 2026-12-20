"""Revisions are private candidates, not replacements for the autonomous result."""
from copy import deepcopy
import hashlib
import socket

import pytest

from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_edition import revalidate
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf, _TEST_QUOTE


@pytest.fixture
def case(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Unexpected network access")
    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    pdf = _demo_pdf(tmp_path)
    origin = finalize_origin(dict(kind="pdf", input_order=0, label="Book",
        segments=[dict(text=_TEST_QUOTE, locator=dict(page=1))]))
    segment = origin["segments"][0]["id"]
    citation = dict(quote=_TEST_QUOTE, page=1)
    original = dict(title="Inaccurate", body_md="Inaccurate", review_status="pending",
                    citations=[dict(segment_id=segment, quote=_TEST_QUOTE)])
    plan = dict(notes=[original, deepcopy(original)])
    revision = dict(title="Persistent citation highlights", body_md=_TEST_QUOTE + ".",
                    replaces=[1, 2], reason="Merge two descriptions of the same example.", citations=[citation])
    lines = ["Persistent citation highlights span multiple lines in this portable PDF fixture.",
             "The example shows the citation in a portable PDF.",
             "The highlighted passage runs across multiple lines in the document.",
             "The citation remains visible across the lines of the example."]
    answer = dict(summary="\n".join([lines[0], "<resource-thesis>", *lines, "</resource-thesis>"]),
                  support=[dict(sentence=i, finding=1) for i in range(1, 6)])
    edition = dict(plan_hash=canonical_hash(plan), origin_hash=canonical_hash(origin),
                   edits=[revision], coverage=[dict(segment_id=segment, reason="One example")],
                   findings=[dict(citation)], answer=answer)
    return plan, edition, origin, pdf, hashlib.sha256(pdf.read_bytes()).hexdigest(), "en"


def test_recheck_merged_pending_notes_without_modifying_input(case):
    before = deepcopy(case)
    result = revalidate(*case)
    assert case == before and not result["automatic_approval"]
    assert result["pending_originals"] == [1, 2]
    assert len(result["notes"]) == 1 and not result["issues"]


@pytest.mark.parametrize("change", ["plan", "source", "pdf", "drop", "duplicate", "page", "quote", "finding"])
def test_stale_or_incomplete_correction_is_rejected(case, change):
    plan, edition, origin, pdf, *_ = case
    edit = edition["edits"][0]
    if change == "plan":
        plan["notes"][0]["body_md"] = "Newer text"
    elif change == "source":
        origin["segments"][0]["text"] += " Extra"
    elif change == "pdf":
        pdf.write_bytes(b"changed")
    elif change == "drop":
        edit["replaces"].pop()
    elif change == "duplicate":
        edit["replaces"] = [1, 1]
    elif change == "page":
        edit["citations"][0]["page"] = 2
    elif change == "quote":
        edit["citations"][0]["quote"] = "invented"
    else:
        edition["findings"][0]["quote"] = "invented"
    with pytest.raises(ValueError):
        revalidate(*case)


def test_recheck_finds_new_conflicts_in_both_fields_and_missing_support(case):
    edit = case[1]["edits"][0]
    edit.update(title="The PDF contains 300 highlights.", body_md="There are 450 citations.")
    case[1]["answer"]["support"].pop()
    result = revalidate(*case)
    assert set(result["notes"][0]["claim_findings"]) == {"title", "body_md"}
    assert "unlinked synthesis sentence" in result["issues"]
