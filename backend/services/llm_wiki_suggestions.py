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
) -> str:
    ids = {n["id"] for n in notes}
    excluded = sorted(sorted(group) for group in pending if group <= ids)
    return task_input(
        "knowledge.connections", notes=notes, language=language,
        maximum_proposals=MAX_SUGGESTIONS_PER_PASS, focus_ids=sorted(focus & ids),
        pending_groups=excluded[:3 * MAX_SUGGESTIONS_PER_PASS],
    )


def generate_suggestions(
    brain_table_id: str, language: str | None = None, focus_ids: Optional[List[str]] = None
) -> int:
    """Compare eligible notes in a single request, optionally around a focus."""
    try:
        from backend.domains.llm_wiki.suggestion_localization import LANGUAGES, locale_code
        from backend.services import llm_wiki_config
        from backend.services.agent_execution import generate_for

        config = llm_wiki_config.load_config()
        locale = locale_code(str(config.get("ui_locale") or "en"))
        language = language or LANGUAGES[locale]
        locale = next((code for code, name in LANGUAGES.items() if name.casefold() == language.casefold()), locale)
        focus = set(focus_ids or [])
        digest = _reading_notes_digest(brain_table_id, config, focus)
        notes = connection_proposals.select_notes(digest, focus)
        if not notes:
            return 0
        by_id = {n["id"]: n for n in notes}
        pending = {
            frozenset(str(key) for key in members)
            for item in load_queue() if isinstance(members := item.get("member_ids"), list)
        }
        if not connection_proposals.has_new_group(notes, focus, pending):
            return 0
        prompt = _suggest_prompt(notes, language, focus, pending)
        raw, _model = generate_for("knowledge", prompt, timeout=120)
        parsed = _parse_suggestions(raw, set(by_id), by_id, focus=focus, pending=pending)
        for suggestion in parsed:
            suggestion["source_locale"] = locale
        return add_suggestions(parsed)
    except MetadataUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_wiki: suggestion pass skipped: %s", exc)
        return 0


def _reading_notes_digest(
    brain_table_id: str, config: dict[str, object], focus: set[str],
) -> list[connection_proposals.Note]:
    """Check metadata before opening potentially cloud-backed note bodies."""
    from backend.domains.llm_wiki.brain_fields import role_value
    from backend.services import llm_wiki_config, llm_wiki_storage

    table = legacy_ports.table_by_id(brain_table_id) or {}
    fields = connection_proposals.source_fields(table, config)
    pages = legacy_ports.table_pages(brain_table_id)
    notes: list[connection_proposals.Note] = []
    paths: dict[str, Path] = {}
    for page, meta in zip(pages, llm_wiki_storage.page_metadata_batch(pages), strict=True):
        if (meta.get("is_template") or meta.get("llm_wiki_stale") or meta.get("llm_wiki_role")
                or meta.get("llm_wiki_review_status") == "pending"):
            continue
        note_type = llm_wiki_config.metadata_note_type(meta) or llm_wiki_config.note_type_kind(
            role_value(meta, table, config, "note_type")
        )
        if note_type not in {"lectura", "permanent"}:
            continue
        key = page.get("id") if isinstance(page, dict) else getattr(page, "id", None)
        identifier = str(key or meta.get("id") or "").strip()
        path = page.get("path") if isinstance(page, dict) else getattr(page, "path", None)
        if not identifier or not path or identifier in paths:
            continue
        title = page.get("title") if isinstance(page, dict) else getattr(page, "title", None)
        paths[identifier] = Path(path)
        notes.append({
            "id": identifier,
            "title": str(title or meta.get("title") or ""),
            "source": connection_proposals.source_id(meta, table, fields),
            "note_type": note_type,
        })
    if not connection_proposals.comparable(notes) or (focus and focus.isdisjoint(paths)):
        return []
    return _with_excerpts(notes, paths)


def _with_excerpts(
    notes: list[connection_proposals.Note], paths: dict[str, Path],
) -> list[connection_proposals.Note]:
    result = []
    for note in notes:
        try:
            raw = read_metadata_text(paths[note["id"]], encoding="utf-8")
        except MetadataUnavailable:
            raise
        except (OSError, UnicodeError):
            continue
        body = connection_proposals.excerpt(raw)
        if body:
            result.append({**note, "excerpt": body})
    return result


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
