from hashlib import sha256

from backend.domains.llm_wiki import running_head


def test_header_bound_to_exact_pdf_page_and_two_distinct_heads(tmp_path, monkeypatch):
    import pypdfium2 as pdfium
    pdf = tmp_path / "book.pdf"
    with pdfium.PdfDocument.new() as doc:
        for _ in range(4):
            doc.new_page(100, 100).close()
        doc.save(str(pdf))
    segment = dict(id="s", locator=dict(page=4), text="Una font")
    heads = [dict(id=str(i), locator=dict(page=i), text=f"{i+4} VIOTORIA CAMPS") for i in [1, 3]]
    origin = dict(kind="pdf", segments=[*heads, segment], _annotation_pdf_path=str(pdf),
                  _annotation_pdf_sha256=sha256(pdf.read_bytes()).hexdigest())
    note = dict(body_md="Victoria Camps presenta la idea.",
                citations=[dict(segment_id="s", locator=dict(page=4), quote="Una font")])
    monkeypatch.setattr(running_head, "_read", lambda doc, i: [str(i+4), "VICTORIA", "CAMPS"])
    assert running_head.verified_heading(note, [origin]) == "VICTORIA CAMPS"
    other = dict(segment, text="8 MARIA COSTA Una font")
    assert not running_head.verified_heading(note, [dict(origin, segments=[*heads, other])])
    monkeypatch.setattr(running_head, "_read", lambda doc, i:
                        ["8", "MARIA", "COSTA"] if i == 4 else [str(i+4), "VICTORIA", "CAMPS"])
    assert not running_head.verified_heading(note, [origin])
    monkeypatch.setattr(running_head, "_read", lambda doc, i: [str(i+4), "VICTORIA", "CAMPS"])
    similar = dict(segment, text="8 VICTOR CAMPS Una font")
    monkeypatch.setattr(running_head, "_read", lambda doc, i:
                        [] if i == 4 else [str(i+4), "VICTORIA", "CAMPS"])
    assert not running_head.verified_heading(note, [dict(origin, segments=[*heads, similar])])
    monkeypatch.setattr(running_head, "_read", lambda doc, i: [str(i+4), "VICTORIA", "CAMPS"])
    assert not running_head.verified_heading(note, [origin, origin])
    assert not running_head.verified_heading(note, [dict(origin, segments=[heads[0], heads[0], segment])])
    assert not running_head.verified_heading(note, [dict(origin, _annotation_pdf_sha256="changed")])
    monkeypatch.setattr(running_head, "_read", lambda doc, i: [str(i+4), "VICTORIA" if i == 1 else "MARIA", "CAMPS"])
    assert not running_head.verified_heading(note, [origin])
