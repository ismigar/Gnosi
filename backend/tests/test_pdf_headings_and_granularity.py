"""Tests for PDF typographic heading hierarchy, section-aware chunking, and reading granularity."""

from __future__ import annotations

from types import SimpleNamespace

from backend.domains.llm_wiki.chunking import reading_chunks
from backend.domains.llm_wiki.pdf_headings import (
    apply_pdf_heading,
    detect_pdf_typographic_headings,
    merge_pdf_section,
)
from backend.domains.llm_wiki.reading_granularity import (
    granularity_instruction,
    granularity_review_instruction,
    normalize_granularity,
)
from backend.domains.llm_wiki.reading_identity import (
    identity_parts,
    reading_identity,
    resume_semantic_state,
)
from backend.domains.llm_wiki.source_structure import HeadingContext


class _FakePdfPage:
    def __init__(self, runs: list[tuple[str, float, bool, float]]) -> None:
        self._runs = runs

    def extract_text(self, *, visitor_text=None) -> str:
        if visitor_text is not None:
            for text, size, bold, y_pos in self._runs:
                font_dict = {"/BaseFont": "/Helvetica-Bold" if bold else "/Helvetica"}
                visitor_text(text, [1, 0, 0, 1, 0, 0], [1, 0, 0, 1, 0, y_pos], font_dict, size)
        return "\n\n".join(text for text, *_ in self._runs)


def test_detect_pdf_typographic_headings_builds_hierarchy_and_ignores_running_headers() -> None:
    pages = [
        _FakePdfPage([
            ("Running Book Header", 10.0, False, 760.0),
            ("Chapter 1 Foundations", 18.0, True, 700.0),
            ("1.1 Why Structure Matters", 14.0, True, 660.0),
            ("Body paragraph explaining the core idea in normal text size across the page.", 11.0, False, 620.0),
            ("1.2 Practical Application", 14.0, True, 560.0),
            ("Another body paragraph with regular typography and full sentences.", 11.0, False, 520.0),
        ]),
        _FakePdfPage([("Running Book Header", 10.0, False, 760.0), ("Body continuation on page two.", 11.0, False, 700.0)]),
        _FakePdfPage([("Running Book Header", 10.0, False, 760.0), ("Body continuation on page three.", 11.0, False, 700.0)]),
        _FakePdfPage([("Running Book Header", 10.0, False, 760.0), ("Body continuation on page four.", 11.0, False, 700.0)]),
    ]
    detected = detect_pdf_typographic_headings(SimpleNamespace(pages=pages))
    page_one = detected[1]
    assert "running book header" not in page_one
    assert page_one["chapter 1 foundations"] == 1
    assert page_one["1.1 why structure matters"] == 2
    assert page_one["1.2 practical application"] == 2

    structure = HeadingContext(prefix="pdf-typo:")
    assert apply_pdf_heading(structure, "Chapter 1 Foundations", page_one, base_depth=0, base_title="")
    assert apply_pdf_heading(structure, "1.1 Why Structure Matters", page_one, base_depth=0, base_title="")
    locator_one = merge_pdf_section({}, structure)
    assert [node["title"] for node in locator_one["section_path"]] == [
        "Chapter 1 Foundations",
        "1.1 Why Structure Matters",
    ]
    assert apply_pdf_heading(structure, "1.2 Practical Application", page_one, base_depth=0, base_title="")
    locator_two = merge_pdf_section({}, structure)
    assert [node["title"] for node in locator_two["section_path"]] == [
        "Chapter 1 Foundations",
        "1.2 Practical Application",
    ]
    # Heading joined into the start/middle of a body paragraph by pypdf extraction
    assert apply_pdf_heading(
        structure,
        "Intro lead 1.1 Why Structure Matters Body text continues immediately after heading.",
        page_one,
        base_depth=0,
        base_title="",
    )
    locator_three = merge_pdf_section({}, structure)
    assert [node["title"] for node in locator_three["section_path"]] == [
        "Chapter 1 Foundations",
        "1.1 Why Structure Matters",
    ]


def test_reading_chunks_keeps_subsections_intact_and_splits_at_subsection_boundaries() -> None:
    structure = HeadingContext(prefix="pdf-typo:")
    structure.push(1, "Part I")
    structure.push(2, "Subsection A")
    loc_a = structure.locator()
    structure.push(2, "Subsection B")
    loc_b = structure.locator()
    origin = {
        "origin_id": "doc-1",
        "label": "book.pdf",
        "kind": "pdf",
        "segments": [
            {"id": "s1", "text": "Subsection A", "locator": {"page": 1, "paragraph": 1, **loc_a}},
            {"id": "s2", "text": "First paragraph of A.", "locator": {"page": 1, "paragraph": 2, **loc_a}},
            {"id": "s3", "text": "Second paragraph of A.", "locator": {"page": 2, "paragraph": 1, **loc_a}},
            {"id": "s4", "text": "Subsection B", "locator": {"page": 2, "paragraph": 2, **loc_b}},
            {"id": "s5", "text": "First paragraph of B.", "locator": {"page": 2, "paragraph": 3, **loc_b}},
        ],
    }
    chunks = reading_chunks([origin], budget=4096, count=lambda text: len(text))
    assert len(chunks) == 2
    assert [seg["id"] for seg in chunks[0]["segments"]] == ["s1", "s2", "s3"]
    assert chunks[0]["section"] == "Subsection A"
    assert [seg["id"] for seg in chunks[1]["segments"]] == ["s4", "s5"]
    assert chunks[1]["section"] == "Subsection B"


def test_granularity_normalization_instructions_and_identity_isolation() -> None:
    assert normalize_granularity(None) == "balanced"
    assert normalize_granularity("unknown") == "balanced"
    assert normalize_granularity("ESSENTIAL") == "essential"
    assert normalize_granularity("exhaustive") == "exhaustive"
    assert "core theses" in granularity_instruction("essential").lower()
    assert "0 to 1 note" in granularity_instruction("essential").lower()
    assert "1 to 2 notes" in granularity_instruction("balanced").lower()
    assert "never one note per paragraph" in granularity_instruction("balanced").lower()
    assert "maximum detail" in granularity_instruction("exhaustive").lower()
    assert "essential granularity" in granularity_review_instruction("essential").lower()
    assert "balanced granularity" in granularity_review_instruction("balanced").lower()
    assert "exhaustive granularity" in granularity_review_instruction("exhaustive").lower()

    chunks = [{"id": "chunk-1", "segments": [{"id": "s1", "text": "Idea."}]}]
    default_id = reading_identity("rev-1", chunks, [], [])
    balanced_id = reading_identity("rev-1", chunks, [], [], granularity="balanced")
    essential_id = reading_identity("rev-1", chunks, [], [], granularity="essential")
    exhaustive_id = reading_identity("rev-1", chunks, [], [], granularity="exhaustive")
    assert default_id == balanced_id
    assert len({balanced_id, essential_id, exhaustive_id}) == 3

    saved_state = {
        "engine": 2,
        "identity": balanced_id,
        "identity_parts": identity_parts("rev-1", chunks, [], [], granularity="balanced"),
        "reading_context": "ctx-1",
        "plans": {"chunk-1": {"notes": []}},
    }
    essential_parts = identity_parts("rev-1", chunks, [], [], granularity="essential")
    assert resume_semantic_state(saved_state, essential_id, essential_parts, "ctx-1") is None
