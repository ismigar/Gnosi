"""Exercise the agent's real preview, confirmation and locked template writer."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.domains.agent import gnosi_template_actions as actions
from backend.domains.vault.citations import lookup_routes
from backend.domains.vault.pages.foundation import parse_frontmatter
from backend.services.context_vars import active_vault_path


@pytest.mark.parametrize("event", ["stale", "template", "row", "unchanged"])
def test_apply_only_previewed_revisions(event, tmp_path, monkeypatch):
    paths = {key: tmp_path / f"{key}.md" for key in ("row", "template")}

    def write(key, stage, body):
        path = paths[key]
        path.write_text(
            f"---\nid: {key}\ntable_id: tbl\ntitle: {key}\nstage: {stage}\n"
            f"is_template: {'true' if key == 'template' else 'false'}\n---\n{body}"
        )
        return SimpleNamespace(path=path, metadata=parse_frontmatter(path.read_text(), path)[0])

    async def lock(page_id):
        if event == "row":
            write(page_id, "pending", "concurrent edit")
        return asyncio.Lock()

    def save(path, metadata, body):
        assert path == paths["row"]
        write("row", metadata["stage"], body)
        return "saved"

    def dependencies():
        if event == "template":
            write("template", "pending", "unconfirmed template")
        return SimpleNamespace(
            find_page=paths.get, parse_frontmatter=parse_frontmatter,
            table_id=lambda meta: meta["table_id"], table_by_id=actions._table,
            page_write_lock=lock, save_page=save, refresh_page_index=lambda *_: None,
            invalidate_page_cache=lambda: None, invalidate_citation_index=lambda: None,
        )

    token = active_vault_path.set(tmp_path)
    try:
        index = [write("template", "pending", "confirmed body"), write("row", "pending", "original")]
        monkeypatch.setattr(actions, "_indexed_table_pages", lambda _: index)
        monkeypatch.setattr(actions, "_table", lambda _: {"id": "tbl", "properties": []})
        monkeypatch.setattr(actions, "_resolve_page", paths.get)
        monkeypatch.setattr(actions, "_confirmation", lambda _, args, details: json.dumps(args))
        monkeypatch.setattr(lookup_routes, "_metadata_mutation_dependencies", dependencies)
        if event == "stale":
            write("row", "done", "original")
        preview = json.loads(actions.prepare_bulk_apply_template(
            "template", table_id_or_name="tbl", filter_field="stage", filter_value="pending"
        ))
        if event == "stale":
            assert "No matching" in preview["error"]
            assert "pages" not in preview
        elif event == "template":
            with pytest.raises(HTTPException) as error:
                asyncio.run(actions.execute_bulk_apply_template(preview, "personal", None))
            assert error.value.status_code == 409
        else:
            result = asyncio.run(actions.execute_bulk_apply_template(preview, "personal", None))
            if event == "row":
                assert result["status"] == "partial"
                assert result["updated_count"] == 0
                assert result["conflicts"][0]["page_id"] == "row"
            else:
                assert result["updated_count"] == 1
        expected = {"row": "concurrent edit", "unchanged": "confirmed body"}.get(event, "original")
        assert paths["row"].read_text().endswith(expected)
    finally:
        active_vault_path.reset(token)
