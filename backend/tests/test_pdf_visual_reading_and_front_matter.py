"""Regression tests for running-margin continuations, front-matter skipping, and visual PDF pages."""
from __future__ import annotations

from hashlib import file_digest, sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from backend.domains.llm_wiki.front_matter import build_omitted_chunk_plan, classify_non_substantive_chunks
from backend.domains.llm_wiki.pdf_page_context import page_edges, pdf_margin_layout
from backend.domains.llm_wiki.pdf_visual_pages import (
    VISUAL_PAGE_INSTRUCTION,
    detect_visual_pdf_pages,
    issue_requests_visual_check,
    render_visual_pages,
)
from backend.domains.llm_wiki.reading_quality import adjacent_originals
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.services.reading_correction_facsimile import bind_image


def _pdf_chunk(chunk_id: str, page: int, paragraphs: list[str], *, origin_id: str = "orig-1") -> dict[str, object]:
    return {
        "id": chunk_id,
        "origin_id": origin_id,
        "origin_label": "book.pdf",
        "kind": "pdf",
        "segments": [
            {
                "id": f"seg-p{page}-{idx}",
                "order": page * 100 + idx,
                "text": text,
                "locator": {"page": page, "paragraph": idx},
            }
            for idx, text in enumerate(paragraphs, start=1)
        ],
    }


def test_pdf_margin_layout_falls_back_to_literal_recurring_edge_when_pypdf_differs() -> None:
    extracted_header = "BOOK TITLE: METHOD IN FOUR TO RECOVER CONTROL (SELF-HELP..."
    chunks = [
        _pdf_chunk("c1", 124, [extracted_header, "Body paragraph ending mid-question?"]),
        _pdf_chunk("c2", 125, [extracted_header, "continuation on next page."]),
        _pdf_chunk("c3", 126, [extracted_header, "Another body paragraph."]),
    ]
    # pypdf saw an extra word ("STEPS") in the physical header band compared to the segment extractor.
    pypdf_header = "BOOK TITLE: METHOD IN FOUR STEPS TO RECOVER CONTROL (SELF-HELP..."
    origins: list[dict[str, object]] = [
        {
            "origin_id": "orig-1",
            "kind": "pdf",
            "_pdf_printed_margins": {
                124: (pypdf_header, ""),
                125: (pypdf_header, ""),
                126: (pypdf_header, ""),
            },
        }
    ]
    margins, slices = pdf_margin_layout(chunks, origins)
    assert slices == {}
    p125_header = {**chunks[1]["segments"][0], "origin_label": "book.pdf"}  # type: ignore[index]
    assert segment_source_key(p125_header) in margins

    edges = page_edges(chunks, margins=margins, body_slices=slices)
    assert "seg-p124-2" in edges
    assert any(after["id"] == "seg-p125-2" for _, after in edges["seg-p124-2"])

    neighbours = adjacent_originals(chunks, radius=1, skip=margins)
    neighbour_ids = [s["id"] for s in neighbours["seg-p124-2"]]
    assert "seg-p125-2" in neighbour_ids
    assert "seg-p125-1" not in neighbour_ids


def test_front_matter_skips_cover_toc_copyright_dedication_but_keeps_substantive_intro() -> None:
    chunks = [
        _pdf_chunk("c1", 1, ["Author Name", "BOOK TITLE", "Subtitle of the work"]),
        _pdf_chunk("c2", 2, ["Índice", "Portada", "Dedicatoria", "Introducción", "Capítulo 1"]),
        _pdf_chunk("c3", 3, ["© 2026 Editorial Example. ISBN 978-84-0000-000-0. Todos los derechos reservados."]),
        _pdf_chunk("c4", 4, ["Dedico este libro a mi familia y a quienes buscan serenidad."]),
        _pdf_chunk(
            "c5",
            5,
            [
                "INTRODUCCIÓN",
                "La ansiedad no es un defecto de carácter, sino un sistema de alarma biológico que se activa ante amenazas percibidas. En este libro analizaremos cómo funciona ese mecanismo y qué prácticas concretas permiten regularlo.",
            ],
        ),
        _pdf_chunk("c6", 6, ["Capítulo 1. Comprender el miedo desde la neurobiología y la conducta cotidiana."]),
        _pdf_chunk("c7", 7, ["El sistema nervioso autónomo responde automáticamente antes de que intervenga el razonamiento."]),
        _pdf_chunk("c8", 8, ["Agradecimientos", "Gracias a mis pacientes, colegas y editores por su apoyo constante."]),
    ]
    skipped = classify_non_substantive_chunks(chunks)
    assert set(skipped) == {"c1", "c2", "c3", "c4", "c8"}
    assert "c5" not in skipped
    assert "c6" not in skipped
    assert "c7" not in skipped

    plan = build_omitted_chunk_plan(chunks[0], skipped["c1"])
    assert plan["notes"] == []
    assert len(plan["coverage"]) == 3  # type: ignore[arg-type]


def test_visual_pdf_page_detection_and_rendering_for_tables_and_images(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw
    import pypdfium2 as pdfium  # type: ignore[import-untyped]
    from pypdf import PdfWriter

    # Build a synthetic 2-page PDF: page 1 plain text, page 2 with an embedded content image.
    img_path = tmp_path / "chart.png"
    chart = Image.new("RGB", (320, 200), (240, 245, 255))
    draw = ImageDraw.Draw(chart)
    draw.rectangle([(20, 40), (100, 180)], fill=(59, 130, 246))
    draw.rectangle([(130, 20), (210, 180)], fill=(16, 185, 129))
    chart.save(img_path, format="PNG")

    page1_pdf = tmp_path / "p1.pdf"
    page2_pdf = tmp_path / "p2.pdf"
    Image.new("RGB", (600, 800), (255, 255, 255)).save(page1_pdf, format="PDF")
    chart.save(page2_pdf, format="PDF")

    combined = tmp_path / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.append(str(page2_pdf))
    with combined.open("wb") as handle:
        writer.write(handle)

    with combined.open("rb") as handle:
        digest = file_digest(handle, "sha256").hexdigest()

    detected = detect_visual_pdf_pages(combined, digest)
    assert 1 not in detected
    assert 2 in detected and "image" in detected[2]

    rendered = render_visual_pages(combined, digest, [2], reasons=detected)
    assert rendered is not None
    png, manifest = rendered
    assert manifest["pages"] == [2]
    assert manifest["png_sha256"] == sha256(png).hexdigest()
    assert 100 < len(png) <= 512_000
    assert "visual_pages" in VISUAL_PAGE_INSTRUCTION

    # Verify bind_image + validate_reading_crop accept visual_pages for source-repair.
    from backend.services.reading_visual_message import validate_reading_crop

    op: Any = SimpleNamespace(
        operation="knowledge.process-source.phase",
        max_model_calls=1,
        tool_mode="none",
        data={},
    )
    bind_image(op, {"phase": "source-repair", "visual_pages": manifest}, png)
    assert op.data["reading_crop_sha256"] == manifest["png_sha256"]
    validate_reading_crop(op, png)

    # Verify pypdfium2 can open the PDF cleanly (smoke check).
    with pdfium.PdfDocument(str(combined)) as doc:
        assert len(doc) == 2


def test_issue_requests_visual_check_matches_layout_and_figure_terms() -> None:
    assert issue_requests_visual_check("Para confirmarlo hace falta la página 50 maquetada en dos columnas.")
    assert issue_requests_visual_check("El gráfico y la tabla comparativa no quedan claros en el texto.")
    assert not issue_requests_visual_check("The author defers this explanation to week four.")


def test_messages_budget_does_not_tokenize_base64_image_payload() -> None:
    import base64
    from langchain_core.messages import HumanMessage
    from backend.services.agent_context_budget import messages_budget

    fake_png = b"\x89PNG\r\n\x1a\n" + b"0" * 400_000
    msg = HumanMessage(
        content=[
            {"type": "text", "text": "Inspect this PDF table."},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(fake_png).decode("ascii")}},
        ]
    )
    budget = messages_budget([msg], "gpt-6.2-sol", window=128_000)
    assert budget["fits"] is True
    assert budget["input_tokens"] < 5_000


def test_reading_budget_reserve_does_not_price_base64_image_bytes() -> None:
    import base64
    from langchain_core.messages import HumanMessage
    from backend.services import reading_budget

    budget_id = reading_budget.configure(1.00)
    fake_png = b"\x89PNG\r\n\x1a\n" + b"0" * 400_000
    msg = HumanMessage(
        content=[
            {"type": "text", "text": "Inspect this PDF table."},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(fake_png).decode("ascii")}},
        ]
    )
    with reading_budget.session(budget_id):
        # LangChain on_chat_model_start passes nested batches: [[HumanMessage(...)]].
        reading_budget.reserve(
            "call-visual-1",
            [[msg]],
            {"max_output_tokens": 4096},
            {"cost_in": 2.0, "cost_out": 10.0},
            "openai",
            "gpt-6.2-sol",
        )
    status = reading_budget.status(budget_id)
    assert status["remaining_usd"] > 0.85


def test_offer_assessment_compacts_bloated_rejected_proposal_anchors() -> None:
    from backend.domains.llm_wiki.passage_assessment import offer_assessment

    bloated_anchors = {f"issue_{i}": {"target": {"title": f"Note {i}", "body_md": "x" * 600}, "coverage": True} for i in range(40)}
    request: dict[str, object] = {
        "previously_rejected_proposal": {
            "attempt": 5,
            "passage": {"reason": "Revised"},
            "findings": [f"finding {i}" for i in range(30)],
            "anchors": bloated_anchors,
            "repair_context": ["k1", "k2"],
        }
    }
    schema: dict[str, Any] = {"type": "object", "properties": {"passages": {"type": "array"}}, "required": ["passages"]}
    offered = offer_assessment(request, schema)
    compact = offered["previously_rejected_proposal"]
    assert isinstance(compact, dict)
    assert "anchors" not in compact
    assert "repair_context" not in compact
    assert len(compact["findings"]) == 12


def test_compact_assessment_targets_bounds_oversized_anchor_history() -> None:
    from backend.domains.llm_wiki.passage_assessment import _compact_assessment_targets

    findings = [f"issue_{i}" for i in range(40)]
    anchors = {
        issue: {"target": {"title": f"Title {i}", "body_md": "x" * 1200}, "coverage": False}
        for i, issue in enumerate(findings)
    }
    compact = _compact_assessment_targets(anchors, findings)
    assert len(compact) == 8
    assert list(compact) == findings[-8:]
    assert len(compact[findings[-1]]["target"]["body_md"]) <= 401


def test_concurrent_review_serializes_pdfium_until_document_close(tmp_path: Path, monkeypatch: Any) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, Event

    import pypdfium2

    path = tmp_path / "source.pdf"
    path.write_bytes(b"synthetic")
    digest = sha256(path.read_bytes()).hexdigest()
    start = Barrier(4)
    opened = Event()
    overlap = Event()

    class Document:
        def __init__(self, path: str) -> None:
            if opened.is_set():
                overlap.set()
            opened.set()

        def __enter__(self) -> Document:
            return self

        def __len__(self) -> int:
            return 0

        def __exit__(self, *args: object) -> None:
            overlap.wait(timeout=0.05)
            opened.clear()

    def review(page: int) -> None:
        start.wait(timeout=5)
        render_visual_pages(path, digest, [page])

    monkeypatch.setattr(pypdfium2, "PdfDocument", Document)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(review, range(1, 5)))
    assert not overlap.is_set()


def test_omitted_pdf_cover_cannot_reenter_sampling_or_pending_repairs():
    from backend.domains.llm_wiki.audit_groups import review_passages
    from backend.domains.llm_wiki.front_matter import exclude_cover_audits, omitted_cover_ids
    from backend.domains.llm_wiki.review_selection import passage_occurrence
    from backend.services.reading_semantic_estimate import independent_work

    cover = _pdf_chunk("c1", 1, ["A book title", "A short subtitle", "Author Name"])
    chunks = [cover, *[_pdf_chunk(f"c{i}", i, ["A substantive argument."]) for i in range(2, 9)]]
    plan = build_omitted_chunk_plan(cover, classify_non_substantive_chunks(chunks)["c1"])
    occurrence = passage_occurrence(cover, cover["segments"][1])
    old = {occurrence: {"reason": "Ambiguous citation"}, "unrelated": {"reason": "Needs evidence"}}
    state = {"plans": {"c1": plan}, "pending_audits": old, "unit_audits": ["seg-p1-2"]}
    exclude_cover_audits(chunks, state)
    assert occurrence in old and list(state["pending_audits"]) == ["unrelated"]
    engine = SimpleNamespace(reader=SimpleNamespace(chunks=chunks), state=state)
    assert not review_passages(engine, [(cover, plan)])
    assert occurrence not in independent_work(chunks, state, "review")[1]
    assert not omitted_cover_ids(cover, {**plan, "notes": [{"title": "Original argument"}]})
    assert not omitted_cover_ids(chunks[1], plan)


def test_mixed_front_matter_chunk_only_excludes_first_page_cover_occurrences():
    from backend.domains.llm_wiki.audit_groups import review_passages
    from backend.domains.llm_wiki.chunking import reading_chunks
    from backend.domains.llm_wiki.front_matter import exclude_cover_audits
    from backend.domains.llm_wiki.review_selection import passage_occurrence
    from backend.services.reading_semantic_estimate import independent_work

    segments = [s for page in (1, 2) for s in _pdf_chunk("c", page, ["A book title", "Author Name"])["segments"]]
    for page in range(3, 9):
        segment = _pdf_chunk("c", page, ["A substantive argument."])["segments"][0]
        segment["locator"]["section"] = "Chapter 1"
        segments.append(segment)
    chunks = reading_chunks([{"origin_id": "book", "kind": "pdf", "segments": segments}], budget=5000, count=len)
    first = chunks[0]
    assert [s["locator"]["page"] for s in first["segments"]] == [1, 1, 2, 2]
    plan = build_omitted_chunk_plan(first, classify_non_substantive_chunks(chunks)["chunk-1"])
    keys = [passage_occurrence(first, s) for s in first["segments"]]
    state = {"plans": {"chunk-1": plan}, "pending_audits": {k: {"reason": "Check"} for k in keys}}
    exclude_cover_audits(chunks, state)
    assert set(state["pending_audits"]) == set(keys[2:])
    engine = SimpleNamespace(reader=SimpleNamespace(chunks=chunks), state=state)
    assert [case.occurrence for case in review_passages(engine, [(first, plan)])] == keys[2:]
    assert independent_work(chunks, state, "review")[1].intersection(keys) == set(keys[2:])
