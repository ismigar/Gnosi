"""Cross-format evidence must remain distinguishable through import and reuse."""
import logging
from pathlib import Path

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from backend.domains.llm_wiki import documents, origins, pdf_evidence, reading_identity
from backend.domains.llm_wiki.pdf_extraction_cache import cached_ocr, file_digest


def _chart(folder: Path, slope: int, title: str, sparse: bool = False) -> dict[str, object]:
    writer = PdfWriter()
    writer.add_metadata({"/Title": title})
    page = writer.add_blank_page(612, 792)
    stream = DecodedStreamObject()
    stream.set_data(" ".join(f"{50 + 20*i} 90 12 {160 + slope*i*7} re f" for i in range(20)).encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    if sparse:
        page2 = writer.add_blank_page(612, 792)
        small = DecodedStreamObject()
        small.set_data(" ".join(f"{50+100*i} 90 60 {300+slope*i*90} re f" for i in range(3)).encode())
        page2[NameObject("/Contents")] = writer._add_object(small)
    writer.add_blank_page(612, 792)
    path = folder / "chart.pdf"
    writer.write(path)
    segments = documents.extract_pdf(path, run_tesseract=lambda _: "", temporary_root=lambda: folder,
                                     logger=logging.getLogger(__name__))
    assert len(segments) == 1 + int(sparse)
    if sparse:
        assert segments[1]["locator"]["requires_visual_review"]
    assert segments[0]["locator"]["page"] == 1
    return origins.finalize_origin({"label": path.name, "kind": "pdf", "_annotation_pdf_sha256": file_digest(path),
                                    "segments": pdf_evidence.bind_pages(path, segments)})


def test_diagram_only_page_survives_and_blank_page_is_excluded(tmp_path):
    chart = _chart(tmp_path, 1, "First")
    same = _chart(tmp_path, 1, "Second")
    changed = _chart(tmp_path, -1, "Second")
    assert chart["_annotation_pdf_sha256"] != same["_annotation_pdf_sha256"]
    assert chart["origin_id"] == same["origin_id"] != changed["origin_id"]
    assert len(origins.deduplicate_origins([chart, same, changed])) == 2
    assert "page 1" in origins.import_warnings([chart])[0]


def test_sparse_chart_survives_blank_ocr(tmp_path):
    _chart(tmp_path, 1, "Sparse", sparse=True)


def test_reduced_plan_is_bound_to_depth():
    def revision(depth):
        return reading_identity.plan_revisions("runtime", "Book", "en", {}, [], [], [], [], "review",
                                               semantic=True, granularity=depth)
    assert set(revision("essential")).isdisjoint(revision("exhaustive"))


def test_reuse_verified_ocr_without_caching_empty_results(tmp_path):
    region = tmp_path / "page.png"
    region.write_bytes(b"first")
    results = iter(["success", "", "retry"])
    read = cached_ocr(tmp_path, tmp_path / "book.pdf", lambda _: next(results))
    assert read(region) == read(region) == "success"
    region.write_bytes(b"second")
    assert read(region) == ""
    assert read(region) == "retry"


def test_scripts_notes_and_import_warnings(tmp_path):
    document = Document()
    paragraph = document.add_paragraph("Area 2")
    paragraph.add_run("3").font.superscript = True
    path = tmp_path / "book.docx"
    document.save(path)
    segments = documents.extract_html(
        '<p>Area 2<sup>3</sup></p><p>Dose 10<sup><a href="#n">1</a></sup> mg</p>'
        '<svg><text>Control loses 80 %.</text></svg><img src="diagram.png"><p><math><mtable/></math></p>')
    assert documents.extract_docx(path)[0]["text"] == segments[0]["text"] == "Area 2³"
    assert "10 [note 1 #n] mg" in segments[1]["text"]
    assert "Control loses 80 %" in segments[2]["text"]
    assert len(origins.import_warnings([{"label": "Book", "segments": segments}])) == 3
    path = tmp_path / "dose.txt"
    path.write_bytes("Màxim de 5 µg.".encode("latin1"))
    warnings = origins.import_warnings([{"label": path.name, "segments": documents.extract_text_file(path)}])
    assert "line_start 1" in warnings[0] and "encoding" in warnings[0]
