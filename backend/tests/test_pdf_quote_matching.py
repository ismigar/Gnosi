"""Highlight entire evidence, including short quotes, without guessing occurrences."""
from backend.domains.llm_wiki.pdf_quote_matching import compact, unique_span, normalized_pdf_span
from backend.services.llm_wiki_pdf_annotations import _find_quote_position, _search_queries
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf, _TEST_QUOTE


def test_short_quotes_are_not_discarded():
    assert _search_queries('2 Heb 11,8.') == ['2 Heb 11,8.']
    assert _search_queries('El') == ['El']


def test_no_match_for_shared_prefix_with_wrong_ending(tmp_path):
    assert _find_quote_position(_demo_pdf(tmp_path), 1, _TEST_QUOTE + ' invented ending') is None


def test_layout_whitespace_is_equivalent_but_words_and_accents_are_not():
    text = compact('Muchas definiciones de credos.\nLos poderosos milagros.')
    assert unique_span(text, 'Muchas de finiciones de credos.') == (0, 27)
    assert unique_span(text, 'Los po derosos milagros.') is not None
    assert unique_span(text, 'Muchas definitivas de credos.') is None
    assert unique_span(compact('Halík'), 'Halik') is None


def test_short_repeated_quote_needs_one_identifiable_original():
    text = compact('First claim. Shared caution. Second claim. Shared caution.')
    assert unique_span(text, 'Shared caution.') is None
    assert unique_span(text, 'Shared caution.', 'Second claim. Shared caution.') == (37, 51)


def test_native_character_indices_survive_pdfium_inserted_text():
    class Page:
        def count_chars(self):
            return 4
        def get_text_range(self, index=0, count=-1):
            return ['A', '\r\n', 'B', 'C'][index]
    assert normalized_pdf_span(Page(), 'A B C') == (0, 4)


def test_previously_guessed_highlight_is_removed_when_full_quote_cannot_be_verified(tmp_path):
    from backend.services.llm_wiki_pdf_annotations import sync_generated_pdf_annotations, _managed_key
    from backend.tests.test_llm_wiki_pdf_annotations import _session, _origin, _citation
    from backend.models.pdf_annotation import PdfAnnotation
    session = _session()
    pdf = _demo_pdf(tmp_path)
    citation = {**_citation(), 'quote': _TEST_QUOTE + ' invented ending'}
    notes = [{'citations': [citation]}]
    session.add(PdfAnnotation(managed_key=_managed_key('book', citation),
                              source_uri=_origin(pdf)['_annotation_source_uri'], page=1,
                              type='highlight', text=citation['quote']))
    session.commit()
    report = sync_generated_pdf_annotations(notes, [_origin(pdf)], 'book', session=session)
    assert report['matched'] == 0 and report['removed'] == 1
    assert session.query(PdfAnnotation).count() == 0


def test_page_index_is_built_once_per_document_during_highlight_sync(tmp_path, monkeypatch):
    from backend.services import llm_wiki_pdf_annotations as annotations
    from backend.tests.test_llm_wiki_pdf_annotations import _session, _origin, _citation
    calls = []
    original = annotations.index_page
    def measured(page):
        calls.append(True)
        return original(page)
    monkeypatch.setattr(annotations, 'index_page', measured)
    pdf = _demo_pdf(tmp_path)
    quotes = [
        'Persistent cita tion highlights span multiple lines',
        'in this port able PDF fixture',
        'Persistent citation highlights span multiple lines invented ending',
    ]
    notes = [{'citations': [{**_citation(), 'quote': quote} for quote in quotes]}]
    for _ in range(2):
        report = annotations.sync_generated_pdf_annotations(notes, [_origin(pdf)], 'book', session=_session())
        assert report['matched'] == 2 and len(report['warnings']) == 1
    assert len(calls) == 2  # Fresh per-sync indexes cannot outlive changed PDF bytes.


def test_unknown_glyph_recovery_requires_full_page_agreement():
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, reconcile_unknown_characters
    native = PageTextIndex('greco\ufffecatólicos', tuple(range(15)))
    recovered = reconcile_unknown_characters(native, 'greco-católicos')
    assert recovered.find('greco-católicos') == (0, 15)
    assert recovered.indices is native.indices
    assert reconcile_unknown_characters(native, 'greco-católicos altered') is native
    assert reconcile_unknown_characters(native, 'greco-católicas') is native
    assert reconcile_unknown_characters(native, 'greco\ufffdcatólicos') is native
    # A known, different character is never treated as an unknown glyph.
    different = PageTextIndex('grecocatólicos', tuple(range(14)))
    assert reconcile_unknown_characters(different, 'greco-católicos') is different


def test_independent_soft_hyphens_retain_native_geometry_indices():
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, reconcile_unknown_characters

    native = PageTextIndex('ras\ufffegosycreen\ufffecias', tuple(range(18)))
    recovered = reconcile_unknown_characters(native, 'ras\u00ad\n gos y creen\u00ad cias')
    assert recovered.text == 'rasgosycreencias'
    assert recovered.find('rasgos') == (0, 7)
    assert recovered.find('creencias') == (8, 10)
    assert reconcile_unknown_characters(native, 'rasgos y creencias') is native
    assert reconcile_unknown_characters(native, 'ras\u00adgos y creen\u00adcías') is native
    assert reconcile_unknown_characters(native, 'ras\u00adgos y creen\ufffdcias') is native


def test_shared_unresolved_glyph_does_not_block_recovery_elsewhere_on_aligned_page():
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, reconcile_unknown_characters
    text = 'x\ufffdras\ufffegos'
    native = PageTextIndex(text, tuple(range(len(text))))
    recovered = reconcile_unknown_characters(native, 'x\ufffd ras\u00adgos')
    assert recovered.text == 'x\ufffdrasgos'
    assert recovered.indices == (0, 1, 2, 3, 4, 6, 7, 8)
    assert recovered.find('rasgos') == (2, 7)
    assert reconcile_unknown_characters(native, 'xe ras\u00adgos') is native
    assert reconcile_unknown_characters(native, 'x\ufffd ras\ufffdgos') is native


def test_unknown_native_glyph_uses_independent_page_text_not_requested_quote(tmp_path, monkeypatch):
    from backend.services import llm_wiki_pdf_annotations as annotations
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex
    index = annotations.index_page
    def unmapped(page):
        original = index(page)
        return PageTextIndex(original.text.replace('portable', 'p\ufffertable'), original.indices)
    monkeypatch.setattr(annotations, 'index_page', unmapped)
    pdf = _demo_pdf(tmp_path)
    assert annotations._find_quote_position(pdf, 1, 'in this port able PDF fixture') is not None
    assert annotations._find_quote_position(pdf, 1, 'in this part able PDF fixture') is None

def test_mixed_native_and_undecoded_soft_hyphens_need_full_page_agreement():
    from backend.domains.llm_wiki.pdf_quote_matching import index_page, reconcile_page_layout

    native = 'una\u00ad frase y otra\ufffe parte'
    class Text:
        def count_chars(self) -> int:
            return len(native)

        def get_text_range(self, index: int = 0, count: int = -1) -> str:
            return native[index:] if count < 0 else native[index:index + count]

    page = Text()
    index = index_page(page)
    original = native.replace('\ufffe', '\u00ad')
    verified = reconcile_page_layout(page, index, original)
    assert verified.find('otra parte') == (native.index('otra'), len('otra\ufffe parte'))
    assert verified.find('una frase y otra parte') == (0, len(native))
    assert reconcile_page_layout(page, index, original.replace('una', 'uno')) is index
    assert reconcile_page_layout(page, index, original.replace('otra', 'otrá')) is index
    assert verified.find('una otra') is None
    native = native + ' ' + native
    duplicate = reconcile_page_layout(page, index_page(page), original + ' ' + original)
    assert duplicate.find('una frase y otra parte') is None


def test_highlight_disambiguates_plain_and_discretionary_hyphen_copies(tmp_path):
    import ctypes

    import pypdfium2 as pdf
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject
    from pypdfium2 import raw

    path = tmp_path / 'original.pdf'
    lines = ['First alpha robust ending.', 'Second alpha ro\u00ad', 'bust end\u00ading.']
    with pdf.PdfDocument.new() as document:
        page = document.new_page(500, 700)
        for line, height in zip(['Header elsewhere.', *lines], [660, 620, 520, 504]):
            obj = raw.FPDFPageObj_NewTextObj(document.raw, b'Helvetica', 14)
            encoded = (line + '\0').encode('utf-16-le')
            assert raw.FPDFText_SetText(obj, ctypes.cast(encoded, raw.FPDF_WIDESTRING))
            raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, 25, height)
            assert raw.FPDFPage_InsertObject(page.raw, obj)
        assert raw.FPDFPage_GenerateContent(page.raw)
        document.save(path)
        page.close()

    writer = PdfWriter(clone_from=path)
    mapping = DecodedStreamObject()
    mapping.set_data(
        b'/CIDInit /ProcSet findresource begin 12 dict begin begincmap '
        b'/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def '
        b'/CMapName /ToUnicode def /CMapType 2 def '
        b'1 begincodespacerange <00> <FF> endcodespacerange '
        b'1 beginbfrange <00> <FF> <0000> endbfrange '
        b'1 beginbfchar <FF> <00AD> endbfchar '
        b'endcmap CMapName currentdict /CMap defineresource pop end end'
    )
    for font in writer.pages[0]['/Resources']['/Font'].values():
        font.get_object()[NameObject('/ToUnicode')] = writer._add_object(mapping)
    mapped = tmp_path / 'mapped.pdf'
    writer.write(mapped)
    quote = 'alpha robust ending.'
    assert _find_quote_position(mapped, 1, quote) is None
    from backend.services.llm_wiki_pdf_annotations import _find_quote_position_in_document, _original_page_reader
    with pdf.PdfDocument(mapped) as document:
        indexes = {}
        reader = _original_page_reader(mapped)
        first = _find_quote_position_in_document(document, 1, quote, lines[0], indexes, reader)
        second = _find_quote_position_in_document(document, 1, quote, ' '.join(lines[1:]), indexes, reader)
        from backend.domains.llm_wiki.documents import split_paragraphs
        different_header = reader(0).replace('Header elsewhere.', 'Heading elsewhere.')
        source = split_paragraphs(different_header)[-1]
        literal = source.split(' ', 1)[1]
        for spelling in (literal, quote):
            hit = _find_quote_position_in_document(document, 1, spelling, source, {}, lambda _: different_header, 3)
            assert hit and second and hit['start'] == second['start']
        shifted = literal.replace('ro\u00ad', 'r\u00ado')
        assert shifted != literal
        assert _find_quote_position_in_document(document, 1, shifted, source, {}, reader, 3) is None
        assert _find_quote_position_in_document(document, 1, literal, source, {}, reader, 3)
        assert _find_quote_position_in_document(document, 1, literal, source, {}, lambda _: different_header, 2) is None
        assert _find_quote_position_in_document(document, 1, literal, '', {}, lambda _: different_header) is None
    assert first and second
    assert first['start'] < second['start']
    assert min(rect[1] for rect in first['rects']) > max(rect[3] for rect in second['rects'])


def test_paragraph_locator_binds_duplicate_only_with_matching_extraction_and_native_context():
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, paragraph_span

    page = 'A claim.\nA\n\nAnother claim.\nA'
    text = compact(page)
    index = PageTextIndex(text, tuple(range(len(text))))
    assert index.find('A', 'A') is None
    assert paragraph_span(index, page, 2, 'A', 'A') == (len('aclaim.'), 1)
    assert paragraph_span(index, page, 4, 'A', 'A') == (len(text) - 1, 1)
    assert paragraph_span(index, page, 1, 'A', 'A') is None
    assert paragraph_span(index, page, 4, 'B', 'B') is None
    shifted = PageTextIndex(text + 'more', tuple(range(len(text) + 4)))
    assert paragraph_span(shifted, page, 4, 'A', 'A') is None
    assert paragraph_span(index, page.replace('Another', 'Different'), 4, 'A', 'A') is None
    assert paragraph_span(index, page, 3, 'Another claim.', 'a') is None
    assert unique_span('aaaa', 'aaa') is None


def test_paragraph_window_cannot_migrate_to_a_different_occurrence():
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex, paragraph_span

    original = ['Start.', 'AAA.', 'X', 'BBB.', 'Centre.', 'AAA.', 'X', 'CCC.', 'End.']
    native = original.copy()
    native[3], native[7] = native[7], native[3]
    source = '\n\n'.join(original)
    text = compact(''.join(native))
    index = PageTextIndex(text, tuple(range(len(text))))
    assert paragraph_span(index, source, 3, 'X', 'X') is None


def test_local_hyphen_proof_needs_native_flag_matching_decoder_and_paragraph_position():
    from backend.domains.llm_wiki.pdf_quote_matching import flagged_hyphen_span

    class Page:
        def __init__(self, value):
            self.value = value

        def count_chars(self):
            return len(self.value)

        def get_text_range(self, offset=0, count=-1):
            return self.value[offset:] if count < 0 else self.value[offset:offset + count]

    earlier = 'A discrepancy too far away to change the adjacent context. '
    neighbour = 'This entire intervening paragraph appears exactly in both readings.'
    source = 'A discre\u00adtionary break.'
    original = '\n\n'.join((earlier, neighbour, source))
    native = original.replace('A discrepancy', 'Moved discrepancy').replace('\u00ad', '\ufffe')
    page = Page(native)
    mark = native.index('\ufffe')
    assert flagged_hyphen_span(page, original, 3, source, source, lambda pos: pos == mark) == (native.index('A discre'), len(source))
    for quote in ('A discre\u00ad', '\u00adtionary break.'):
        start = native.index(quote.replace('\u00ad', '\ufffe'))
        assert flagged_hyphen_span(page, original, 3, source, quote, lambda pos: pos == mark) == (start, len(quote))
        assert flagged_hyphen_span(page, original, 3, source, quote, lambda pos: False) is None
    assert flagged_hyphen_span(page, original, 3, source, source, lambda pos: False) is None
    assert flagged_hyphen_span(page, original, 3, source, source.replace('break', 'bréak'), lambda pos: True) is None
    assert flagged_hyphen_span(Page(native.replace('break.', 'bre-ak.')), original, 3, source, source, lambda pos: True) is None


def test_full_page_alignment_distinguishes_printed_and_discretionary_hyphens():
    from backend.domains.llm_wiki.pdf_quote_matching import flagged_hyphen_span

    class Page:
        native = "A printed\ufffe dash next to a discre\ufffetionary hyphen."

        def count_chars(self):
            return len(self.native)

        def get_text_range(self, offset, count):
            return self.native[offset:offset + count]

    source = "A printed- dash next to a discre\u00adtionary hyphen."
    quote = "discre\u00adtionary hyphen."
    page = Page()
    start = page.native.index("discre")
    assert flagged_hyphen_span(page, source, 1, source, quote, lambda _: True) == (start, len(quote))
    assert flagged_hyphen_span(page, source, 1, source, quote, lambda _: False) is None
    assert flagged_hyphen_span(page, source, 1, source, "disc\u00adretionary hyphen.", lambda _: True) is None


def test_plain_citation_requires_a_corresponding_page_position():
    from backend.domains.llm_wiki.pdf_quote_matching import plain_span_agrees_with_page_edge

    class Page:
        def __init__(self, native):
            self.native = native

        def count_chars(self):
            return len(self.native)

        def get_text_range(self, offset, count):
            return self.native[offset:offset + count]

    quote = "The precise quote appears here."
    prefix = "Headx followed by a unique historical introduction. "
    suffix = " Read a later dissimilar ending."
    original = prefix + quote + suffix
    native = prefix.replace("Headx", "Head") + quote + " An unrelated ending."
    position = native.index(quote)
    assert plain_span_agrees_with_page_edge(Page(native), original, quote, (position, len(quote)))
    moved = quote + " An unrelated ending. " + prefix
    assert not plain_span_agrees_with_page_edge(Page(moved), original, quote, (0, len(quote)))


def test_page_trial_requires_full_agreement_and_unique_spelling():
    from backend.domains.llm_wiki.pdf_quote_matching import (
        flagged_hyphen_span, inferred_paragraph, whole_page_trial,
    )

    class Text:
        value = "This is a test.\n\nA long prac\ufffetical case."
        def count_chars(self):
            return len(self.value)
        def get_text_range(self, index, count):
            return self.value[index:index+count]

    page = Text()
    source = page.value.replace("\ufffe", "\xad")
    context = " ".join(source.split())
    quote = "prac\xadtical case."
    offset = page.value.index("\ufffe")

    def locate():
        return flagged_hyphen_span(page, source, 0, context, quote, lambda pos: pos == offset)

    assert locate() is None
    with whole_page_trial():
        assert inferred_paragraph(source, context, quote) == (0, context)
        assert locate() == (offset-4, len(quote))
        assert flagged_hyphen_span(page, source, 0, context, quote, lambda pos: False) is None
        page.value = page.value.replace("test", "rest")
        assert locate() is None
        page.value = "prac\ufffetical case. prac\ufffetical case."
        source = context = page.value.replace("\ufffe", "\xad")
        assert flagged_hyphen_span(page, source, 0, context, quote, lambda pos: True) is None
    assert inferred_paragraph("a\n\nb", "a b", "a") is None


def test_trial_layout_requires_entire_page_unique_and_verified():
    from backend.domains.llm_wiki.pdf_quote_matching import (
        PageTextIndex, trial_layout_span, whole_page_trial,
    )

    def resolve(native, extracted, quote, flag=True):
        index = PageTextIndex(native, tuple(range(len(native))))
        return trial_layout_span(index, extracted, extracted, quote, lambda p: flag and p == 3)

    native = "abc\ufffedxyz"
    text = "abc-d X/y.sc/z.sc"
    assert resolve(native, text, "abc-d") is None
    with whole_page_trial():
        assert resolve(native, text, "abc-d") == (0, 5)
        assert resolve(native, text, "X/y.sc/z.sc") == (5, 3)
        assert resolve(native, text, "abc-d", False) is None
        assert resolve(native, text + "!", "abc-d") is None
        assert resolve(native + "xyz", text + " xyz", "X/y.sc/z.sc") is None
        assert resolve(native, text, "X/y.sc/k.sc") is None
        assert resolve(native + "scz", text + " scz", "sc/z.sc") is None


def test_reader_binds_small_caps_only_with_independent_page_agreement(monkeypatch):
    from types import SimpleNamespace
    from pypdfium2 import raw
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex
    from backend.services.llm_wiki_pdf_annotations import _page_span

    native = "abc\ufffedxyz"
    index = PageTextIndex(native, tuple(range(len(native))))
    source = "abc-d X/y.sc/z.sc"
    monkeypatch.setattr(raw, "FPDFText_IsHyphen", lambda page, pos: int(pos == 3))
    def resolve(context):
        return _page_span(SimpleNamespace(raw=True), index, 0, 0, context, "X/y.sc/z.sc", lambda _: source)
    assert resolve(source) == (5, 3)
    assert resolve("X/y.sc/z.sc") is None


def test_small_caps_without_discretionary_hyphen():
    from types import SimpleNamespace
    from backend.domains.llm_wiki.pdf_quote_matching import PageTextIndex
    from backend.services.llm_wiki_pdf_annotations import _page_span

    index = PageTextIndex("abcdxyz", tuple(range(7)))
    source = "abcd X/y.sc/z.sc"
    def resolve(context):
        return _page_span(SimpleNamespace(raw=True), index, 0, 0, context, "X/y.sc/z.sc", lambda _: source)
    assert resolve(source) == (4, 3)
    assert resolve("X/y.sc/z.sc") is None
