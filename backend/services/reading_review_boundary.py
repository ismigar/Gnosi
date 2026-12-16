"""Price a proposed PDF review boundary locally against the original three requests."""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from typing import Any

from langchain_core.messages import SystemMessage
from PIL import Image

from backend.agent.reading_model_catalog import DEFAULT_OFFERS
from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.contextual_reading import ContextualReader, ReadingCheckpointUnavailable
from backend.domains.llm_wiki.pdf_review_excerpts import quote_bindings
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_pool import review_payload, retained_citations
from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, review_page_context
from backend.services.llm_wiki_reading_runtime import ReadingRuntime
from backend.services.agent_execution_models import AgentOperation
from backend.services.reading_budget import ReservationQuote, reservation_quote
from backend.services.reading_correction_facsimile import bind_image, with_visual_pages
from backend.services.reading_performance import direct_endpoint, output_allowance
from backend.services.reading_visual_message import ReadingCrop, crop_digest, reading_message

Row = dict[str, Any]
Claim = tuple[str, str]
Panels = dict[tuple[int, ...], bytes]


def eligible(reviewer: Any) -> bool:
    return (isinstance(reviewer, ReadingRuntime) and reviewer.provider == "openai"
            and reviewer.model in DEFAULT_OFFERS and direct_endpoint(reviewer.provider_base_url))


@dataclass(frozen=True)
class Quote:
    amount: Decimal
    output: int
    text_bound: int
    panels: Panels
    layout: Row
    choices: set[Claim]
    primary: dict[int, set[Claim]]
    own: dict[int, set[Claim]]
    reservation: dict[str, str] | None = None

    def covers(self, prior: Quote) -> bool:
        return (prior.choices <= self.choices and all(
            prior.primary[i] <= self.primary[i] and prior.own[i] <= self.own[i]
            for i in self.primary.keys() & prior.primary.keys()))


def _panels(runtime: ReadingRuntime, data: Row) -> Panels:
    manifest = data.get("visual_pages")
    crop = runtime.correction_crop
    if not crop or not manifest or data.get("corroborated_scan"):
        raise ReadingInputTooLarge("Need all original visual pages")
    labels = manifest.get("panel_pages", [manifest["pages"]])
    images = (crop,) if isinstance(crop, bytes) else crop
    return {tuple(pages): image for pages, image in zip(labels, images, strict=True)}


def quote(reader: ContextualReader, batch: ReviewBatch) -> Quote:
    """Use the enriched wire, actual schema, visual transport and the reservation tariff."""
    runtime, payload = review_payload(reader, batch)
    panels = _panels(runtime, payload)
    data = {"phase": "verify", "resource": reader.title, "language": reader.language, **payload}
    evidence = batch.evidence
    bindings = quote_bindings(evidence)
    if len({visible for visible, _ in bindings}) < len(set(bindings)):
        data["pdf_quote_sources"] = bindings
    context = review_page_context(reader, batch)
    data = ContextualReader._review_request(reader, data, "verify", context, evidence, bindings,
                                            True, retained_citations(batch))
    prompt = encoded(data)
    selection, body, schema, size = runtime._structured_input(prompt, data)
    if (max(size, runtime.count_tokens(prompt)) > runtime.input_budget or not selection
            or len(selection.primary_ids) != len(batch.entries) or not all(selection.primary_ids)
            or len(selection.own_primary_ids or selection.primary_ids) != len(batch.entries)):
        raise ReadingInputTooLarge("Incomplete review catalog or insufficient capacity")
    operation = runtime._reading_operation(body, schema, 150, data)
    bind_image(operation, data, runtime.correction_crop)
    cap = output_allowance(operation)
    if cap != batch.payload.get("_review_output_tokens", cap):
        raise ReadingInputTooLarge("Unsupported review response allowance")
    reservation = _price(runtime, operation, schema, cap)
    # A page link causes explicit binding. Compare the same physical
    # identities even if only one of the original requests had links.
    aliases = {} if "pdf_quote_sources" in data else dict(bindings)
    choices = {k: (aliases.get(selection.quote_sources[k], selection.quote_sources[k]), v)
               for k, v in selection.quotes.items()}

    def per_note(ids: list[list[int]]) -> dict[int, set[Claim]]:
        return {i: {choices[k] for k in keys} for i, keys in enumerate(ids, batch.offset)}

    from backend.services.reading_section_capacity import proof
    binding = proof(runtime, operation, reservation.amount) if payload.get("review_units") else None
    return Quote(reservation.amount, cap, reservation.text_bound, panels, payload["layout_evidence"], set(choices.values()),
                 per_note(selection.primary_ids), per_note(selection.own_primary_ids or selection.primary_ids), binding)


def _price(runtime: ReadingRuntime, operation: AgentOperation, schema: Row, cap: int) -> ReservationQuote:
    messages = [SystemMessage(content=runtime.instructions),
                reading_message(operation, runtime.provider, runtime.correction_crop)]
    params = {"max_output_tokens": cap, "response_format": {"type": "json_schema", "json_schema": {
        "name": "response", "strict": True, "schema": schema}}}
    from backend.agent.model_catalog import catalog_model_cost
    rates = catalog_model_cost(runtime.provider, runtime.model, prefer_published=False)
    if rates is None:
        raise ReadingInputTooLarge("Cannot price the complete review")
    return reservation_quote(messages, params, rates, runtime.provider, runtime.model)


def synthesis_price(reader: ContextualReader, runtime: Any, payload: Row) -> Decimal:
    """Compare final prompts on the same route, schema and output allowance."""
    assert isinstance(runtime, ReadingRuntime)
    data = {"phase": "source-synthesis", "resource": reader.title, "language": reader.language, **payload}
    prompt = encoded(data)
    _, body, schema, size = runtime._structured_input(prompt, data)
    if max(size, runtime.count_tokens(prompt)) > runtime.input_budget:
        raise ReadingInputTooLarge("Section synthesis exceeds input capacity")
    operation = runtime._reading_operation(body, schema, 150, data)
    return _price(runtime, operation, schema, output_allowance(operation)).amount


def _embedded(single: bytes, larger: bytes, at_end: bool) -> bool:
    """Check all original pixels including the printed label. A scaled copy is insufficient."""
    with Image.open(BytesIO(single)) as image, Image.open(BytesIO(larger)) as panel:
        if image.width != panel.width or image.height >= panel.height:
            return False
        top = panel.height - image.height if at_end else 0
        region = panel.crop((0, top, image.width, top + image.height))
        return region.convert("RGB").tobytes() == image.convert("RGB").tobytes()


def visual(first: Quote, second: Quote, origin: str) -> Row:
    return combined_visual([first, second], origin)


def combined_visual(prices: list[Quote], origin: str, *, whole: bool = False) -> Row:
    """Store page identities and digests only. Require byte-exact renders on resumption."""
    first = prices[0]
    panels: Panels = {}
    for price in prices:
        if price.layout["document"] != first.layout["document"]:
            raise ReadingInputTooLarge("Different review documents")
        for pages, png in price.panels.items():
            if panels.setdefault(pages, png) != png:
                raise ReadingInputTooLarge("Inconsistent original renders")
    for group, png in list(panels.items()):
        if len(group) == 1 and any(len(p) > 1 and group[0] in (p[0], p[-1])
                                    and _embedded(png, other, group[0] == p[-1]) for p, other in panels.items()):
            del panels[group]
    from backend.services.reading_section_capacity import MAX_PANELS
    if len(panels) > (MAX_PANELS if whole else 3):
        raise ReadingInputTooLarge("Too many distinct review panels")
    reasons = {k: list(v) for q in prices for k, v in q.layout["pages"].items()}
    return {"origin": origin, "document": first.layout["document"], "reasons": reasons,
            "panels": [[list(pages), sha256(png).hexdigest()] for pages, png in panels.items()]}


def attach(runtime: ReadingRuntime, reader: ContextualReader, saved: Row,
           payload: Row) -> tuple[ReadingRuntime, Row]:
    from backend.services.reading_correction_facsimile import _LAYOUT_REVIEW

    spec = saved["visual"]
    reasons = {int(k): tuple(v) for k, v in spec["reasons"].items()}
    images = []
    for pages, digest in spec["panels"]:
        bound, data = with_visual_pages(runtime, reader, spec["origin"], pages, {"instruction": ""},
                                        phase="verify", reasons=reasons)
        png = bound.correction_crop
        if (not isinstance(png, bytes) or sha256(png).hexdigest() != digest
                or data.get("visual_pages", {}).get("pages") != pages):
            raise ReadingCheckpointUnavailable("Original review image unavailable")
        images.append(png)
    crop: ReadingCrop = images[0] if len(images) == 1 else tuple(images)
    manifest: Row = {"kind": "visual_pages", "png_sha256": crop_digest(crop), "pages": sorted(reasons),
                     "reasons": spec["reasons"], "panel_pages": [pages for pages, _ in spec["panels"]]}
    instruction = payload["instruction"] + _LAYOUT_REVIEW + data["instruction"]
    if len(images) > 1:
        manifest["panel_sha256"] = [digest for _, digest in spec["panels"]]
        instruction += " Read every image. panel_pages lists the printed page labels in each image in order."
    if ("scanned_prose",) in reasons.values():
        instruction += (" Check the OCR against every scanned page, including negations, figures, footnotes"
                        " and attribution. Inspect unexpected visual material. Resolve each note separately.")
    instruction += " Check any continuation across the page boundary. Keep exact citations separate."
    if saved["opening"]:
        instruction += (" The opening claim and its first subsection are supplied together."
                        " Check the criteria separately. Keep every independently useful claim.")
    layout = {"document": spec["document"], "pages": spec["reasons"]}
    if "units" in saved:
        payload = {**payload, "review_units": saved["units"]}
        instruction += (
            " Read each review_units section in order as one argument within the global map."
            " Numbers in order are assigned local notes (1-based). Objects are read-only drafts from the same"
            " section. They are context, never evidence or decisions. shared_quotes lists 1-based positions in"
            " that section, a comparison cue only. Compare claims even without shared words or citations."
            " Identify when a principle, its reasons, qualifications and example form a single meaningful idea."
            " Distinguish independently useful criteria. Flag links in assessment, defer joins to synthesis."
            " Ground each assigned note separately in the originals. Never omit or edit a sibling draft.")
        runtime = replace(runtime, section_reservation=saved.get("reservation"),
                          section_panels=manifest["png_sha256"])
    return replace(runtime, correction_crop=crop), {**payload, "instruction": instruction,
                                                    "visual_pages": manifest, "layout_evidence": layout}
