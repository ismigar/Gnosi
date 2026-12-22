"""Lossless live recovery and source checks for stand-alone excerpts."""
from backend.domains.llm_wiki.editorial_variants import candidates
from backend.domains.llm_wiki.quantity_checks import discrepancies


def test_verbatim_blocks_do_not_authorize_surrounding_numbers():
    quote = "El grup va visitar 24 museus. Només 8 eren públics."
    detail = "La mostra va incloure 16 municipis."
    prose = "El treball estudia la distribució dels museus de la regió."
    citations = [dict(quote=q) for q in (quote, detail)]
    body = f"{prose}\n\n“{quote}”\n\n“{detail}”"
    assert not discrepancies(dict(body_md=body, citations=citations))
    for wrong in (body.replace("24", "16"), body.replace("Només ", ""),
                  body.replace(prose, "Hi havia 24 municipis."),
                  body.replace("“El grup va visitar 24 museus. ", "“")):
        assert discrepancies(dict(body_md=wrong, citations=citations))


def test_live_recovery_keeps_entire_note_before_final_quantity_quote():
    quote = "La xarxa va incorporar 33 biblioteques."
    addition = "Els nous espais permeten consultar llibres sense cap cost."
    original = f"El municipi amplia la xarxa de biblioteques. “{quote}”"
    note = dict(title="Biblioteques municipals", body_md=original,
                citations=[dict(quote=q) for q in (quote, addition, "El municipi amplia la xarxa de biblioteques.")])
    assert list(candidates(note, [[addition]], [], preserve=True)) == [addition+" "+original]
    assert not list(candidates(note, [[addition.replace("llibres", "24 llibres")]], [], preserve=True))


def test_numeric_prose_requires_complete_standalone_evidence():
    from backend.domains.llm_wiki.quantity_checks import _numeric_prose

    q = "La meitat tenia 40 anys."
    for text in [f"Una altra mostra:\n\n“{q}”", f"El total és fals.\n\n“{q}” segons la mostra.",
                 "Hi havia dos grups.\n\n“La meitat tenia 41 anys.”"]:
        assert _numeric_prose(text, {q}) == text


def test_review_checks_exact_restored_order_and_rejects_self_grounding(monkeypatch):
    from backend.domains.llm_wiki.editorial_recovery import recover
    from backend.services import local_editorial_review

    quote = "La xarxa va incorporar 33 biblioteques."
    addition = "Els nous espais permeten consultar llibres sense cap cost."
    original = f"El municipi amplia la xarxa de biblioteques. “{quote}”"
    citation = dict(quote=addition, locator=dict(page=1), segment_id="s")
    note = dict(title="Biblioteques municipals", body_md=original,
                citations=[dict(quote=quote), dict(quote=original.split(" “")[0]), citation])
    invented = "Les papallones tropicals viuen en zones de clima humit."
    assert not list(candidates(note, [[invented]], [], preserve=True))
    origins = [dict(segments=[dict(id="s", text=addition, locator=dict(page=1))])]
    draft = dict(note, body_md=addition, citations=[citation])
    expected = addition+" "+original

    def judge(cases):
        assert cases[0]["proposed"] == expected
        return [True]

    monkeypatch.setattr(local_editorial_review, "approve", judge)
    assert recover({0: [draft]}, [note], origins, "ca")[0]["body_md"] == expected
