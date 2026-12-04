"""Keep several disputed PDF readings in one source-bound visual follow-up."""
from __future__ import annotations

from collections.abc import Callable
from io import BytesIO
from typing import Any

from backend.domains.llm_wiki.audit_corrections import Correction
from backend.domains.llm_wiki.audit_visual_repair import apply_visual, visual_crop, visual_request
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj, validate_schema


def _image_sheet(crops: list[bytes]) -> bytes:
    from PIL import Image, ImageDraw
    from contextlib import ExitStack

    with ExitStack() as stack:
        images = [stack.enter_context(Image.open(BytesIO(crop))) for crop in crops]
        with Image.new('L', (max(i.width for i in images) + 36,
                              sum(i.height + 8 for i in images)), color=255) as sheet:
            pen = ImageDraw.Draw(sheet)
            y = 0
            for number, image in enumerate(images, 1):
                pen.text((6, y), str(number), fill=0)
                sheet.paste(image, (36, y))
                y += image.height + 8
            out = BytesIO()
            sheet.save(out, format='PNG', optimize=True)
            return out.getvalue()


def prepare_excerpts(worker: ContextualReader, entry: Correction, previous: dict[str, Any],
                     targets: list[tuple[dict[str, object], str]]) -> tuple[
                         dict[str, Any], bytes, Callable[[dict[str, Any]], dict[str, Any]]]:
    from pypdfium2 import PdfiumError  # type: ignore[import-untyped]

    if not 2 <= len(targets) <= 6:
        raise ValueError('The visual review requires two to six excerpts')
    first, anchor = targets[0]
    payload = visual_request(entry, previous, first, anchor)
    excerpts: dict[str, dict[str, Any]] = {f'excerpt_{i}': {'source': source_view(s), 'anchor': a} for i, (s, a) in enumerate(targets, 1)}
    payload['excerpts'] = excerpts
    payload['support'] = [source_view(s) for s in entry.evidence if s != entry.case.primary]
    payload['source_binding'] = fingerprint([payload['source_binding'], excerpts])
    try:
        image = _image_sheet([visual_crop(worker, entry, source, literal) for source, literal in targets])
    except PdfiumError as error:
        raise ValueError('A PDF excerpt could not be rendered') from error
    if len(image) > 512_000:
        raise ValueError('The grouped PDF excerpts exceed the visual review limit')
    fields = dict(payload['output_schema']['properties'])
    del fields['printed_reading']
    fields['printed_readings'] = obj({key: TEXT for key in excerpts})
    payload['output_schema'] = obj(fields)
    payload['instruction'] += (
        ' The image has numbered rows corresponding to the excerpts in order. Record the exact printed'
        ' wording of each row in printed_readings and explain each in the explanation. Set legible false if'
        ' any row is insufficient. Resolve contextual claims only to the extent supported by the originals.'
    )

    def validate(response: dict[str, Any]) -> dict[str, Any]:
        validate_schema(response, payload['output_schema'])
        readings = response['printed_readings']
        remarks = []
        for key, excerpt in excerpts.items():
            reading = readings[key].strip()
            if not reading or reading not in response['explanation']:
                raise ValueError('Each printed reading must be transcribed and explained')
            remarks.append(f"PDF {excerpt['source']['location']} · «{excerpt['anchor']}» → «{reading}»")
        merged = {k: v for k, v in response.items() if k != 'printed_readings'}
        merged['printed_reading'] = readings['excerpt_1']
        audit = apply_visual(worker, entry, previous, first, anchor, merged)
        audit['assessment'] += '\n' + '\n'.join(remarks)
        return audit

    return payload, image, validate
