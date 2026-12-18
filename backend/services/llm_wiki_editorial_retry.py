"""Continue only the optional editorial comparisons from a published checkpoint."""
from __future__ import annotations

import asyncio
from collections import Counter
import logging
from hashlib import sha256
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, HTTPException

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.cross_fragment_units import editorial_selection, offer, review_decisions, signature
from backend.domains.llm_wiki.field_catalogs import catalog_value
from backend.domains.llm_wiki.review_synthesis import _validate_final, editorial_heading
from backend.domains.vault.schemas.pages import PagePatchRequest
from backend.services import llm_wiki_config, llm_wiki_storage, reading_budget
from backend.services.field_resolver import get_meta_value
from backend.services.plugin_fields import role_property
from backend.services.workspace_service import WorkspaceContext
from backend.utils.open_values import iterable_values

logger = logging.getLogger(__name__)
_RUNNING: dict[tuple[str, str, str], asyncio.Task[None]] = {}
_STATUS_SLOT = 'editorial-retry-result'


def _publication(resource: str, table: str) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    from backend.services.llm_wiki_actions import LlmWikiActionError

    manifest = llm_wiki_storage.load_manifest(table, resource)
    job = str(manifest.get('last_job_id') or '')
    if not job or manifest.get('source_table_id') != table or manifest.get('resource_id') != resource:
        return '', {}, []
    state = record(llm_wiki_storage.load_checkpoint(job, 'semantic-state'))
    resume = record(state.get('editorial_retry_manifest'))
    if resume.get('version') != 1:
        return '', {}, []
    plan = record(llm_wiki_storage.load_checkpoint(job, 'reduced-plan'))
    notes = records(record(plan.get('plan')).get('notes'))
    keys = [str(n.get('managed_key') or '') for n in notes]
    hashes = [str(d.get('content_hash') or '') for d in records(manifest.get('origins'))]
    if (not keys or any(not key for key in keys) or len(set(keys)) != len(keys)
            or set(keys) != set(iterable_values(manifest.get('managed_keys') or ()))
            or not hashes or not all(hashes) or sorted(hashes) != sorted(str(h) for h in iterable_values(plan.get('origin_hashes') or ()))):
        raise LlmWikiActionError(409, 'editorial_retry_source_changed')
    return job, resume, notes


def _pairs(resume: dict[str, Any], notes: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Bind the saved comparisons to the exact published texts and citations."""
    candidates = [n for n in notes if n.get('editorial_selection') == 'review'
                  and n.get('review_status') in ('validated', 'joint_validated', None)
                  and not n.get('review_placeholder') and not n.get('source_limitations') and n.get('citations')]
    counts = Counter(signature(n) for n in candidates)
    eligible = {signature(n): n for n in candidates if counts[signature(n)] == 1}
    used: set[str] = set()
    result = []
    raw_groups = resume.get('groups')
    if not isinstance(raw_groups, list):
        return []
    for raw in raw_groups:
        pair = records(raw)
        if len(pair) != 2 or not pair[0].get('_document_editorial'):
            continue
        keys = [signature(n) for n in pair]
        if keys[0] == keys[1] or used.intersection(keys) or any(k not in eligible for k in keys):
            continue
        live = [eligible[k] for k in keys]
        if not live[0].get('origin_id') or live[0]['origin_id'] != live[1].get('origin_id'):
            continue
        result.append([{**draft, **note} for draft, note in zip(pair, live, strict=True)])
        used.update(keys)
    return result


def _key(pair: list[dict[str, Any]]) -> str:
    return fingerprint(['editorial-retry-v1', pair])


def _decision(pair: list[dict[str, Any]], answer: dict[str, Any], language: str,
              dimensions: list[dict[str, object]]) -> list[dict[str, Any]]:
    choices = records(answer.get('editorial_choices'))
    if len(choices) != 1 or choices[0].get('pair') != 1 or choices[0].get('disposition') not in {
        'independent', 'support', 'redundant',
    }:
        raise ValueError('The comparison must return one decision, supported by its saved evidence')
    review = review_decisions([pair], answer, language, standalone=True, flag_declined=True)
    selected = editorial_selection(pair, review, dimensions)
    if choices[0]['disposition'] != 'independent' and not any(n.get('editorial_selection') == 'support' for n in selected):
        raise ValueError('The proposed support relation did not preserve the saved evidence')
    return selected


def _checked_answer(pair: list[dict[str, Any]], title: str, resume: dict[str, Any],
                    context: WorkspaceContext, job: str, table: str, resource: str) -> list[dict[str, Any]]:
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services.agent_execution import operation_session, prepare_snapshot
    from backend.services.llm_wiki_reading_runtime import prepare_review_runtime
    from backend.services.llm_wiki_actions import LlmWikiActionError

    payload = offer(editorial_heading(), [pair], questions=True)
    schema = payload['output_schema']
    language = str(resume.get('language') or '')
    dimensions: list[dict[str, object]] = records(resume.get('dimensions'))

    def validate(answer: dict[str, object]) -> None:
        _validate_final(answer, schema)
        _decision(pair, answer, language, dimensions)

    key = 'editorial-answer-' + _key(pair)
    previous = record(llm_wiki_storage.load_checkpoint(job, key))
    if previous.get('key') == key and isinstance(previous.get('answer'), dict):
        answer = record(previous['answer'])
        validate(answer)
        return _decision(pair, answer, language, dimensions)
    budget = str(llm_wiki_storage.get_job_status(job).get('budget_id') or '')
    if not budget or not reading_budget.book_status(budget, context.vault_path, table, resource):
        raise LlmWikiActionError(409, 'reading_budget_missing')
    snapshot = prepare_snapshot(SKILL_ID)
    from backend.services.agent_execution_scope import revalidate_scope
    revalidate_scope(snapshot.scope)
    runtime = prepare_review_runtime(context.vault_path, snapshot)
    if runtime.identity != resume.get('runtime'):
        raise LlmWikiActionError(409, 'editorial_retry_profile_changed')
    if not _unchanged_publication(job, table, resource):
        raise LlmWikiActionError(409, 'editorial_retry_source_changed')
    request = encoded({**payload, 'phase': 'source-synthesis', 'resource': title, 'language': language})
    import json

    with operation_session(runtime.snapshot), reading_budget.session(budget):
        raw, _ = runtime.generate_structured(request, validate, 90)
    answer = record(json.loads(raw))
    validate(answer)
    llm_wiki_storage.save_checkpoint(job, key, {'key': key, 'answer': answer})
    return _decision(pair, answer, language, dimensions)


def _unchanged_publication(job: str, table: str, resource: str) -> bool:
    return (not llm_wiki_storage.is_running(table, resource)
            and llm_wiki_storage.load_manifest(table, resource).get('last_job_id') == job)


def _page_ids(brain: str, table: str, resource: str, wanted: set[str]) -> dict[str, str]:
    from backend.api import vault_routes as vr
    from backend.domains.llm_wiki.brain_fields import fonts_ids

    schema = {k: v for k, v in (vr._table_by_id(brain) or {}).items() if isinstance(k, str)}  # noqa: SLF001
    matched: list[tuple[str, str]] = []
    for row in vr._get_pages_for_table(brain):  # noqa: SLF001
        if resource not in fonts_ids(row.metadata, schema):
            continue
        meta = llm_wiki_storage.index_page_metadata(row)
        key = str(meta.get('llm_wiki_key') or '')
        if (key in wanted and meta.get('llm_wiki_managed') and not meta.get('llm_wiki_stale')
                and meta.get('llm_wiki_resource_id') == resource and meta.get('llm_wiki_source_table_id') == table):
            matched.append((key, row.id))
    counts = Counter(k for k, _ in matched)
    return {k: ident for k, ident in matched if counts[k] == 1}


def _page_state(page: str, brain: str, table: str, resource: str, note: dict[str, Any]) -> tuple[str, Any, Any] | None:
    from backend.api import vault_routes as vr

    path, raw, body, _, etag = vr._find_and_read_patch_page(page, None, False)  # noqa: SLF001
    if not path or raw is None or body is None or not etag:
        return None
    meta = llm_wiki_storage.merge_page_metadata(raw, page)
    key = str(note['managed_key'])
    if (meta.get('table_id') != brain or meta.get('llm_wiki_key') != key or meta.get('llm_wiki_stale')
            or meta.get('llm_wiki_resource_id') != resource or meta.get('llm_wiki_source_table_id') != table
            or meta.get('llm_wiki_review_status') == 'pending'):
        return None
    _, start, rest = body.partition(f'<!-- gnosi:llm-wiki:start note:{key} -->')
    managed, end, _ = rest.partition(f'<!-- gnosi:llm-wiki:end note:{key} -->')
    if (not start or not end or sha256(managed.strip().encode()).hexdigest() != meta.get('llm_wiki_editorial_body_sha')
            or meta.get('title') != note['title']):
        return None
    return etag, meta, record(meta.get('llm_wiki_editorial_baseline'))


async def _patch_editorial_page(ident: str, etag: str, metadata: dict[str, Any], context: WorkspaceContext,
                                identity: tuple[str, str, str, str]) -> None:
    from dataclasses import replace
    from backend.domains.vault.pages.patch_service import patch_page
    from backend.domains.vault.pages.preview_routes import _PATCH_PAGE_DEPENDENCIES, _prepare_patch_metadata_from_stored
    from backend.domains.llm_wiki.editorial_subitems import EDITORIAL_PARENT
    from backend.services.agent_execution_scope import current_scope, revalidate_scope_async

    await revalidate_scope_async(current_scope())

    def prepare(current: dict[object, object], path: Path, previous: dict[object, object]
                ) -> tuple[dict[object, object], dict[object, object] | None]:
        brain, source, resource, key = identity
        owner = llm_wiki_storage.merge_page_metadata(previous, ident)
        if (owner.get("table_id") != brain or owner.get("llm_wiki_source_table_id") != source
                or owner.get("llm_wiki_resource_id") != resource or owner.get("llm_wiki_key") != key
                or not owner.get("llm_wiki_managed") or owner.get("llm_wiki_stale")):
            raise HTTPException(status_code=409, detail="editorial_retry_note_changed")
        result, table = _prepare_patch_metadata_from_stored(current, path, previous)
        for key in (EDITORIAL_PARENT, "llm_wiki_editorial_baseline"):
            if key in metadata:
                result[key] = metadata[key]
        return result, table

    # Generated editorial metadata is not a user-authored record mutation.
    # Preserve the normal revision/caches, but do not run user automations or
    # calendar sync as an incidental result of a retry.
    dependencies = replace(_PATCH_PAGE_DEPENDENCIES,
                           prepare_metadata_from_stored=prepare,
                           process_updates=lambda page, old, updated: updated,
                           sync_calendar=lambda meta, tasks: None,
                           editorial_mutation=None)
    tasks = BackgroundTasks()
    await patch_page(ident, PagePatchRequest(expected_etag=etag, metadata=metadata),
                     tasks, context.user_id, dependencies)
    await tasks()


async def _apply(context: WorkspaceContext, job: str, notes: list[dict[str, Any]], brain: str,
                 table: str, resource: str, ids: dict[str, str]) -> bool:
    from backend.api import vault_routes as vr

    schema = await asyncio.to_thread(vr._table_by_id, brain) or {}  # noqa: SLF001
    state = role_property(schema, 'llm-wiki', 'editorial_selection')
    relation = role_property(schema, 'llm-wiki', 'editorial_primary')
    if not state or not relation:
        return False
    status_id, relation_id = str(state['id']), str(relation['id'])
    planned = []
    for note in notes:
        ident = ids.get(str(note['managed_key']))
        if not ident:
            return False
        page = await asyncio.to_thread(_page_state, ident, brain, table, resource, note)
        if page is None:
            return False
        etag, meta, baseline = page
        now = get_meta_value(meta, schema, status_id)
        now_relation = get_meta_value(meta, schema, relation_id)
        target = ids.get(str(note.get('editorial_primary_key') or ''))
        next_status, next_relation = catalog_value(state, str(note['editorial_selection'])), [target] if target else []
        same = now == next_status and now_relation == next_relation
        if not same and (now != catalog_value(state, 'review') or now != baseline.get('editorial_selection')
                         or now_relation != baseline.get('editorial_primary')):
            return False  # A human decision takes precedence.
        from backend.domains.llm_wiki.editorial_subitems import EDITORIAL_PARENT, project_parent

        native: dict[object, object] = {}
        project_parent(native, meta, target or "", ident)
        projected = {str(k): v for k, v in native.items() if meta.get(k) != v}
        if same and not projected:
            continue  # Resume a previously applied half without charging again.
        if EDITORIAL_PARENT in projected and not target and not meta.get("parent_id"):
            projected.pop(EDITORIAL_PARENT, None)
        planned.append((ident, etag, {status_id: next_status, relation_id: next_relation, **projected,
                                     "llm_wiki_editorial_baseline": {
                                         "editorial_selection": next_status, "editorial_primary": next_relation,
                                     }}, str(note["managed_key"])))
    for ident, etag, metadata, key in planned:
        if not await asyncio.to_thread(_unchanged_publication, job, table, resource):
            return False
        try:
            await _patch_editorial_page(ident, etag, metadata, context, (brain, table, resource, key))
        except HTTPException as exc:
            if exc.status_code in {404, 409, 503}:
                return False
            raise
    return True


def _summary(resource: str, table: str) -> tuple[str, dict[str, Any], list[list[dict[str, Any]]], dict[str, Any]]:
    job, manifest, notes = _publication(resource, table)
    if not job:
        return '', {}, [], {}
    state = record(llm_wiki_storage.load_checkpoint(job, _STATUS_SLOT))
    done = {str(k) for k in iterable_values(state.get('done') or ())}
    pending = [pair for pair in _pairs(manifest, notes) if _key(pair) not in done]
    return job, manifest, pending, state


def status(resource: str, table: str, context: WorkspaceContext) -> dict[str, object]:
    job, _, pending, state = _summary(resource, table)
    running = (str(context.vault_path), table, resource) in _RUNNING
    return {'running': running, 'remaining': len(pending), 'error': None if running else state.get('error'),
            'available': bool(job and pending), 'completed': sum(1 for _ in iterable_values(state.get('done') or ()))}


async def start(resource: str, table: str, context: WorkspaceContext) -> dict[str, object]:
    from backend.services.llm_wiki_actions import LlmWikiActionError

    key = (str(context.vault_path), table, resource)
    job, manifest, pending, prior = await asyncio.to_thread(_summary, resource, table)
    if key in _RUNNING:
        return await asyncio.to_thread(status, resource, table, context)
    if not job or not pending or not await asyncio.to_thread(_unchanged_publication, job, table, resource):
        raise LlmWikiActionError(409, 'editorial_retry_unavailable')
    if key in _RUNNING:
        return await asyncio.to_thread(status, resource, table, context)

    async def work() -> None:
        done = {str(k) for k in iterable_values(prior.get('done') or ())}
        error = None
        try:
            config = await asyncio.to_thread(llm_wiki_config.load_config)
            brain = str(config.get('brain_table_id') or '')
            wanted = {str(n['managed_key']) for pair in pending for n in pair}
            ids = await asyncio.to_thread(_page_ids, brain, table, resource, wanted)
            for pair in pending:
                if not await asyncio.to_thread(_unchanged_publication, job, table, resource):
                    error = 'editorial_retry_source_changed'
                    break
                # Check once before resorting to a new provider call. The same
                # evidence and metadata are checked again before each write.
                before = [await asyncio.to_thread(_page_state, ids[str(n['managed_key'])], brain, table, resource, n)
                          for n in pair if str(n['managed_key']) in ids]
                if len(before) != 2 or any(not page for page in before):
                    error = 'editorial_retry_note_changed'
                    break
                from backend.api import vault_routes as vr
                schema = await asyncio.to_thread(vr._table_by_id, brain) or {}  # noqa: SLF001
                state = role_property(schema, 'llm-wiki', 'editorial_selection')
                relation = role_property(schema, 'llm-wiki', 'editorial_primary')
                saved = record(llm_wiki_storage.load_checkpoint(job, 'editorial-answer-' + _key(pair)))
                if not saved and (not state or not relation or any(
                    get_meta_value(meta, schema, str(state['id'])) != catalog_value(state, 'review')
                    or baseline.get('editorial_selection') != catalog_value(state, 'review')
                    or get_meta_value(meta, schema, str(relation['id'])) != baseline.get('editorial_primary')
                    for _, meta, baseline in (page for page in before if page is not None)
                )):
                    error = 'editorial_retry_note_changed'
                    break
                notes = await asyncio.to_thread(_checked_answer, pair, str(manifest.get('title') or pair[0].get('origin_label') or resource),
                                               manifest, context, job, table, resource)
                if not await _apply(context, job, notes, brain, table, resource, ids):
                    error = 'editorial_retry_note_changed'
                    break
                from backend.services.llm_wiki_index_jobs import refresh_published_resource

                changed = [ids[str(n["managed_key"])] for n in pair]
                await asyncio.to_thread(refresh_published_resource, brain, config, table, resource,
                                        {"index_changed_ids": changed})
                done.add(_key(pair))
                llm_wiki_storage.save_checkpoint(job, _STATUS_SLOT, {'done': sorted(done)})
        except Exception as exc:
            from backend.services.llm_wiki_actions import LlmWikiActionError
            logger.warning('Editorial retry stopped (%s)', type(exc).__name__)
            error = (str(exc.detail) if isinstance(exc, LlmWikiActionError)
                     else str(exc) if isinstance(exc, reading_budget.ReadingBudgetError) else 'editorial_retry_failed')
        finally:
            try:
                llm_wiki_storage.save_checkpoint(job, _STATUS_SLOT, {'done': sorted(done), 'error': error})
            finally:
                _RUNNING.pop(key, None)

    _RUNNING[key] = asyncio.create_task(work())
    return {'running': True, 'remaining': len(pending), 'available': True,
            'error': None, 'completed': sum(1 for _ in iterable_values(prior.get('done') or ()))}
