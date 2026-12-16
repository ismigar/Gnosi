"""Attach a bounded local PDF excerpt to its digest-bound reading request."""
from __future__ import annotations

import base64
import hashlib

from langchain_core.messages import HumanMessage

from backend.services.agent_behavior import operation_input
from backend.services.agent_execution_models import AgentOperation


ReadingCrop = bytes | tuple[bytes, ...]


def crop_digest(png: ReadingCrop) -> str:
    if isinstance(png, bytes):
        return hashlib.sha256(png).hexdigest()
    return hashlib.sha256(b"panels:" + b"".join(hashlib.sha256(part).digest() for part in png)).hexdigest()


def validate_reading_crop(request: AgentOperation, png: ReadingCrop | None) -> None:
    digest = request.data.get("reading_crop_sha256")
    if png is None and digest is None:
        return
    panels = (png,) if isinstance(png, bytes) else png
    maximum = 3
    if isinstance(png, tuple) and len(png) > maximum:
        from backend.services.reading_section_capacity import MAX_PANELS, large_review
        if large_review(request, digest):
            maximum = MAX_PANELS
    if (request.operation != "knowledge.process-source.phase" or request.max_model_calls != 1
            or request.tool_mode != "none" or not png or not panels
            or (isinstance(png, tuple) and not 2 <= len(png) <= maximum)
            or any(len(part) > 512_000 or not part.startswith(b"\x89PNG\r\n\x1a\n") for part in panels)
            or crop_digest(png) != digest):
        raise ValueError("The visual reading operation requires its original bounded PDF crop")


def reading_message(request: AgentOperation, provider: str, png: ReadingCrop | None = None) -> HumanMessage:
    validate_reading_crop(request, png)
    text = operation_input(request, provider=provider)
    if png is None:
        return HumanMessage(content=text)
    panels = (png,) if isinstance(png, bytes) else png
    return HumanMessage(content=[{"type": "text", "text": text}, *[
        {"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(part).decode("ascii"), "detail": "high"}}
        for part in panels]])
