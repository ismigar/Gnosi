"""Extraction-level regressions for PDF body headings and printed contents."""

from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from backend.domains.llm_wiki.documents import extract_pdf, split_paragraphs
from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki.pdf_headings import detect_pdf_typographic_headings
from backend.domains.llm_wiki.pdf_hierarchy import recover_pdf_hierarchy
from backend.domains.llm_wiki.source_structure import HeadingContext, section_path


def _segments(*texts: str) -> list[dict[str, Any]]:
    return [
        {"text": text, "locator": {"page": i, "paragraph": 1}} for i, text in enumerate(texts, 1)
    ]


def _titles(segment: dict[str, Any]) -> list[object]:
    return [node["title"] for node in section_path(segment["locator"])]


def test_reconcile_contents_and_chained_titles_without_changing_evidence() -> None:
    segments = _segments(
        "ÍNDICE I. Planning 8 I.1. Sources 8 I.1.1. Primary sources 9",
        "I.1.1.1. Libraries 10 I.1.1.1.1. Finding books 11 I.2. Review 12",
        "I. Planning I.1. Sources The first paragraph follows the two titles.",
        "I.1.1. Primary sources First, we need sources.",
        "I.1.1.1. Libraries A library has many resources.",
        "I.1.1.1.1. Finding books Here we discuss the process.",
        "For example I.2. Review in another chapter.",
        "I.2. Example numbering 1.1. A title 1.1.1. Another title",
        "I.2. Review Discussion follows.",
    )
    before = finalize_origin({"kind": "pdf", "segments": segments})
    recover_pdf_hierarchy(segments, {}, {1: {"índice": 1}, 2: {"i.1.1.1. libraries": 2}})
    assert not any(_titles(segment) for segment in segments[:2])
    expected = [
        "I. Planning",
        "I.1. Sources",
        "I.1.1. Primary sources",
        "I.1.1.1. Libraries",
        "I.1.1.1.1. Finding books",
    ]
    assert [_titles(segment) for segment in segments[5:8]] == [expected] * 3
    assert _titles(segments[-1]) == ["I. Planning", "I.2. Review"]
    after = finalize_origin({"kind": "pdf", "segments": segments})
    assert before["origin_id"] == after["origin_id"]
    original, enriched = before["segments"], after["segments"]
    assert isinstance(original, list) and isinstance(enriched, list)
    assert [s["id"] for s in original] == [s["id"] for s in enriched]


def test_bookmarks_repeated_paths_and_skips() -> None:
    native = HeadingContext("pdf:")
    native.push(1, "Book")
    native.push(2, "Foundations")
    bookmarks = {1: native.locator(), 7: {}}
    segments = _segments(
        "1 Foundations",
        "1.1 Methods",
        "1.1.2.3 Detail",
        "1.2.3 Detail",
        "1.2.3 Detail",
        "More prose.",
        "Unassigned page.",
    )
    recover_pdf_hierarchy(segments, bookmarks, {})
    assert _titles(segments[2]) == ["Book", "Foundations", "1.1 Methods", "1.1.2.3 Detail"]
    assert _titles(segments[3]) == _titles(segments[4]) == ["Book", "Foundations", "1.2.3 Detail"]
    assert (
        segments[3]["locator"]["section_path"][-1]["key"]
        != segments[4]["locator"]["section_path"][-1]["key"]
    )
    assert _titles(segments[5]) == _titles(segments[4])
    assert not _titles(segments[6])


def test_plain_list_and_isolated_numbers_are_not_a_hierarchy() -> None:
    segments = _segments("1. One", "2. Two", "3. Three", "See 4.1.1 Example", "7.4. Unrelated")
    recover_pdf_hierarchy(segments, {}, {})
    assert not any(_titles(segment) for segment in segments)


def test_extract_pdf_uses_original_line_boundaries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    text = "1 Root\nIntroductory paragraph.\n\n1.1 Second\nMore prose in the next paragraph."
    reader = SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: text)])
    monkeypatch.setattr("pypdf.PdfReader", lambda path: reader)
    monkeypatch.setattr("backend.domains.llm_wiki.media_structure.pdf_sections", lambda _: {})
    result = extract_pdf(
        tmp_path / "book.pdf",
        run_tesseract=lambda _: "",
        temporary_root=lambda: tmp_path,
        logger=logging.getLogger(__name__),
    )
    assert [segment["text"] for segment in result] == split_paragraphs(text)
    assert _titles(result[-1]) == ["1 Root", "1.1 Second"]


def test_typographic_depth_is_not_capped() -> None:
    def extract(*, visitor_text: Any) -> None:
        for index, size in enumerate([24, 22, 20, 18, 16, 14, 10]):
            text = f"Tier {index}" if index < 6 else "Normal body text. " * 20
            visitor_text(text, None, [1, 0, 0, 1, 0, 720 - 50 * index], {}, size)

    pages = [SimpleNamespace(extract_text=extract)]
    detected = detect_pdf_typographic_headings(SimpleNamespace(pages=pages))
    assert detected[1]["tier 5"] == 6
    segments = _segments(*(f"Tier {index}" for index in range(6)))
    for segment in segments:
        segment["locator"]["page"] = 1
    recover_pdf_hierarchy(segments, {}, detected)
    assert len(_titles(segments[-1])) == 6


def test_ocr_conflicts_require_full_title_and_a_supported_parent() -> None:
    segments = _segments(
        "Contents II. Research 6 II.1. Theory 7 II.2. Methods 8 II.3. Limits 9",
        "II. Research II.1. Theory Opening paragraph.",
        "The preceding paragraph ends. 11.2. Methods This section has a misread numeral.",
        "II.3. Limitations would not match an exact title.",
    )
    recover_pdf_hierarchy(segments, {}, {})
    assert _titles(segments[-1]) == _titles(segments[-2]) == ["II. Research", "11.2. Methods"]


def test_partial_contents_allow_deeper_body_headings_and_numbers_in_prose() -> None:
    segments = _segments(
        "Contents 1. Chapter 1 1.1. Method 2",
        "1. Chapter We have 2 main hypotheses.",
        "1.1. Method A test.",
        "1.1.1. Data",
        "1.1.1.1. Results",
        "1.1.1.1.1. Limits",
    )
    recover_pdf_hierarchy(segments, {}, {})
    assert _titles(segments[1]) == ["1. Chapter"]
    assert _titles(segments[-1]) == ["1. Chapter", "1.1. Method", *[s["text"] for s in segments[3:]]]


@pytest.mark.parametrize("peer,visual", [("2. Second chapter", False), ("2. Second chapter", True),
                                         ("Discussion", True)])
def test_exit_numbered_subtree_for_peer_chapter(peer: str, visual: bool) -> None:
    items = _segments("1. First chapter", "1.1. Method", "1.1.1. Measurements", "1.1.1.1. Subject",
                      peer, "Conclusion")
    tiers = {i: {s["text"].lower(): i if i < 5 else i - 4} for i, s in enumerate(items, 1)}
    recover_pdf_hierarchy(items, {}, tiers if visual else {})
    assert len(_titles(items[3])) == 4
    assert _titles(items[4]) == [peer]
    assert _titles(items[5]) == ([peer, "Conclusion"] if visual else [peer])


@pytest.mark.parametrize("root,prose", [("1", "2 participants refused the interview"),
                                        ("1", "1 participant withdrew because"),
                                        ("I", "I reject this theory because")])
def test_bare_number_or_pronoun_in_prose_cannot_restart_a_chapter(root: str, prose: str) -> None:
    lines = [f"{root}. Chapter", f"{root}.1 method", f"{root}.1.1. Measurements",
             f"{root}.1.1.1. Subject", f"{root}.1.1.1.1. Data", prose, "More participants joined."]
    lines.append(f"{root}.2 Results")
    segments = _segments(*lines)
    segments[5]["text"] += " the conditions changed."
    recover_pdf_hierarchy(segments, {}, {}, first_lines=lines)
    assert _titles(segments[5]) == _titles(segments[6]) == lines[:5]
    assert _titles(segments[7]) == [lines[0], lines[7]]


def test_lowercase_chapter_supported_by_descendants_survives_quoted_prose() -> None:
    lines = ["1 introduction", "1.1 method", "1.1.1 setting", "1.1.1.1 program",
             "1.1.1.1.1 data", "Observation.", "2 «participants» van dir que", "Conclusion."]
    segments = _segments(*lines)
    segments[6]["text"] += " hi estaven d'acord."
    recover_pdf_hierarchy(segments, {}, {}, first_lines=lines)
    assert _titles(segments[5]) == lines[:5]
    assert _titles(segments[7]) == lines[:5]


def test_bare_capitalized_peer_can_share_a_paragraph_with_body_text() -> None:
    lines = ["1 First chapter", "1.1 Method", "1.1.1 Data", "2 Discussion", "Observation."]
    segments = _segments(*lines)
    segments[3]["text"] += " This is the final chapter."
    recover_pdf_hierarchy(segments, {}, {}, first_lines=lines)
    assert _titles(segments[-1]) == ["2 Discussion"]


def test_only_heading_candidates_determine_parentage_across_intervening_prose() -> None:
    lines = ["1 introduction", "I reject this theory.", "2 participants withdrew because",
             "1.1 method", "1.1.1 setting", "1.1.1.1 program", "1.1.1.1.1 data",
             "2 German participants withdrew because", "Others remained.", "2 Discussion", "2.1 Detail"]
    segments = _segments(*lines)
    for i in [2, 7]:
        segments[i]["text"] += " the conditions changed."
    segments[9]["text"] += " This is the final chapter."
    recover_pdf_hierarchy(segments, {}, {}, first_lines=lines)
    assert _titles(segments[6]) == _titles(segments[8]) == [lines[0], *lines[3:7]]
    assert _titles(segments[-1]) == lines[-2:]


@pytest.mark.parametrize("quote", ["“the conditions changed.”", "«the conditions changed.»"])
def test_wrapped_quotation_before_a_leaf_chapter(quote: str) -> None:
    lines = ["1 introduction", "1.1 methods", "1.1.1 setting", "1.1.1.1 program",
             "1.1.1.1.1 data", "2 German participants withdrew because", "Others remained.", "2 Discussion"]
    segments = _segments(*lines)
    segments[5]["text"] += " " + quote
    segments[-1]["text"] += " We discuss."
    recover_pdf_hierarchy(segments, {}, {}, first_lines=lines)
    assert _titles(segments[6]) == lines[:5]
    assert _titles(segments[7]) == lines[-1:]
