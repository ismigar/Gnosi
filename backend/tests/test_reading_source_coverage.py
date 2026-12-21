"""Reading regressions for structured content, mixed scans, and short technical terms."""
import logging

from backend.domains.llm_wiki import documents, pdf_extraction_cache, technical_terms
from backend.domains.llm_wiki.reading_navigation import _shorten


def test_html_and_epub_preserve_conditions_and_table_cells(tmp_path):
    from ebooklib import epub

    markup = """<h1>Concentracions</h1><p>Conservar el reactiu.</p>
    <figure><figcaption><p>Llindar màxim de <b>7 mg</b>.</p></figcaption></figure>
    <dl><dt>Temps</dt><dd>Només durant 30 dies.</dd></dl>
    <div>Descartar si hi ha sediments.<p>Nota.</p>Final.</div>
    <table><tr><th>Mostra</th><th>Massa</th></tr>
    <tr><td>A</td><td>5 mg</td></tr><tr><td>B</td><td>15 mg</td></tr></table>"""
    p = tmp_path / "test.epub"
    book = epub.EpubBook()
    book.set_identifier("synthetic")
    book.set_title("Prova")
    book.set_language("ca")
    ch = epub.EpubHtml(title="Index duplicate", file_name="test.xhtml", lang="ca")
    ch.content = markup
    book.add_item(ch)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.toc = [ch]
    book.spine = ["nav", ch]
    epub.write_epub(str(p), book)
    for result in (documents.extract_html(markup), documents.extract_epub(p)):
        assert [s["text"] for s in result] == [
            "Conservar el reactiu.", "Llindar màxim de 7 mg.", "Temps", "Només durant 30 dies.",
            "Descartar si hi ha sediments.", "Nota.", "Final.", "Mostra | Massa", "A | 5 mg", "B | 15 mg",
        ]
        assert result[1]["locator"]["block"] == "figcaption"
        assert result[-3]["locator"]["cells"][1]["header"]
        assert result[-1]["locator"]["row"] == 3
        assert result[-1]["locator"]["cells"][1]["column"] == 2


def test_mixed_scan_ocr_preserves_native_text_and_ignores_small_ornaments(tmp_path, monkeypatch):
    from PIL import Image
    from pypdf import PdfReader, PdfWriter, Transformation

    from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf

    native = PdfReader(_demo_pdf(tmp_path, context_repetitions=0)).pages[0]
    scan = tmp_path / "scan.pdf"
    Image.new("RGB", (440, 500), "gray").save(scan, resolution=72)
    image = PdfReader(scan).pages[0]
    writer = PdfWriter()
    for scale in (1, .05):
        page = writer.add_blank_page(612, 792)
        page.merge_page(native)
        page.merge_transformed_page(image, Transformation().scale(scale).translate(30, 30))
    path = tmp_path / "mixed.pdf"
    writer.write(path)
    monkeypatch.setattr(documents.shutil, "which", lambda _: "tesseract")
    calls = []

    def ocr(path):
        with Image.open(path) as rendered:
            calls.append(rendered.size)
        return "Persistent citation highlights span multiple lines\nAdditional data inside the scan."

    result = documents.extract_pdf(path, run_tesseract=ocr, temporary_root=lambda: tmp_path,
                                   logger=logging.getLogger(__name__))
    assert calls == [(880, 1000)]
    assert [s["text"] for s in result if s["locator"]["page"] == 1] == [
        "Persistent citation highlights span multiple lines in this portable PDF fixture",
        "Additional data inside the scan.",
    ]


def test_ocr_language_and_engine_changes_invalidate_cached_text(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"synthetic")
    binary = tmp_path / "tesseract"
    binary.write_bytes(b"engine")
    monkeypatch.setattr(documents.shutil, "which", lambda _: str(binary))
    languages = {"eng"}
    monkeypatch.setattr(documents, "available_tesseract_languages", lambda _: languages)
    calls = []

    def load():
        calls.append(True)
        return [{"text": str(len(calls)), "locator": {"page": 1}}]

    def read():
        return pdf_extraction_cache.extract_cached_pdf(path, tmp_path / "cache", load)[0]["text"]

    assert read() == read() == "1"
    languages.add("cat")
    assert read() == read() == "2"
    binary.write_bytes(b"new engine")
    assert read() == "3"


def test_navigation_retains_ph_and_ignores_ordinary_function_words():
    overview = " ".join(["Introducció general al tema. " * 6, "El reactiu és de color blau.",
                         "Títol llarg de referència. " * 7, "pH determina la concentració.", "Altres comentaris. " * 30])
    short = _shorten(len, "Reactiu amb pH", overview)
    assert "pH determina" in short and len(short) < len(overview)
    sentence = "La llum travessa el vidre. Es veu de nit. In this example. He does it."
    assert not technical_terms.symbols(sentence)
    assert "He" in technical_terms.symbols("He is a noble gas.")
    assert "He" in technical_terms.retrieval_terms("He")
    assert technical_terms.symbols("5 mW") != technical_terms.symbols("5 MW")
