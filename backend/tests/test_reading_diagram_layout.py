"""Reading review recognizes source layout without treating labels as a sentence."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.domains.llm_wiki.pdf_visual_pages import detect_visual_pdf_pages
from backend.services.llm_wiki_reading_runtime import ReadingRuntime
from backend.services.reading_correction_facsimile import attach_review_visual_pages, bind_image, review_layout_targets
from backend.services.reading_visual_message import validate_reading_crop


@pytest.fixture
def diagram_pdf(tmp_path: Path) -> tuple[Path, str]:
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    }))
    for first_x, inset_x in [(100, 290), (100, 100)]:
        page = writer.add_blank_page(width=1200, height=800)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        labels = [(first_x, 710, "A change in conditions"), (inset_x, 662, "affects"),
                  (inset_x, 643, "J."), (first_x, 609, "First observation"),
                  (first_x, 591, "Second observation"), (first_x, 572, "Third observation"),
                  (first_x, 450, "This is conventional running prose, and it has no visual relationship to those labels."),
                  (665, 661, "An unrelated neighboring column is not part of the structured figure.")]
        stream = DecodedStreamObject()
        stream.set_data(" ".join(f"BT /F1 14 Tf {x} {y} Td ({label}) Tj ET" for x, y, label in labels).encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    path = tmp_path / "layout.pdf"
    writer.write(path)
    with path.open("rb") as stream:
        return path, file_digest(stream, "sha256").hexdigest()


def test_locates_positioned_labels_but_not_regular_aligned_lines(diagram_pdf: tuple[Path, str]) -> None:
    path, digest = diagram_pdf
    assert detect_visual_pdf_pages(path, digest, {1, 2}) == {1: ("positioned_labels",)}
    assert detect_visual_pdf_pages(path, "wrong PDF digest", {1}) == {}


@dataclass(frozen=True)
class Runtime:
    model: str
    provider: str = "fixture"
    input_budget: int = 100_000
    correction_crop: bytes | None = None

    @staticmethod
    def count_tokens(s: str) -> int:
        return len(s)


def test_visual_review_binds_only_its_source_and_cannot_use_unbound_image(monkeypatch, diagram_pdf: tuple[Path, str]) -> None:
    from backend.agent import model_catalog

    path, digest = diagram_pdf
    detected = detect_visual_pdf_pages(path, digest, {1, 2})
    monkeypatch.setattr(model_catalog, "catalog_model_metadata_index", lambda: {"fixture:vision": {"tags": ["vision"]}})
    primary = {"id": "p1", "text": "affects", "locator": {"page": 1}, "origin_label": "layout.pdf"}
    other = {**primary, "id": "other", "origin_label": "other.pdf"}
    reader = SimpleNamespace(
        title="fixture", language="English", pdf_visual_pages={"doc": detected, "other": detected},
        pdf_origin_file=lambda origin: (str(path), digest) if origin == "doc" else None,
        chunks=[
            {"kind": "pdf", "origin_id": "doc", "origin_label": "layout.pdf", "segments": [primary]},
            {"kind": "pdf", "origin_id": "other", "origin_label": "other.pdf", "segments": [other]},
        ],
    )
    reviewer = Runtime("vision")
    payload = {"instruction": "Keep all supported evidence.", "notes": []}
    bound, request = attach_review_visual_pages(reviewer, reader, [primary], payload)
    assert bound.correction_crop is not None
    assert request["layout_evidence"] == {"document": "layout.pdf", "pages": {"1": ("positioned_labels",)}}
    assert request["visual_pages"]["pages"] == [1]
    assert "reconstructed verbatim sentence" in request["instruction"]

    operation = SimpleNamespace(operation="knowledge.process-source.phase", max_model_calls=1, tool_mode="none", data={})
    bind_image(operation, {**request, "phase": "verify"}, bound.correction_crop)
    validate_reading_crop(operation, bound.correction_crop)
    with pytest.raises(ValueError, match="Changed visual page facsimile"):
        bind_image(operation, {**request, "phase": "verify"}, b"different contents")
    with pytest.raises(ValueError, match="requires the bound visual evidence"):
        bind_image(operation, {**request, "phase": "verify"}, None)

    assert attach_review_visual_pages(reviewer, reader, [primary, other], payload) == (reviewer, payload)
    unrelated = {**primary, "id": "unrelated"}
    assert review_layout_targets(reader, [unrelated, primary, other, primary]) == {1, 2, 3}
    assert attach_review_visual_pages(reviewer, reader, [unrelated], payload) == (reviewer, payload)
    text = Runtime("text")
    fallback, known_layout = attach_review_visual_pages(text, reader, [primary], payload)
    assert fallback is text and "layout_evidence" in known_layout and "visual_pages" not in known_layout


def test_visual_verify_has_bound_single_call_but_regular_verify_keeps_repair_budget() -> None:
    actor = SimpleNamespace(_structured_operation=Mock())
    request = {"phase": "verify", "reading_engine": "semantic", "notes": [{}, {}]}
    ReadingRuntime._reading_operation(actor, "prompt", {}, 20, request)
    assert actor._structured_operation.call_args.args[3:] == (2, {"reading_review_notes": 2})
    ReadingRuntime._reading_operation(actor, "prompt", {}, 20, {**request, "visual_pages": {}})
    assert actor._structured_operation.call_args.args[3:] == (1, {"reading_review_notes": 2})
