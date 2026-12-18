from __future__ import annotations

import asyncio
from contextlib import aclosing
from pathlib import Path

from backend.domains.vault.pages import cache
from backend.domains.vault.pages import membership_events as events
from backend.services.context_vars import active_vault_path


def test_page_membership_stream_is_scoped_and_preserves_synced_messages(tmp_path: Path) -> None:
    async def verify() -> None:
        vault = tmp_path / "vault"
        other_vault = tmp_path / "other"
        synced: asyncio.Queue[str] = asyncio.Queue()
        stream = events.merge_membership_stream(str(vault), synced)
        async with aclosing(stream):
            assert "event: ready" in await anext(stream)
            token = active_vault_path.set(other_vault)
            try:
                events.publish_page_membership("deleted", "outside")
            finally:
                active_vault_path.reset(token)
            token = active_vault_path.set(vault)
            try:
                events.publish_page_membership("deleted", "a")
                events.publish_page_membership("restored", "a")
            finally:
                active_vault_path.reset(token)
            assert '{"action": "deleted", "pageId": "a"}' in await asyncio.wait_for(anext(stream), 1)
            assert '{"action": "restored", "pageId": "a"}' in await asyncio.wait_for(anext(stream), 1)
            synced.put_nowait("a-block")
            assert await asyncio.wait_for(anext(stream), 1) == 'data: {"syncId": "a-block"}\n\n'
        assert str(vault) not in events._subscribers

    asyncio.run(verify())

def test_a_read_started_before_a_write_cannot_repopulate_the_cache() -> None:
    revision = cache.page_response_cache_revision()
    cache.invalidate_page_responses()
    assert not cache.store_page_response_if_current("before-delete", [], revision)
    assert cache.get_cached_page_response("before-delete") is None
