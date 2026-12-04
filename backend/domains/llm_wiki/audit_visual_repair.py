"""Ask the reviewer to resolve a saved transcription doubt using the corresponding PDF excerpt."""
from __future__ import annotations

from typing import Any

from backend.domains.llm_wiki.audit_amendments import open_findings
from backend.domains.llm_wiki.audit_corrections import Correction, checked_correction
from backend.domains.llm_wiki.audit_findings import check_resolutions, resolution_schema
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj, validate_schema
from backend.domains.llm_wiki.semantic_context import source_view


def visual_request(entry: Correction, previous: dict[str, Any], source: dict[str, object], anchor: str) -> dict[str, Any]:
    issues = open_findings(previous)
    if not issues or source not in entry.evidence or not anchor.strip() or str(source['text']).count(anchor) != 1:
        raise ValueError('A visual review needs a saved finding and a unique anchor in its source')
    changes = {f'change_{index}': TEXT for index, _ in enumerate(previous.get('changes', []), 1)}
    schema = obj({'legible': {'type': 'boolean'}, 'printed_reading': TEXT, 'explanation': TEXT,
                  'dispositions': resolution_schema(issues), 'prior_changes': obj(changes), 'audit': entry.schema})
    return {'reading_engine': 'semantic', 'phase': 'source-visual-repair',
            'source_binding': fingerprint([entry.key, previous, source['id'], anchor]),
            'primary': entry.material['original'], 'ocr_source': source_view(source),
            'ocr_anchor': anchor, 'saved_findings': issues, 'coverage': entry.material['coverage'],
            'drafts': entry.material['drafts'], 'properties': entry.material['properties'],
            'previous_decision': previous, 'output_schema': schema,
            'instruction': 'Inspect the actual attached crop. Transcribe the disputed printed wording and explain '
            'each saved finding, quoting the exact printed_reading in the explanation. If illegible or insufficient set legible false and keep the issue open. '
            'Reconcile the previous decision with the image. Put corrected printed wording in prose. Every '
            'quotation must remain a literal, geometrically locatable substring of the supplied source. Choose '
            'an unaffected short anchor instead of quoting faulty OCR. evidence_quote must be one exact '
            'substring of primary.text without page labels. Every changed note must cite the primary; withdraw '
            'any proposed addition originating only in support. Explain the disposition of each previous change '
            'in prior_changes. Keep valid changes and finding IDs.'}


def apply_visual(worker: ContextualReader, entry: Correction, previous: dict[str, Any], source: dict[str, object],
                 anchor: str, response: dict[str, Any]) -> dict[str, Any]:
    payload = visual_request(entry, previous, source, anchor)
    validate_schema(response, payload['output_schema'])
    if not response['legible'] or not all(str(t).strip() for t in (
            response['printed_reading'], response['explanation'], *response['prior_changes'].values())):
        raise ValueError('The printed excerpt still requires review')
    check_resolutions({'finding_resolutions': response['dispositions']}, open_findings(previous))
    if (any(value['status'] != 'addressed' for value in response['dispositions'].values())
            or response['printed_reading'].strip() not in response['explanation']):
        raise ValueError('The printed reading must be explicitly confirmed in the visual explanation')
    audit = dict(response['audit'])
    remarks = [audit['assessment'], f"PDF {source_view(source)['location']} · «{response['printed_reading']}»",
               response['explanation']]
    for key, finding in open_findings(previous).items():
        remarks.append(f"{finding} — {response['dispositions'][key]['reason']}")
    audit['assessment'] = "\n".join(remarks)
    return checked_correction(worker, entry, audit)


def visual_crop(worker: ContextualReader, entry: Correction, source: dict[str, object], anchor: str) -> bytes:
    """Resolve the file and physical page from the specific saved citation origin."""
    from pathlib import Path
    from backend.domains.llm_wiki.chunking import record, records
    from backend.domains.llm_wiki.pdf_visual_crop import render_anchor_crop

    owners = [origin for origin in worker.origins if any(
        all(segment.get(key) == source.get(key) for key in ('id', 'locator', 'text'))
        for segment in records(origin.get('segments')))]
    page = record(source.get('locator')).get('page')
    if (source not in entry.evidence or len(owners) != 1 or type(page) is not int
            or not owners[0].get('_annotation_pdf_path') or anchor not in str(source.get('text', ''))):
        raise ValueError('The visual review requires one identifiable PDF source and page')
    return render_anchor_crop(Path(str(owners[0]['_annotation_pdf_path'])), page, anchor)
