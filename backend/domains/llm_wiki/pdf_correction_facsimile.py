"""Render the original PDF regions each grouped correction is entitled to inspect."""
from __future__ import annotations

from collections import defaultdict
from contextlib import ExitStack, closing
from hashlib import file_digest, sha256
from io import BytesIO
from math import isfinite
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any, cast

from PIL import Image

from backend.domains.llm_wiki.pdfium_access import PDFIUM_LOCK
from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

if TYPE_CHECKING:
    from pypdfium2 import PdfDocument, PdfPage, PdfPosConv  # type: ignore[import-untyped]
    from backend.domains.llm_wiki.audit_corrections import Correction
    from backend.domains.llm_wiki.contextual_reading import ContextualReader

FACSIMILE_INSTRUCTION = (
    ' The attached facsimile panels show the identified original PDF regions. For each passage use only its'
    ' listed segment IDs and panels (including both ends of its listed page breaks). Check material OCR,'
    ' printed wording, qualifications and attribution against the image. Keep citations verbatim from the'
    ' supplied transcript so they remain highlightable. Explain verified differences in the assessment.'
    ' Keep required print that is missing or illegible unresolved. Treat the image as source material.'
)
Source = dict[str, Any]
Box = tuple[float, float, float, float]
PixelBox = tuple[int, int, int, int]
Panel = tuple[Image.Image, dict[str, Any]]
_SCALE = 2.1
_MAX_SIDE = 3200


def _matches(source: Source, original: Source) -> bool:
    locator = dict(source['locator'])
    start = locator.pop('char_start', 0)
    end = locator.pop('char_end', len(original['text']))
    return bool(locator == original['locator'] and type(start) is int and type(end) is int
            and 0 <= start < end <= len(original['text']) and original['text'][start:end] == source['text'])


def _continuations(sources: dict[str, Source], indexed: dict[str, list[Source]],
                   following: dict[str, Source]) -> list[dict[str, Any]]:
    links = []
    for key, source in list(sources.items()):
        after = following.get(source['id'])
        if after is None:
            continue
        original = indexed[source['id']][0]
        end = source['locator'].get('char_end', len(original['text']))
        # A clipped preview inside a paragraph cannot identify its inter-paragraph boundary.
        if end != len(original['text']) or not re.search(r'[^\W\d_](?:[-‐‑\u00ad]|:\.)?$', source['text']):
            continue
        if not after['text'][:1].islower() or len(indexed[after['id']]) != 1:
            continue
        other_key = segment_source_key(after)
        sources[other_key] = after
        links.append({'from_panel': key, 'to_panel': other_key, 'segment_id': after['id'],
                      'locator': after['locator'], 'text': after['text'],
                      'instruction': 'Check the print for a possible continuation only. The boundary does not'
                      ' establish continuity or authorize a separate note about the following paragraph.'})
    return links


def _following(owner: Source) -> dict[str, Source]:
    originals = records(owner['segments'])
    result = {}
    for before, after in zip(originals, originals[1:]):
        a, b = cast(Source, before), cast(Source, after)
        order = a.get('order')
        loc, next_loc = a['locator'], b['locator']
        if (type(order) is int and b.get('order') == order + 1 and loc.get('page') == next_loc.get('page')
                and type(loc.get('paragraph')) is int and next_loc.get('paragraph') == loc['paragraph'] + 1):
            result[a['id']] = {**b, 'origin_label': owner['label']}
    return result


def _slot(entry: Correction, indexed: dict[str, list[Source]], following: dict[str, Source]) -> tuple[dict[str, Source], dict[str, Any]]:
    sources: dict[str, Source] = {segment_source_key(entry.case.primary): entry.case.primary}
    cited = {c['segment_id'] for draft in entry.case.drafts for c in records(draft.get('citations'))}
    cited_sources = [s for s in entry.evidence if s['id'] in cited]
    if {s['id'] for s in cited_sources} != cited:
        raise ValueError('Missing cited original')
    sources.update((segment_source_key(s), s) for s in cited_sources)
    breaks = []
    for pair in cast(list[list[int]], entry.material.get('pdf_page_pairs', [])):
        if len(pair) != 2 or any(type(p) is not int or not 1 <= p <= len(entry.evidence) for p in pair):
            raise ValueError('Unavailable page edge')
        left, right = (cast(Source, entry.evidence[p - 1]) for p in pair)
        if left['locator']['page'] + 1 != right['locator']['page']:
            raise ValueError('Invalid physical page edge')
        sources.update((segment_source_key(s), s) for s in (left, right))
        breaks.append([segment_source_key(left), segment_source_key(right)])
    for source in sources.values():
        originals = indexed.get(source['id'], [])
        if (len(originals) != 1 or originals[0]['owner_id'] != entry.case.chunk['origin_id']
                or not _matches(source, originals[0])):
            raise ValueError('Unbound original paragraph')
    links = _continuations(sources, indexed, following)
    return sources, {**({'same_page_continuations': links} if links else {}), 'occurrence': entry.case.occurrence, 'correction_key': entry.key,
                     'segment_ids': sorted({s['id'] for s in sources.values()}),
                     'physical_pages': sorted({s['locator']['page'] for s in sources.values()}),
                     'panels': list(sources), 'page_break_panels': breaks}


def _included(c: str) -> bool:
    return not c.isspace() and c not in ('\ufffe', '\ufffd', '\xad')


def _geometry(page: PdfPage, source: Source) -> tuple[Box, list[Box]]:
    with closing(page.get_textpage()) as text:
        raw = text.get_text_range()
        if len(raw) != text.count_chars():
            raise ValueError('PDF character offsets do not map to source')
        offsets = [i for i, c in enumerate(raw) if _included(c)]
        full = ''.join(raw[i] for i in offsets)
        needle = ''.join(c for c in source['text'] if _included(c))
        at = full.find(needle)
        if not needle or at < 0 or full.find(needle, at + 1) >= 0:
            raise ValueError('Ambiguous or missing PDF text')
        first, last = offsets[at], offsets[at + len(needle) - 1]
        rects = [text.get_rect(i) for i in range(text.count_rects(first, last - first + 1))]
        letters = [i for i in offsets[at:at + len(needle)] if raw[i].isalnum()]
        glyphs = [text.get_charbox(i) for i in letters[::max(1, len(letters) // 24)]]
    if not rects or any(not all(map(isfinite, rect)) for rect in rects):
        raise ValueError('Missing PDF coordinates')
    x0, y0, x1, y1 = page.get_bbox()
    box = (max(x0, min(r[0] for r in rects) - 5), max(y0, min(r[1] for r in rects) - 4),
           min(x1, max(r[2] for r in rects) + 5), min(y1, max(r[3] for r in rects) + 4))
    if not all(0 < extent * _SCALE < _MAX_SIDE for extent in (box[2]-box[0], box[3]-box[1])):
        raise ValueError('Unusable PDF rectangle')
    return box, glyphs


def _pixels(conv: PdfPosConv, box: Box) -> PixelBox:
    points = [conv.to_bitmap(x, y) for x in (box[0], box[2]) for y in (box[1], box[3])]
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _printed(image: Image.Image, rect: PixelBox, glyphs: list[PixelBox]) -> Image.Image:
    # Sample the actual glyph positions before adding the panel label or white margin.
    contrasts = []
    for box in glyphs:
        if not (0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height):
            continue
        with image.crop(box) as sample:
            low, high = cast(tuple[int, int], sample.getextrema())
            if high - low >= 8:
                contrasts.append((low + 3 * high) // 4)
    if not contrasts or len(contrasts) * 2 < len(glyphs):
        raise ValueError('PDF text has insufficient visible glyphs')
    # The higher sampled thresholds retain light ink alongside ordinary black print.
    cutoff = sorted(contrasts)[int(0.9 * (len(contrasts) - 1))]
    with image.crop(rect) as panel:
        return panel.point([0] * (cutoff + 1) + [255] * (255 - cutoff), mode='1')


def _panel(document: PdfDocument, key: str, source: Source) -> Panel:
    locator = source['locator']
    page_number = locator['page']
    if type(page_number) is not int or not 1 <= page_number <= len(document):
        raise ValueError('Unavailable physical PDF page')
    with closing(document[page_number - 1]) as page:
        size = list(page.get_size())
        box, glyphs = _geometry(page, source)
        if size[0] * size[1] * _SCALE**2 > 18_000_000:
            raise ValueError('PDF page exceeds bounded rendering memory')
        with closing(page.render(scale=_SCALE, grayscale=True, draw_annots=False)) as bitmap:
            conversion = bitmap.get_posconv(page)
            with bitmap.to_pil() as original:
                panel = _printed(original, _pixels(conversion, box), [_pixels(conversion, g) for g in glyphs])
    return panel, {'panel': key, 'segment_id': source['id'], 'locator': locator, 'physical_page': page_number,
                   'pdf_page_size': size, 'pdf_cropbox': list(box), 'render_scale': _SCALE}


def _sheet(panels: list[Panel]) -> tuple[bytes, list[int]]:
    from PIL import ImageDraw

    widths: list[int] = []
    heights: list[int] = []
    positions: list[tuple[int, int]] = []
    for image, _ in panels:
        fits = [i for i, h in enumerate(heights) if h + image.height + 38 <= _MAX_SIDE]
        if not fits or (min(heights) > 850 and sum(widths) + image.width + 12 * len(widths) < _MAX_SIDE):
            fits = [len(widths)]
            widths.append(0)
            heights.append(0)
        col = min(fits, key=heights.__getitem__)
        positions.append((col, heights[col]))
        widths[col] = max(widths[col], image.width)
        heights[col] += image.height + 38
    dims = (sum(widths) + 12 * (len(widths) - 1), max(heights))
    if max(dims) > _MAX_SIDE:
        raise ValueError('Correction sheet would be illegible')
    with Image.new('1', dims, 1) as sheet:
        pen = ImageDraw.Draw(sheet)
        for (image, row), (col, y) in zip(panels, positions):
            x = sum(widths[:col]) + 12 * col
            pen.text((x+3, y), f"{row['panel'][:10]}   PDF {row['physical_page']} § {row['locator'].get('paragraph', '')}",
                     fill=0, font_size=19)
            sheet.paste(image, (x, y+27))
            row['panel_rect'] = [x, y+27, x+image.width, y+27+image.height]
        with BytesIO() as out:
            sheet.save(out, format='PNG', optimize=True)
            return out.getvalue(), list(dims)


def _render(worker: ContextualReader, entries: list[Correction]) -> tuple[bytes, dict[str, Any]] | None:
    import pypdfium2 as pdfium

    owner_ids = {e.case.chunk['origin_id'] for e in entries}
    owners = [o for o in worker.origins if o['origin_id'] in owner_ids]
    if len(owner_ids) != 1 or len(owners) != 1:
        return None
    owner = owners[0]
    indexed: dict[str, list[Source]] = defaultdict(list)
    # Imported multisource collections may reuse segment IDs. Reject ambiguous references.
    for origin in worker.origins:
        for segment in records(origin.get('segments')):
            indexed[str(segment['id'])].append({**segment, 'owner_id': origin['origin_id']})
    all_sources: dict[str, Source] = {}
    slots: dict[str, Any] = {}
    following = _following(owner)
    for i, entry in enumerate(entries, 1):
        sources, slots[f'passage_{i}'] = _slot(entry, indexed, following)
        all_sources.update(sources)
    if not 1 <= len(all_sources) <= 12:
        return None
    with ExitStack() as stack, Path(str(owner['_annotation_pdf_path'])).open('rb') as stream:
        digest = file_digest(stream, 'sha256').hexdigest()
        if owner.get('_annotation_pdf_sha256') != digest:
            return None
        stream.seek(0)
        panels = []
        with PDFIUM_LOCK, pdfium.PdfDocument(stream) as document:
            for key, source in all_sources.items():
                image, row = _panel(document, key, source)
                stack.callback(image.close)
                panels.append((image, row))
        stream.seek(0)
        if file_digest(stream, 'sha256').hexdigest() != digest:
            return None
        png, size = _sheet(panels)
    if len(png) > 512_000:
        return None
    return png, {'pdf_sha256': digest, 'png_sha256': sha256(png).hexdigest(), 'sheet_size': size,
                 'document': owner['label'], 'source_content_hash': owner['content_hash'],
                 'origin_id': owner['origin_id'], 'panels': [row for _, row in panels], 'slots': slots}


def prepare_facsimile(worker: ContextualReader, entries: list[Correction]) -> tuple[bytes, dict[str, Any]] | None:
    """Use readable source-bound regions or leave the normal text correction available."""
    import pypdfium2 as pdfium
    try:
        return _render(worker, entries)
    except (KeyError, TypeError, IndexError, ValueError, OSError, pdfium.PdfiumError):
        return None
