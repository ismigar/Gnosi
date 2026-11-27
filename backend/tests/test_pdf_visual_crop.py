from io import BytesIO

import pytest
from PIL import Image

from backend.domains.llm_wiki.pdf_visual_crop import render_anchor_crop
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf


def test_unique_anchor_returns_scoped_print(tmp_path):
    pdf = _demo_pdf(tmp_path)
    with Image.open(BytesIO(render_anchor_crop(pdf, 1, "portable PDF fixture"))) as image:
        assert image.format == "PNG"
        assert 100 < image.width <= 1536
        assert 12 < image.height <= 288
        assert image.convert("L").getextrema() == (0, 255)


@pytest.mark.parametrize(("page", "anchor"), [(1, "surrounding prose"), (1, "missing text"), (2, "portable")])
def test_unlocated_anchor_fails_closed(tmp_path, page, anchor):
    with pytest.raises(ValueError):
        render_anchor_crop(_demo_pdf(tmp_path), page, anchor)
