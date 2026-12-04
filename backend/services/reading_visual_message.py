"""Attach a bounded local PDF excerpt to its digest-bound reading request."""
from __future__ import annotations

import base64
import hashlib

from langchain_core.messages import HumanMessage

from backend.services.agent_behavior import operation_input
from backend.services.agent_execution_models import AgentOperation


def validate_reading_crop(request: AgentOperation, png: bytes | None) -> None:
    digest = request.data.get("reading_crop_sha256")
    if png is None and digest is None:
        return
    if (request.operation != "knowledge.process-source.phase" or request.max_model_calls != 1
            or request.tool_mode != "none" or not png or len(png) > 512_000
            or not png.startswith(b"\x89PNG\r\n\x1a\n") or hashlib.sha256(png).hexdigest() != digest):
        raise ValueError("The visual reading operation requires its original bounded PDF crop")


def reading_message(request: AgentOperation, provider: str, png: bytes | None = None) -> HumanMessage:
    validate_reading_crop(request, png)
    text = operation_input(request, provider=provider)
    if png is None:
        return HumanMessage(content=text)
    return HumanMessage(content=[{"type": "text", "text": text}, {"type": "image_url", "image_url": {
        "url": "data:image/png;base64," + base64.b64encode(png).decode("ascii"), "detail": "high"}}])
