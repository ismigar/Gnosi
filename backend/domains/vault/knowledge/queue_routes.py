"""Authenticated controls for the resource processing queue."""
import asyncio
from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field


class ReadingQueueItem(BaseModel):
    item_id: str
    source_table_id: str
    title: str
    state: str


class ReadingQueueResponse(BaseModel):
    items: list[ReadingQueueItem]
    paused: bool
    concurrency: int
    limit_usd: float | None
    spent_usd: float


class ReadingQueueCommand(BaseModel):
    action: Literal["pause", "resume", "remove", "up", "down", "configure"]
    item_id: str = ""
    source_table_id: str = ""
    concurrency: int | None = Field(default=None, ge=1, le=8)
    limit_usd: float | None = Field(default=None, gt=0, allow_inf_nan=False)


def register_queue_routes(router: APIRouter, editor: Callable[..., Any]) -> None:
    @router.get("/llm-wiki/queue", dependencies=[Depends(editor)],
                response_model=ReadingQueueResponse)
    async def reading_queue_status() -> dict[str, object]:
        from backend.services.reading_queue import manage

        return await asyncio.to_thread(manage)


    @router.post("/llm-wiki/queue", dependencies=[Depends(editor)],
                 response_model=ReadingQueueResponse)
    async def reading_queue_change(payload: ReadingQueueCommand) -> dict[str, object]:
        from backend.services.reading_queue import manage
        from backend.services.llm_wiki_actions import LlmWikiActionError

        try:
            return await asyncio.to_thread(manage, payload.model_dump(exclude_unset=True))
        except LlmWikiActionError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
