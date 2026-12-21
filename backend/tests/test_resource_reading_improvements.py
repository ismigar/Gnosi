"""Offline behavior checks for incremental source reading and verification."""
from copy import deepcopy
import json
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image, ImageDraw
import pytest

from backend.domains.llm_wiki import scan_text_check
from backend.domains.llm_wiki.chunking import reading_chunks
from backend.domains.llm_wiki.incremental_reading import reusable_drafts
from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki.reading_coherence import coherence_observations
from backend.domains.llm_wiki.reading_identity import canonical_hash, identity_parts
from backend.domains.llm_wiki.review_page_planning import page_boundary, review_sources, scanned_prose
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_review_execution import review_window
from backend.services import reading_correction_facsimile as visual
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_semantic_reading import setup


def test_scan_needs_regular_prose_and_not_a_complex_layout():
    text = "This ordinary line of printed prose describes the whole argument in full.\n" * 17
    assert scanned_prose(text, [("digest", 800, 1200)], 400, 600)
    assert not scanned_prose(text + "A    B", [("digest", 800, 1200)], 400, 600)
    assert not scanned_prose(text, [("digest", 800, 500)], 400, 600)
    assert not scanned_prose(text + "A = B", [("digest", 800, 1200)], 400, 600)


def test_second_ocr_requires_literal_agreement_confidence_and_all_ink():
    page = Image.new("RGB", (500, 500), "white")
    draw = ImageDraw.Draw(page)
    rows = ["header"]
    for i in range(100):
        x, y = 10 + i % 10 * 42, 15 + i // 10 * 40
        draw.text((x, y), "claim", fill="black")
        rows.append(f"5\t1\t1\t1\t1\t1\t{x}\t{y}\t32\t15\t97\tclaim")
    tsv = "\n".join(rows)
    text = "claim " * 100
    assert scan_text_check.agrees(page, text, tsv)
    assert not scan_text_check.agrees(page, "no " + text, tsv)
    assert not scan_text_check.agrees(page, text, tsv.replace("97\tclaim", "89\tclaim"))
    draw.line((5, 460, 400, 460), fill="black")
    assert not scan_text_check.agrees(page, text, tsv)


def test_verified_scan_keeps_the_same_reviewer_and_escalates_every_uncertain_case(monkeypatch):
    segment = {"id": "p", "text": "source", "locator": {"page": 1}}
    reader = SimpleNamespace(pdf_visual_pages={"doc": {1: ("scanned_prose",)}},
        origins=[{"origin_id": "doc", "segments": [segment]}],
        pdf_origin_file=lambda _: ("sample", "digest"),
        chunks=[{"kind": "pdf", "origin_id": "doc", "origin_label": "Book", "segments": [segment]}])
    check = Mock(return_value=True)
    monkeypatch.setattr(scan_text_check, "corroborate", check)
    monkeypatch.setattr(visual, "with_visual_pages", lambda runtime, *args, **kw: (runtime, {"image": True}))
    reviewer = object()

    def route(**extra):
        payload = {"notes": [{"primary": {"text": "source", "document": "Book", "location": {"page": 1}}}], **extra}
        runtime, result = visual.attach_review_visual_pages(reviewer, reader, [dict(segment, origin_label="Book")], payload)
        assert runtime is reviewer
        return result

    assert route()["corroborated_scan"]["page"] == 1
    assert route(prior_findings={"a": 1})["image"]
    assert route(provisional_review={"questions": ["why"]})["image"]
    assert route(notes=[{"validation_issues": ["bad quote"]}])["image"]
    reader.pdf_visual_pages["doc"][1] = ("image", "table_or_columns")
    assert route()["image"]
    check.assert_called_once()


def test_shared_page_grouping_never_overrides_an_explicit_retry_limit():
    reader, _, _ = setup(count=3)
    entries = [{"note": {"title": str(i)}} for i in range(3)]
    keys = ReviewCheckpointKeys(entries, [[], [], []])
    layout = {i: ("doc", 1) for i in range(3)}
    state = {"reviewed_groups": {}, "page_planning": 1}
    batch, specialist = review_window(reader, state, entries, 0, {1}, keys, layout)
    assert specialist and len(batch) == 3
    state["review_range_limits"] = {"0": 1}
    assert len(review_window(reader, state, entries, 0, {1}, keys, layout)[0]) == 1
    assert page_boundary(0, 3, {0: ("a", 1), 1: ("a", 1), 2: ("a", 2), 3: ("a", 2)}) == 2


def test_anticipation_adds_whole_pages_only_with_unambiguous_ownership():
    primary = {"id": "one", "text": "See p. 8 for details.", "origin_label": "A", "locator": {"page": 1}}
    more = [dict(primary, id=str(i), text="evidence" * 5, locator={"page": 8}) for i in range(2)]
    chunks = [{"origin_label": "A", "origin_id": "one"}]
    target = (0, 0, {}, primary, [primary])

    def retrieve(limit):
        return review_sources(chunks, [primary, *more], [target], [], len, limit, lambda *_: [])

    assert retrieve(1200) == more
    assert not retrieve(300)
    chunks.append({"origin_label": "A", "origin_id": "two"})
    assert not retrieve(1200)


def test_coherence_flags_do_not_rewrite_or_merge_notes():
    text = "These distinct leading concepts establish material connections between several separate philosophical arguments."
    notes = [{"title": "Original", "body_md": text}, {"title": "Copy", "body_md": text},
             {"title": "Other", "body_md": text.replace("establish", "not establish")},
             {"title": "Distinct leading concepts", "body_md": "Short", "citations": [{"quote": "long " * 65}]}]
    notes.extend({"title": str(i), "body_md": "Brief", "source_segment_id": "s"} for i in range(4))
    original = deepcopy(notes)
    warnings = coherence_observations(notes, "Catalan")
    assert len(warnings) == 5 and notes == original
    assert "contradicció" in warnings[1] and "relació" in warnings[4]
    assert not coherence_observations([notes[3] | {"citations": []},
        {"title": "Another", "body_md": "[[Distinct leading concepts]]"}], "ca")


def _audit(prompt, validate, timeout):
    request = json.loads(prompt)
    if request["phase"] == "source-synthesis":
        answer = {"summary": "The author rejects the opponent's claim."}
    else:
        answer = {"assessment": "Source checked.", "evidence_quote": request["original"]["text"],
                  "unresolved_issues": [], "changes": []}
    validate(answer)
    return json.dumps(answer), "audit-model"


def test_reprocessing_rebinds_only_unchanged_sources_and_reviews_every_new_draft(monkeypatch):
    reader, calls, checkpoints = setup(count=12)
    audited = []

    def audit(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-audit":
            audited.append(request["original"]["text"])
        return _audit(prompt, validate, timeout)

    attach_reviewer(reader, audit)
    reader.dependencies.batch_size = 1
    monkeypatch.setattr("backend.domains.llm_wiki.semantic_context.relevant", lambda *_a, **_kw: [])
    reader.run()
    old = checkpoints["new", "semantic-state"]
    original = deepcopy(old)
    changed = deepcopy(reader.origins[0])
    changed["segments"][4]["text"] += " A new example."
    origin = finalize_origin(changed)
    reader.origins = [origin]
    reader.chunks = reading_chunks([origin], budget=1500, count=reader.dependencies.count_tokens)
    reader.job_id = "revised"
    parts = identity_parts("semantic-v1", reader.chunks, [], [])
    args = (parts, old["reading_context"], reader.origins, reader.chunks, [])
    seeded = reusable_drafts(old, *args, "reviewer-sol-medium")
    assert set(seeded["plans"]) == {f"chunk-{i}" for i in range(1, 13) if i not in (4, 5, 6)}
    assert not reusable_drafts(old, *args, "different")
    assert not reusable_drafts(old, {**parts, "granularity": "essential"}, *args[1:], "reviewer-sol-medium")
    assert old == original
    calls.clear()
    audited.clear()
    reader.dependencies.draft_source = {"job": "new", "digest": canonical_hash(seeded)}
    engine = SemanticReader(reader)
    assert not engine.state["reviewed_groups"] and not engine.state.get("independent_reviews")
    result, _ = engine.run()
    reused = [k for k, r in engine.state["independent_reviews"].items() if r.get("reused")]
    assert reused and len(audited) + len(reused) == 12
    assert any("A new example." in text for text in audited)
    assert sum(len(c["primary_passages"]) for c in calls if c["phase"] == "interpret") == 3
    assert sum(len(c["notes"]) for c in calls if c["phase"] == "verify") == 12
    assert {n["source_segment_id"] for n in result["notes"]} == {s["id"] for s in origin["segments"]}
    old["plans"]["chunk-1"]["notes"][0]["body_md"] = "modified"
    with pytest.raises(RuntimeError, match="reading_estimate_changed"):
        SemanticReader(reader)


def test_repeated_dimensions_do_not_hide_distinct_scans(tmp_path):
    from hashlib import sha256
    from backend.domains.llm_wiki.pdf_visual_pages import detect_visual_pdf_pages

    pages = [Image.new("L", (600, 800), 255) for _ in range(4)]
    for i, page in enumerate(pages):
        ImageDraw.Draw(page).line((50, 40, 100 + 50 * i, 700), fill=0, width=5)
    path = tmp_path / "scans.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    assert detect_visual_pdf_pages(path, sha256(path.read_bytes()).hexdigest()) == {i: ("image",) for i in range(1, 5)}
    pages[0].save(path, save_all=True, append_images=pages[:1] * 3)
    assert not detect_visual_pdf_pages(path, sha256(path.read_bytes()).hexdigest())


def test_independent_review_finds_flagged_passages_on_both_sides_of_reused_drafts(monkeypatch):
    from backend.domains.llm_wiki import review_selection
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    from backend.domains.llm_wiki.semantic_context import extraction_groups

    reader, _, _ = setup(count=8)
    monkeypatch.setattr(review_selection, "sample_passages", lambda *a, **kw: set())
    pending = [reader.chunks[i] for i in (0, 4, 5)]
    batches = extraction_groups(reader.chunks, pending, lambda _: 10, 10000, 4)
    observations = {}
    for batch in batches:
        group, pending = pending[:len(batch)], pending[len(batch):]
        key = "semantic-extract-" + fingerprint([c["id"] for c in group])[:20]
        observations[key] = {"review_passages": [s["id"] for c in group for s in c["segments"]]}
    assert review_selection.selected_passages(reader.chunks, {"observations": observations}) == {
        s["id"] for i in (0, 4, 5) for s in reader.chunks[i]["segments"]}
    assert len(batches) == 2
