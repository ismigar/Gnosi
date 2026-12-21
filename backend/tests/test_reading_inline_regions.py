"""Reading precision for inline markup and dense pages containing image text."""
import logging

from backend.domains.llm_wiki import documents


def test_inline_markup_preserves_numeric_meaning_and_omissions():
    markup = """<p>Una <span>sola<br/>paraula</span>.</p>
    <p>La xifra és 1<sup>2</sup> mg.</p>
    <p>El llindar és <math><mfrac><mn>1</mn><mn>2</mn></mfrac></math> mg.</p>
    <table><tr><td>12 mg</td><td>H<sub>2</sub>O</td></tr></table>
    <figure><img alt="Màxim de 7 mg"/><figcaption>Màxim de 7 mg.</figcaption></figure>
    <img alt="Límit diari de 10 mg"/>
    <p>See <math><mtable><mtr><mtd>1</mtd></mtr></mtable></math>.</p>"""
    result = documents.extract_html(markup)
    assert [s["text"] for s in result] == [
        "Una sola paraula.", "La xifra és 1² mg.", "El llindar és 1/2 mg.", "12 mg | H₂O",
        "Màxim de 7 mg.", "Límit diari de 10 mg", "See [MathML].",
    ]
    assert result[-2]["locator"]["block"] == "image-alt"
    assert result[-1]["locator"]["requires_visual_review"]


def test_dense_images_check_uncovered_ink_only(tmp_path, monkeypatch):
    from PIL import Image, ImageDraw
    from pypdf import PdfReader, PdfWriter, Transformation

    from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf

    native = PdfReader(_demo_pdf(tmp_path, context_repetitions=12)).pages[0]
    writer = PdfWriter()
    for i, placement in enumerate(("uncovered", "covered", "photo", "logo")):
        path = tmp_path / f"{i}.pdf"
        image = Image.new("RGB", (440, 500), "white")
        if placement == "photo":
            image = Image.linear_gradient("L").resize(image.size).convert("RGB")
        else:
            ImageDraw.Draw(image).text((60, 160), "Massa maxima 7 mg", fill="black")
        image.save(path, resolution=72)
        page = writer.add_blank_page(612, 792)
        page.merge_page(native)
        scale = .05 if placement == "logo" else 1
        transform = Transformation().scale(scale).translate(30, 165 if placement == "covered" else 30)
        page.merge_transformed_page(PdfReader(path).pages[0], transform)
    path = tmp_path / "combined.pdf"
    writer.write(path)
    monkeypatch.setattr(documents.shutil, "which", lambda _: "tesseract")
    calls = []

    def ocr(path):
        calls.append(path)
        return "Massa maxima 7 mg"

    result = documents.extract_pdf(path, run_tesseract=ocr, temporary_root=lambda: tmp_path,
                                   logger=logging.getLogger(__name__))
    assert [s["locator"]["page"] for s in result if "7 mg" in s["text"]] == [1]
    assert len(calls) == 1
