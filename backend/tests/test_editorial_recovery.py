from hashlib import sha256
import subprocess

from backend.domains.llm_wiki.cross_fragment_units import consolidate, signature
from backend.domains.llm_wiki import running_head
from backend.services import local_editorial_review as judge


def fixture():
    body = "La biblioteca municipal ofereix un servei de préstec de llibres per als estudiants."
    addition = "Sense el carnet de la biblioteca, els estudiants no poden retirar cap llibre."
    segments = [dict(id=str(i), text=text, locator=dict(page=i)) for i, text in enumerate([body, addition], 1)]
    origins = [dict(origin_id="book", segments=segments)]
    before = [dict(title="El préstec de llibres", body_md=s["text"], origin_id="book", dimensions={}, source_segment_id=s["id"],
                   citations=[dict(segment_id=s["id"], locator=s["locator"], quote=s["text"])]) for s in segments]
    notes = [dict(before[0], position=1, citations=before[0]["citations"]+before[1]["citations"])]
    return before, notes, origins, "ca"


def recover(before, notes, origins, language):
    output = dict(title=notes[0]["title"], body_md=notes[0]["body_md"], citations=[1, 2])
    joins = [[*map(signature, before), "rewrite", dict(outputs=[output])]]
    return consolidate(before, joins, [], recovery=(origins, language))


def test_recover_only_original_with_both_votes(monkeypatch):
    before, notes, origins, language = fixture()
    monkeypatch.setattr(judge, "approve", lambda cases: [True])
    result = recover(before, notes, origins, language)
    assert result == [dict(notes[0], body_md=" ".join(n["body_md"] for n in before))]
    assert recover(before, result, origins, language) == result
    monkeypatch.setattr(judge, "approve", lambda cases: [False])
    assert recover(before, notes, origins, language) == notes
    monkeypatch.setattr(judge, "approve", lambda cases: 1/0)
    assert recover(before, notes, origins+origins, language) == notes
    origins[0]["segments"][1]["text"] = "Una altra font"
    assert recover(before, notes, origins, language) == notes


def test_unavailable_timeout_and_invalid_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(judge.Path, "home", lambda: tmp_path)
    assert judge.approve([{}]) == []
    for path in ["venv/bin/python", "model/config.json"]:
        file = tmp_path / "Library/Caches/Gnosi/reading-mlx-50d42775" / path
        file.parent.mkdir(parents=True)
        file.touch()

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("worker", 90)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert judge.approve([{}]) == []
    for output, verdict in [('"YES"', []), ('"YES"\n"NO"', [False]), ('"YES"\n"YES"', [True])]:
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 0, output))
        assert judge.approve([{}]) == verdict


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
