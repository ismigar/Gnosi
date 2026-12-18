"""Load a single resource's immutable publication for a read-only comparison."""
from __future__ import annotations

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.editorial_preview import editorial_preview
from backend.services import llm_wiki_storage


def load_editorial_preview(resource: str, table: str) -> dict[str, object]:
    from backend.services.llm_wiki_actions import LlmWikiActionError

    status = llm_wiki_storage.get_job_status(resource, table)
    owner = str(status.get("source_table_id") or "")
    manifest = llm_wiki_storage.load_manifest(owner, resource)
    published = str(manifest.get("last_job_id") or "")
    if (not owner or not published or status.get("running") or status.get("resource_id") != resource
            or manifest.get("source_table_id") != owner or manifest.get("resource_id") != resource):
        raise LlmWikiActionError(409, "editorial_preview_unavailable")
    checkpoint = record(llm_wiki_storage.load_checkpoint(published, "reduced-plan"))
    state = record(llm_wiki_storage.load_checkpoint(str(status.get("job_id") or ""), "semantic-state"))
    if int(str(status.get("pending_passages") or 0)) != len(record(state.get("pending_audits"))):
        raise LlmWikiActionError(409, "editorial_preview_unavailable")
    snapshots = {str(data["snapshot_id"]): llm_wiki_storage.load_source_snapshot(owner, resource, str(data["snapshot_id"]))
                 for data in records(manifest.get("origins")) if data.get("snapshot_id")}
    try:
        result = editorial_preview(manifest, checkpoint, state, snapshots)
    except (ValueError, KeyError, TypeError) as exc:
        raise LlmWikiActionError(409, "editorial_preview_unavailable") from exc
    if manifest != llm_wiki_storage.load_manifest(owner, resource) or status.get("job_id") != (
        llm_wiki_storage.get_job_status(resource, owner).get("job_id")
    ):
        raise LlmWikiActionError(409, "editorial_preview_unavailable")
    return result
