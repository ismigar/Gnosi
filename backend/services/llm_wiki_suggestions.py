"""Read-only connection proposals for the Brain.

The AI detects connections, support, contradictions, and gaps between reading
notes and existing manual permanent notes. A proposal can be opened or
dismissed; this service never creates or edits a permanent note.

Storage: `<vault>/.gnosi/llm_wiki_suggestions.json` (per-vault, travels with
the vault). The graph reads this canonical queue directly.
"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from backend.config.logger_config import get_logger
from backend.domains.llm_wiki import connection_proposals, legacy_ports
from backend.domains.llm_wiki.editorial_subitems import EDITORIAL_PARENT
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.services.agent_behavior import task_input
from backend.utils.metadata_io import MetadataUnavailable, read_metadata_text
from backend.utils.open_values import iterable_values

logger = get_logger(__name__)

_lock = threading.Lock()
_localization_lock = threading.Lock()

QUEUE_FILENAME = "llm_wiki_suggestions.json"

# Cap on suggestions generated per pass — review must stay reviewable.
MAX_SUGGESTIONS_PER_PASS = 8


# ---------------------------------------------------------------------------
# Queue persistence
# ---------------------------------------------------------------------------


def _queue_path() -> Path:
    return legacy_ports.path_for("GNOSI_CONFIG") / QUEUE_FILENAME


def load_queue() -> List[Dict[str, object]]:
    """Pending suggestions (newest last). Malformed/missing → empty."""
    try:
        data = json.loads(read_metadata_text(_queue_path(), encoding="utf-8"))
        items = data.get("suggestions") if isinstance(data, dict) else None
        return (
            [s for s in items if isinstance(s, dict) and s.get("id")]
            if isinstance(items, list)
            else []
        )
    except MetadataUnavailable:
        raise
    except Exception:  # noqa: BLE001
        return []


def localized_queue(locale: str) -> List[Dict[str, object]]:
    """Return cached display captions in the active UI language."""
    from backend.domains.llm_wiki.suggestion_localization import locale_code, translated_text, translate_batch
    from backend.services.agent_execution import generate_for
    code = locale_code(locale)
    with _localization_lock:
        items = load_queue()
        missing = [item for item in items if translated_text(item, code) is None]
        if missing:
            translations = translate_batch(missing, code, lambda prompt: generate_for("knowledge", prompt, timeout=120)[0])
            originals = {str(item["id"]): (item.get("title"), item.get("why")) for item in missing}
            with _lock:
                # A proposal dismissed while translating must remain dismissed.
                current = load_queue()
                for item in current:
                    identifier = str(item["id"])
                    if identifier in translations and (item.get("title"), item.get("why")) == originals[identifier]:
                        cache = item.get("localizations")
                        item["localizations"] = {**(cache if isinstance(cache, dict) else {}), code: translations[identifier]}
                _save_queue(current)
                items = current
        output = []
        for item in items:
            text = translated_text(item, code)
            if text is None:
                raise ValueError("Proposal changed while translating; retry the display request")
            output.append({**item, **text})
        return output


def _save_queue(items: List[Dict[str, object]]) -> None:
    from backend.utils.safe_io import safe_write_json

    path = _queue_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    safe_write_json(path, {"suggestions": items}, indent=2, ensure_ascii=False)


def _invalidate_graph_cache() -> None:
    """Make queue changes visible on the next graph request."""

    from backend.services.graph_service import GraphService

    GraphService.invalidate_response_cache()


def add_suggestions(new_items: List[Dict[str, object]]) -> int:
    """Appends suggestions to the queue, skipping near-duplicates (same member
    set already pending). Returns how many were added."""
    added = 0
    with _lock:
        items = load_queue()
        pending_keys = {frozenset(iterable_values(s.get("member_ids") or [])) for s in items}
        for s in new_items:
            members = frozenset(iterable_values(s.get("member_ids") or []))
            if not members or members in pending_keys:
                continue
            s.setdefault("id", str(uuid.uuid4()))
            items.append(s)
            pending_keys.add(members)
            added += 1
        if added:
            _save_queue(items)
    if added:
        _invalidate_graph_cache()
    return added


def get_suggestion(suggestion_id: str) -> Optional[Dict[str, object]]:
    """A pending suggestion by id, without removing it (assist endpoints)."""
    return next((s for s in load_queue() if s.get("id") == suggestion_id), None)


def pop_suggestion(suggestion_id: str) -> Optional[Dict[str, object]]:
    """Removes and returns a suggestion by id (accept and reject both end here)."""
    with _lock:
        items = load_queue()
        kept, found = [], None
        for s in items:
            if s.get("id") == suggestion_id and found is None:
                found = s
            else:
                kept.append(s)
        if found is not None:
            _save_queue(kept)
    if found is not None:
        _invalidate_graph_cache()
    return found


def list_graph_edges() -> List[Dict[str, object]]:
    """Return canonical pending proposals as graph-compatible edge objects."""

    edges: List[Dict[str, object]] = []
    for suggestion in load_queue():
        members = [
            str(member) for member in iterable_values(suggestion.get("member_ids") or []) if member
        ]
        if len(members) < 2:
            continue
        source = members[0]
        for target in members[1:]:
            edges.append(
                {
                    "source": source,
                    "target": target,
                    "kind": "suggestion",
                    "reason": str(suggestion.get("question") or suggestion.get("title") or ""),
                    "suggestion_id": str(suggestion.get("id") or ""),
                }
            )
    return edges


# ---------------------------------------------------------------------------
# LLM pass — grounded, read-only connection proposals
# ---------------------------------------------------------------------------


def _suggest_prompt(
    notes: list[connection_proposals.Note], language: str,
    focus: set[str], pending: set[frozenset[str]],
    candidate_pairs: list[list[str]] | None = None,
) -> str:
    ids = {n["id"] for n in notes}
    excluded = sorted(sorted(group) for group in pending if group <= ids)
    payload: dict[str, object] = {
        "notes": notes,
        "language": language,
        "maximum_proposals": MAX_SUGGESTIONS_PER_PASS,
        "focus_ids": sorted(focus & ids),
        "pending_groups": excluded[:3 * MAX_SUGGESTIONS_PER_PASS],
        "evidence_language": "original_note_excerpt_verbatim_do_not_translate",
        "source_constraint": "member_ids must span at least two distinct non-'?' source values unless one member has note_type='permanent'",
    }
    if candidate_pairs:
        payload["candidate_pairs"] = candidate_pairs
    return task_input("knowledge.connections", **payload)


def generate_suggestions(
    brain_table_id: str, language: str | None = None, focus_ids: Optional[List[str]] = None
) -> int:
    """Compare eligible notes across one or more focused batches."""
    try:
        from backend.domains.llm_wiki.suggestion_localization import LANGUAGES, locale_code
        from backend.services import llm_wiki_config
        from backend.services.agent_execution import generate_for

        config = llm_wiki_config.load_config()
        locale = locale_code(str(config.get("ui_locale") or "en"))
        language = language or LANGUAGES[locale]
        locale = next((code for code, name in LANGUAGES.items() if name.casefold() == language.casefold()), locale)
        focus = set(focus_ids or [])
        cached_excerpts, cached_vectors = _cached_index_data(brain_table_id)
        digest = _reading_notes_digest(brain_table_id, config, focus, cached_excerpts)
        pending = {
            frozenset(str(key) for key in members)
            for item in load_queue() if isinstance(members := item.get("member_ids"), list)
        }
        max_batches = 10 if len(focus) >= 20 else (3 if len(focus) >= 2 else 1)
        min_pair_score = 0.85 if cached_vectors else 0.25
        batches = connection_proposals.select_batches(
            digest,
            focus,
            pending=pending,
            vectors=cached_vectors,
            max_batches=max_batches,
            min_pair_score=min_pair_score,
        )
        runnable = [
            (notes, pairs)
            for notes, pairs in batches
            if connection_proposals.has_new_group(notes, focus, pending)
        ]
        if not runnable:
            return 0

        def _run_batch(notes: list[connection_proposals.Note], pairs: list[list[str]]) -> list[dict[str, object]]:
            by_id = {n["id"]: n for n in notes}
            prompt = _suggest_prompt(notes, language, focus, pending, pairs)
            raw, _model = generate_for("knowledge", prompt, timeout=120)
            return _parse_suggestions(raw, set(by_id), by_id, focus=focus, pending=pending)

        collected: list[dict[str, object]] = []
        if len(runnable) == 1:
            collected.extend(_run_batch(*runnable[0]))
        else:
            from concurrent.futures import ThreadPoolExecutor
            from contextvars import copy_context

            workers = min(4, len(runnable))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(copy_context().run, _run_batch, notes, pairs)
                    for notes, pairs in runnable
                ]
                for future in futures:
                    try:
                        collected.extend(future.result())
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("llm_wiki: batch suggestion call failed: %s", exc)

        unique: list[dict[str, object]] = []
        seen_members = set(pending)
        for suggestion in collected:
            members = frozenset(str(m) for m in iterable_values(suggestion["member_ids"]))
            if members in seen_members:
                continue
            seen_members.add(members)
            suggestion["source_locale"] = locale
            unique.append(suggestion)
        if not unique:
            return 0
        proposed = {
            str(member) for suggestion in unique for member in iterable_values(suggestion["member_ids"])
        }
        active = _live_suggestion_members(brain_table_id, config, proposed)
        return add_suggestions([
            item for item in unique
            if all(str(member) in active for member in iterable_values(item["member_ids"]))
        ])
    except MetadataUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_wiki: suggestion pass skipped: %s", exc)
        return 0


def _eligible_note_type(
    meta: PageMetadata, table: dict[str, object], config: dict[str, object],
) -> str:
    from backend.domains.llm_wiki.brain_fields import role_value
    from backend.services import llm_wiki_config

    if (meta.get("is_template") or meta.get("llm_wiki_stale") or meta.get("llm_wiki_role")
            or meta.get("llm_wiki_review_status") == "pending"
            or meta.get("parent_id") or meta.get(EDITORIAL_PARENT)):
        return ""
    return llm_wiki_config.metadata_note_type(meta) or llm_wiki_config.note_type_kind(
        role_value(meta, table, config, "note_type")
    ) or ""


def _page_key(page: object) -> object:
    return page.get("id") if isinstance(page, dict) else getattr(page, "id", None)


def _live_suggestion_members(
    brain_table_id: str, config: dict[str, object], proposed: set[str],
) -> set[str]:
    """Refresh only proposed members' metadata; never reread their note bodies."""
    from backend.services import llm_wiki_storage

    table = legacy_ports.table_by_id(brain_table_id) or {}
    candidates = [
        page for page in legacy_ports.table_pages(brain_table_id)
        if str(_page_key(page) or "").strip() in proposed
    ]
    return {
        str(_page_key(page)).strip()
        for page, meta in zip(candidates, llm_wiki_storage.page_metadata_batch(candidates), strict=True)
        if _eligible_note_type(meta, table, config) in {"lectura", "permanent"}
    }


def _reading_notes_digest(
    brain_table_id: str, config: dict[str, object], focus: set[str],
    cached_excerpts: dict[str, str] | None = None,
) -> list[connection_proposals.Note]:
    """Check metadata before opening potentially cloud-backed note bodies."""
    from backend.services import llm_wiki_storage

    table = legacy_ports.table_by_id(brain_table_id) or {}
    fields = connection_proposals.source_fields(table, config)
    pages = legacy_ports.table_pages(brain_table_id)
    notes: list[connection_proposals.Note] = []
    paths: dict[str, Path] = {}
    for page, meta in zip(pages, llm_wiki_storage.page_metadata_batch(pages), strict=True):
        note_type = _eligible_note_type(meta, table, config)
        if note_type not in {"lectura", "permanent"}:
            continue
        key = _page_key(page)
        identifier = str(key or meta.get("id") or "").strip()
        path = page.get("path") if isinstance(page, dict) else getattr(page, "path", None)
        if not identifier or not path or identifier in paths:
            continue
        title = page.get("title") if isinstance(page, dict) else getattr(page, "title", None)
        paths[identifier] = Path(path)
        entry: connection_proposals.Note = {
            "id": identifier,
            "title": str(title or meta.get("title") or ""),
            "source": connection_proposals.source_id(meta, table, fields),
            "note_type": note_type,
        }
        source_title = str(meta.get("llm_wiki_resource_title") or "").strip()
        if source_title:
            entry["source_title"] = source_title
        notes.append(entry)
    if not connection_proposals.comparable(notes) or (focus and focus.isdisjoint(paths)):
        return []
    excerpts = cached_excerpts if cached_excerpts is not None else _cached_index_data(brain_table_id)[0]
    return _with_excerpts(notes, paths, excerpts)


def _cached_index_data(brain_table_id: str) -> tuple[dict[str, str], dict[str, list[float]]]:
    """Read locally cached note excerpts and vectors without touching cloud placeholders."""
    try:
        from backend.services import llm_wiki_indices

        records = llm_wiki_indices.load_search_cache(brain_table_id)
    except Exception:  # noqa: BLE001
        return {}, {}
    excerpts: dict[str, str] = {}
    vectors: dict[str, list[float]] = {}
    for record in records:
        if not isinstance(record, dict) or not record.get("id"):
            continue
        rid = str(record["id"])
        if record.get("excerpt"):
            excerpts[rid] = str(record["excerpt"])
        vec = record.get("vector")
        if isinstance(vec, list) and vec:
            vectors[rid] = [float(x) for x in vec]
    return excerpts, vectors


def _with_excerpts(
    notes: list[connection_proposals.Note],
    paths: dict[str, Path],
    cached: dict[str, str] | None = None,
) -> list[connection_proposals.Note]:
    result = []
    cache = cached or {}
    for note in notes:
        raw = cache.get(note["id"])
        if raw is None:
            try:
                raw = read_metadata_text(paths[note["id"]], encoding="utf-8")
            except (MetadataUnavailable, OSError, UnicodeError):
                continue
        body = connection_proposals.excerpt(raw)
        if body:
            result.append({**note, "excerpt": body})
    return result


def schedule_post_publication_suggestions(
    brain_table_id: str, focus_ids: list[str],
) -> None:
    """Run a focused connection pass in a daemon thread after publication."""
    cleaned = [str(item).strip() for item in focus_ids if str(item or "").strip()]
    if not brain_table_id or not cleaned:
        return
    from contextvars import copy_context

    ctx = copy_context()

    def _run() -> None:
        try:
            ctx.run(generate_suggestions, brain_table_id, focus_ids=cleaned)
        except Exception as exc:  # noqa: BLE001
            logger.warning("llm_wiki: post-publication suggestion pass skipped: %s", exc)

    threading.Thread(
        target=_run,
        name="llm-wiki-post-publish-suggestions",
        daemon=True,
    ).start()


def _parse_suggestions(
    raw: str, valid_ids: set[str], notes_by_id: dict[str, connection_proposals.Note],
    *, focus: set[str] | None = None, pending: set[frozenset[str]] | None = None,
) -> list[dict[str, object]]:
    """Apply the review cap only to new, grounded proposals in scope."""
    start, end = raw.find("{"), raw.rfind("}")
    try:
        data = json.loads(raw[start : end + 1] if start != -1 and end > start else raw)
    except ValueError:
        logger.warning("llm_wiki: could not parse suggestions JSON")
        return []
    items = data.get("suggestions") if isinstance(data, dict) else None
    out: list[dict[str, object]] = []
    seen = set(pending or ())
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        proposal = connection_proposals.validate(item, notes_by_id)
        if proposal is None:
            continue
        members = frozenset(str(m) for m in iterable_values(proposal["member_ids"]))
        if members in seen or not members <= valid_ids or (focus and not focus & members):
            continue
        seen.add(members)
        out.append(proposal)
        if len(out) >= MAX_SUGGESTIONS_PER_PASS:
            break
    return out


# ---------------------------------------------------------------------------
# Compatibility guard — permanent-note writes are forbidden
# ---------------------------------------------------------------------------


def accept_suggestion(
    suggestion_id: str,
    brain_table_id: str,
    edited_title: Optional[str] = None,
    edited_draft: Optional[str] = None,
) -> Dict[str, object]:
    """Compatibility guard: permanent-note creation is intentionally disabled."""
    raise RuntimeError(
        "LLM Wiki connection proposals are read-only and cannot create permanent notes"
    )
