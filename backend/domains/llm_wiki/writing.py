"""Typed, deterministic persistence for generated LLM Wiki reading notes."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
import re
from typing import NotRequired, Protocol, TypedDict

from backend.domains.llm_wiki.brain_fields import role_value
from backend.domains.llm_wiki.field_catalogs import catalog_value
from backend.domains.llm_wiki.idea_classification import (
    RETIRED_ROLES,
    assignment_ids,
    classification_property,
    legacy_classification,
    processing_owned,
    properties,
    provenance,
)
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.records import is_record
from backend.domains.vault.registry.state import RegistryData
from backend.domains.vault.tables.catalogs.roles import ROLE_STATUS, find_role_prop
from backend.domains.vault.tables.catalogs.seeds import STATUS_DRAFT
from backend.services.field_resolver import get_meta_value
from backend.services.plugin_fields import bindings
from backend.services.table_system_dates import stamp_system_dates
from backend.utils.open_values import integer_value, iterable_values


class SavePage(Protocol):
    def __call__(
        self,
        path: Path,
        metadata: PageMetadata,
        body: str,
        /,
    ) -> object: ...


class NoteTypeValue(Protocol):
    def __call__(
        self,
        kind: str,
        config: dict[str, object],
        prop: RegistryData | None = None,
    ) -> object: ...


@dataclass(frozen=True)
class WritingDependencies:
    """Late-bound facade and Vault collaborators for one write operation."""

    get_pages_for_table: Callable[[str], Iterable[object]]
    get_unique_filepath: Callable[[Path, str, str], Path]
    resolve_table_folder: Callable[[PageMetadata], Path | None]
    table_by_id: Callable[[str], RegistryData | None]
    parse_frontmatter: Callable[[str, Path], tuple[PageMetadata, str]]
    register_page_in_index: Callable[[Path], object]
    save_page_md: SavePage
    load_config: Callable[[], dict[str, object]]
    note_type_value: NoteTypeValue
    page_metadata: Callable[[object], PageMetadata]
    merge_page_metadata: Callable[[PageMetadata, str], PageMetadata]
    prepare_managed_markdown: Callable[[PageMetadata], PageMetadata]
    base_note_metadata: Callable[[dict[str, object], str, str, int | None], PageMetadata]
    fonts_ids: Callable[[PageMetadata], list[str]]
    page_path: Callable[[object], Path | None]
    apply_dimensions: Callable[
        [PageMetadata, dict[str, object], dict[str, RegistryData]],
        None,
    ]
    effective_dimensions: Callable[[object, object], dict[str, object]]
    render_citations: Callable[[object, str, str, str], str]
    replace_note_block: Callable[[str, str, str], str]
    today: Callable[[], str]
    uuid_factory: Callable[[], str]
    generated_note_type: str
    managed_markdown_write: Callable[[Path, PageMetadata], AbstractContextManager[PageMetadata]] | None = None
    check_write: Callable[[], None] | None = None

    def write_managed_page(self, path: Path, metadata: PageMetadata, body: str | Callable[[], str]) -> None:
        if self.check_write is not None:
            self.check_write()
        guard = self.managed_markdown_write
        prepared = guard(path, metadata) if guard else nullcontext(self.prepare_managed_markdown(metadata))
        with prepared as portable:
            self.save_page_md(path, portable, body() if callable(body) else body)
        self.register_page_in_index(path)


@dataclass
class _ExistingNotes:
    by_key: dict[str, object]
    legacy_by_position: dict[int, list[object]]
    managed_for_resource: list[object]


@dataclass(frozen=True)
class _WriteContext:
    source_page_id: str
    source_title: str
    source_table_id: str
    brain_table_id: str
    brain_dir: Path
    config: dict[str, object]
    source_dimensions: dict[str, object]
    assignment_ids: list[str]
    assignment_modes: dict[str, str]
    explicit_assignments: bool
    props_by_id: dict[str, RegistryData]
    role_names: dict[str, str]
    relation_name: str
    existing: _ExistingNotes
    dependencies: WritingDependencies
    editorial_ancestry: dict[str, str]


class AppliedNotes(TypedDict):
    created: list[str]
    created_ids: list[str]
    updated: list[str]
    index_changed_ids: NotRequired[list[str]]
    index_resource_ids: NotRequired[list[str]]
    index_prior_groups: NotRequired[dict[str, list[str]]]
    pending_review_titles: NotRequired[list[str]]


def apply_plan(
    plan: dict[str, object],
    source_page_id: str,
    source_title: str,
    brain_table_id: str,
    *,
    source_table_id: str = "",
    source_config: dict[str, object] | None = None,
    config: dict[str, object] | None = None,
    source_dimensions: dict[str, object] | None = None,
    dependencies: WritingDependencies,
    on_progress: Callable[[int], None] | None = None,
    check_write: Callable[[], None] | None = None,
) -> AppliedNotes:
    """Apply validated reading notes idempotently using stable managed keys."""
    if check_write is not None:
        check_write()
        dependencies = replace(dependencies, check_write=check_write)
    resolved_config = config or dependencies.load_config()
    resolved_source_config = source_config or {}
    resolved_source_dimensions = source_dimensions or {}
    brain_table = dependencies.table_by_id(brain_table_id) or {}
    props_by_id = _properties_by_id(brain_table)
    role_names = _role_names(resolved_config, props_by_id)
    relation_name = _relation_name(
        resolved_config,
        resolved_source_config,
        props_by_id,
    )
    brain_dir = dependencies.resolve_table_folder({"table_id": brain_table_id})
    if not brain_dir:
        raise RuntimeError("Could not resolve the Brain table folder")
    brain_dir.mkdir(parents=True, exist_ok=True)
    existing = _collect_existing_notes(
        brain_table_id,
        source_page_id,
        dependencies,
    )
    context = _WriteContext(
        source_page_id=source_page_id,
        source_title=source_title,
        source_table_id=source_table_id,
        brain_table_id=brain_table_id,
        brain_dir=brain_dir,
        config=resolved_config,
        source_dimensions=resolved_source_dimensions,
        explicit_assignments="assignment_field_ids" in resolved_source_config,
        assignment_ids=assignment_ids(resolved_config, resolved_source_config, brain_table),
        assignment_modes={str(key): str(_mapping(value).get("mode") or "ai")
                          for key, value in _mapping(resolved_source_config.get("dimension_mappings")).items()},
        props_by_id=props_by_id,
        role_names=role_names,
        relation_name=relation_name,
        existing=existing,
        dependencies=dependencies,
        editorial_ancestry={},
    )
    created: list[str] = []
    created_ids: list[str] = []
    updated: list[str] = []
    updated_ids: list[str] = []
    prior_groups: dict[str, set[str]] = {
        str(field_id): set()
        for field_id in iterable_values(resolved_config.get("index_field_ids") or [])
        if str(field_id) in props_by_id
    }
    resource_ids: set[str] = set()
    from backend.domains.llm_wiki.index_rendering import dimension_keys
    for page in [*existing.managed_for_resource, *(page for candidates in existing.legacy_by_position.values() for page in candidates)]:
        meta = dependencies.page_metadata(page)
        identifier = _index_page_id(page, meta)
        if not identifier or meta.get("llm_wiki_role") or meta.get("llm_wiki_stale"):
            continue
        resource_ids.add(identifier)
        for field_id, keys in prior_groups.items():
            keys.update(dimension_keys(meta, props_by_id[field_id]))
    active_keys: set[str] = set()
    pending_review_titles: list[str] = []
    raw_notes = plan.get("notes")
    notes = raw_notes if isinstance(raw_notes, list) else []
    notes = [dict(note) for note in notes if isinstance(note, dict)]
    if plan.get("reviewed") is True:
        notes = [note if note.get("review_status") == "pending" else {**note, "review_status": "validated"}
                 for note in notes]
    _bind_note_sections(plan, notes, context)
    _bind_editorial_pages(notes, context, retain_inactive=plan.get("published_with_warnings") is True)
    progress = 75
    for position, note in enumerate(notes, 1):
        outcome = _apply_note(note, context, active_keys)
        if outcome is not None:
            action, title, identifier = outcome
            if note.get("review_status") == "pending":
                pending_review_titles.append(title)
            if action == "updated":
                updated.append(title)
                if identifier:
                    updated_ids.append(identifier)
            else:
                created.append(title)
                created_ids.append(identifier)
        next_progress = min(89, 75 + 15 * position // len(notes))
        if on_progress is not None and next_progress > progress:
            on_progress(next_progress)
            progress = next_progress
    if plan.get("published_with_warnings") is not True:
        updated_ids.extend(_mark_stale_notes(context, active_keys))
    result: AppliedNotes = {
        "created": created,
        "created_ids": created_ids,
        "updated": updated,
        "index_changed_ids": sorted(set(created_ids + updated_ids)),
        "index_resource_ids": sorted(resource_ids | set(created_ids) | set(updated_ids)),
        "index_prior_groups": {key: sorted(values) for key, values in prior_groups.items() if values},
    }
    if plan.get("published_with_warnings") is True or pending_review_titles:
        result["pending_review_titles"] = pending_review_titles
    return result


def _bind_note_sections(
    plan: dict[str, object], notes: list[dict[str, object]], context: _WriteContext,
) -> None:
    section_prop = next((prop for prop in context.props_by_id.values()
                         if _mapping(prop.get("config")).get("source_sections")), None)
    if section_prop is not None:
        from backend.domains.llm_wiki.source_sections import persist_sections
        raw_structure = plan.get("source_structure")
        structure = [row for row in raw_structure if isinstance(row, dict)] if isinstance(raw_structure, list) else []
        sections = persist_sections([*structure, *notes], section_prop, context.brain_table_id, context.source_table_id,
                                    context.source_page_id, context.source_title, context.dependencies)
        for note in notes:
            ids = sections.get(str(note.get("managed_key") or ""), [])
            note["source_section_id"] = ids[-1] if ids else ""
            note["source_section_ancestor_ids"] = ids[:-1]


def _bind_editorial_pages(notes: list[dict[str, object]], context: _WriteContext, *,
                          retain_inactive: bool = False) -> None:
    if not context.role_names.get("editorial_selection"):
        return
    ids: dict[str, str] = {}
    for note in notes:
        key = str(note.get("managed_key") or "")
        if not key or note.get("editorial_selection") not in {"principal", "support", "review"}:
            continue
        page = _existing_page(note, key, context.existing)
        identifier = _index_page_id(page, context.dependencies.page_metadata(page)) if page is not None else ""
        note["_editorial_page_id"] = identifier or context.dependencies.uuid_factory()
        if note["editorial_selection"] in {"principal", "review"} and note.get("review_placeholder") is not True:
            ids[key] = str(note["_editorial_page_id"])
    active_existing = {
        id(page)
        for note in notes
        if note.get("managed_key") and (note.get("title") or note.get("review_placeholder"))
        for page in (_existing_page(note, str(note["managed_key"]), context.existing),)
        if page is not None
    }
    for page in context.existing.managed_for_resource:
        if not retain_inactive and id(page) not in active_existing:
            continue  # This publication will retire the old canonical page.
        meta = context.dependencies.page_metadata(page)
        if (meta.get("llm_wiki_source_table_id") == context.source_table_id
                and not meta.get("llm_wiki_stale") and meta.get("llm_wiki_managed")):
            identifier = _index_page_id(page, meta)
            if identifier:
                context.editorial_ancestry[identifier] = str(meta.get("parent_id") or "")
    for identifier in ids.values():
        context.editorial_ancestry.setdefault(identifier, "")
    for note in notes:
        target = ids.get(str(note.get("editorial_primary_key") or ""), "")
        if note.get("editorial_selection") == "support" and (not target or target == note.get("_editorial_page_id")):
            note["editorial_selection"] = "review"
        if note.get("editorial_selection") == "support":
            note["_editorial_target_id"] = target


def _write_editorial_fields(metadata: PageMetadata, note: dict[str, object], context: _WriteContext) -> None:
    state = str(note.get("editorial_selection") or "")
    prop = next((p for p in context.props_by_id.values()
                 if bindings(p).get("llm-wiki") == "editorial_selection" and p.get("type") == "select"), None)
    if not prop or state not in {"principal", "support", "review"}:
        return
    name = str(prop["name"])
    metadata[name] = catalog_value(prop, state)
    baseline: dict[str, object] = {"editorial_selection": metadata[name]}
    relation = context.role_names.get("editorial_primary")
    if relation:
        target = str(note.get("_editorial_target_id") or "")
        metadata[relation] = [target] if target else []
        baseline["editorial_primary"] = metadata[relation]
    metadata["llm_wiki_editorial_baseline"] = baseline


def _apply_note(
    note: dict[str, object],
    context: _WriteContext,
    active_keys: set[str],
) -> tuple[str, str, str] | None:
    placeholder = note.get("review_placeholder") is True
    title = str(note.get("title") or "").strip()
    if placeholder:
        title = f"{_pending_excerpt_text(note)[0]} · {note.get('position') or title}"
    managed_key = str(note.get("managed_key") or "").strip()
    if not title or not managed_key:
        return None
    active_keys.add(managed_key)
    idea = classification_property({"properties": list(context.props_by_id.values())}, context.config)
    if idea and str(idea["id"]) not in _mapping(note.get("dimensions")) and str(idea["id"]) not in context.source_dimensions:
        legacy = legacy_classification(note, idea)
        if legacy is None and not placeholder:
            raise ValueError("Missing idea classification; complete the saved reading plan before writing")
        note["dimensions"] = {**_mapping(note.get("dimensions")), str(idea["id"]): legacy}
    metadata = _build_note_metadata(note, title, managed_key, context)
    page_name = context.role_names.get("page")
    context.dependencies.apply_dimensions(
        metadata,
        {
            **dict.fromkeys(context.assignment_ids),
            **context.dependencies.effective_dimensions(
                note.get("dimensions"),
                context.source_dimensions,
            ),
        },
        {key: prop for key, prop in context.props_by_id.items()
         if not processing_owned(prop) and prop.get("name") != page_name
         and bindings(prop).get("llm-wiki") not in {"editorial_selection", "editorial_primary"}},
    )
    if idea and not placeholder:
        metadata["llm_wiki_idea_classification"] = provenance(
            str(idea["id"]), metadata.get(str(idea["name"])),
            str(note.get("classification_reason") or "Explicit configured or legacy classification"),
            method=context.assignment_modes.get(str(idea["id"]), "ai"))
    # Structural provenance is application-owned, including when an old field
    # assignment attempts to override it.
    section_prop = next((prop for prop in context.props_by_id.values()
                         if _mapping(prop.get("config")).get("source_sections")), None)
    if section_prop:
        field = str(section_prop.get("name") or "")
        identifier = str(note.get("source_section_id") or "")
        metadata[field] = [identifier] if identifier else []
        metadata["llm_wiki_section_field"] = field
        metadata["llm_wiki_section_id"] = identifier
        metadata["llm_wiki_section_ancestor_ids"] = note.get("source_section_ancestor_ids", [])
    _write_editorial_fields(metadata, note, context)
    citations = context.dependencies.render_citations(
        note.get("citations"),
        context.source_title,
        context.source_page_id,
        context.source_table_id,
    )
    body_text = _pending_excerpt_text(note)[1] if placeholder else str(note.get("body_md") or "").strip()
    managed_body = (_pending_review_notice(note) + body_text + citations).strip()
    if note.get("editorial_selection") and metadata.get("llm_wiki_editorial_baseline"):
        from hashlib import sha256
        metadata["llm_wiki_editorial_body_sha"] = sha256(managed_body.encode()).hexdigest()
    page = _existing_page(note, managed_key, context.existing)
    if (page is not None and note.get("review_status") == "pending"
            and context.dependencies.page_metadata(page).get("llm_wiki_review_status") in {"validated", "joint_validated"}):
        # A later explicit partial publication cannot replace a known verified
        # managed note with its earlier draft.
        return None
    if page is not None and _update_existing_page(
        page,
        metadata,
        managed_key,
        managed_body,
        context.dependencies,
        editorial_ancestry=context.editorial_ancestry,
    ):
        return "updated", title, _index_page_id(page, context.dependencies.page_metadata(page))
    identifier = str(note.get("_editorial_page_id") or "") or context.dependencies.uuid_factory()
    metadata["id"] = identifier
    _project_editorial_parent(metadata, {}, context.dependencies, context.editorial_ancestry)
    table: RegistryData = {"properties": list(context.props_by_id.values())}
    status = find_role_prop(table, ROLE_STATUS)
    if status and status.get("name"):
        metadata[str(status["name"])] = STATUS_DRAFT
    stamp_system_dates(metadata, table, is_create=True)
    path = context.dependencies.get_unique_filepath(context.brain_dir, title, ".md")
    context.dependencies.write_managed_page(
        path,
        metadata,
        lambda: context.dependencies.replace_note_block("", managed_key, managed_body),
    )
    return "created", title, identifier


_PENDING_REVIEW_TEXT = {
    "ca": ("Pendent de revisió", "La revisió conjunta no s’ha completat per a aquesta nota.",
           "S’han retirat les cites que no s’han pogut verificar."),
    "es": ("Pendiente de revisión", "La revisión conjunta no se ha completado para esta nota.",
           "Se han retirado las citas que no se han podido verificar."),
    "fr": ("En attente de révision", "La révision d’ensemble de cette note n’est pas terminée.",
           "Les citations non vérifiables ont été retirées."),
    "en": ("Review pending", "The joint review of this note is not complete.",
           "Citations that could not be verified have been removed."),
}


def _pending_language(note: dict[str, object]) -> str:
    language = str(note.get("review_language") or "").casefold().strip()
    lang = {"català": "ca", "catalan": "ca", "español": "es", "castellano": "es", "spanish": "es",
            "français": "fr", "french": "fr", "english": "en"}.get(language, language.split("-", 1)[0])
    return lang if lang in _PENDING_REVIEW_TEXT else "en"


def _pending_review_labels(note: dict[str, object]) -> tuple[str, str, str]:
    return _PENDING_REVIEW_TEXT[_pending_language(note)]


def _pending_excerpt_text(note: dict[str, object]) -> tuple[str, str]:
    return {
        "ca": ("Fragment de la font", "L’esborrany necessita correccions. Consulta el fragment original verificat."),
        "es": ("Fragmento de la fuente", "El borrador necesita correcciones. Consulta el fragmento original verificado."),
        "fr": ("Extrait de la source", "Le brouillon doit être corrigé. Consultez l’extrait original vérifié."),
        "en": ("Source excerpt", "The draft needs corrections. See the verified original excerpt."),
    }[_pending_language(note)]


def _pending_review_reason(note: dict[str, object]) -> str:
    _, generic, removed = _pending_review_labels(note)
    if note.get("review_stage") == "editorial":
        from backend.domains.llm_wiki.editorial_pending import reason
        generic = reason(note, _pending_language(note))
    if note.get("review_stage") == "independent":
        generic = {
            _PENDING_REVIEW_TEXT["ca"][1]: "La revisió independent no s’ha completat per a aquesta nota.",
            _PENDING_REVIEW_TEXT["es"][1]: "La revisión independiente no se ha completado para esta nota.",
            _PENDING_REVIEW_TEXT["fr"][1]: "La révision indépendante de cette note n’est pas terminée.",
            _PENDING_REVIEW_TEXT["en"][1]: "The independent review of this note is not complete.",
        }[generic]
    detail = re.sub(r"^(?:note|nota)[_ ]\d+\s*:\s*", "", " ".join(str(note.get("review_reason") or "").split()),
                    flags=re.IGNORECASE)[:400]
    withheld = _pending_excerpt_text(note)[1] if note.get("review_placeholder") else ""
    return " ".join(text for text in (generic, detail, removed if note.get("review_citations_removed") else "", withheld) if text)


def _pending_review_notice(note: dict[str, object]) -> str:
    if note.get("review_status") != "pending":
        return ""
    label, _, _ = _pending_review_labels(note)
    reason = re.sub(r"([\\`*_{}\[\]<>|~])", r"\\\1", _pending_review_reason({**note, "review_placeholder": False}))
    return f"> **{label}.** {reason}\n\n"


def editorial_warnings(notes: list[dict[str, object]], language: str) -> list[str]:
    """Keep the original title searchable even when a previous verified page is protected."""
    from backend.domains.llm_wiki.editorial_pending import pending
    result = []
    for note in notes:
        if pending(note):
            note.setdefault("review_language", language)
            result.append(f"{_pending_review_labels(note)[0]} · {note['title']} — {_pending_review_reason(note)}")
    return result


def _build_note_metadata(
    note: dict[str, object],
    title: str,
    managed_key: str,
    context: _WriteContext,
) -> PageMetadata:
    position = integer_value(note.get("position") or 0)
    metadata = context.dependencies.base_note_metadata(
        note,
        context.source_title,
        context.source_page_id,
        position,
    )
    metadata.update(
        {
            "title": title,
            "table_id": context.brain_table_id,
            "note_type": context.dependencies.generated_note_type,
            "llm_wiki_managed": True,
            "llm_wiki_key": managed_key,
            "llm_wiki_source_table_id": context.source_table_id,
            "llm_wiki_resource_id": context.source_page_id,
            "llm_wiki_resource_title": context.source_title,
            "llm_wiki_origin_id": note.get("origin_id"),
            "llm_wiki_origin_order": note.get("origin_order"),
            "llm_wiki_origin_label": note.get("origin_label"),
            "llm_wiki_segment_id": note.get("source_segment_id"),
            "llm_wiki_stale": False,
            context.relation_name: [f"[[{context.source_title}|{context.source_page_id}]]"],
        }
    )
    if note.get("review_status") in {"pending", "validated", "joint_validated"}:
        metadata["llm_wiki_review_status"] = note["review_status"]
    if note.get("review_status") == "pending":
        metadata["llm_wiki_review_reason"] = _pending_review_reason(note)
    _replace_role_metadata(metadata, note, position, context)
    tags_id = str(_mapping(context.config.get("brain_roles")).get("tags") or "")
    if context.explicit_assignments and tags_id not in context.assignment_ids:
        metadata.pop("Tags", None)
        metadata.pop(context.role_names.get("tags", "Tags"), None)
    return metadata


def _replace_role_metadata(
    metadata: PageMetadata,
    note: dict[str, object],
    position: int,
    context: _WriteContext,
) -> None:
    for fallback_name, role in (
        ("Tipus", "idea_type"),
        ("Posició", "position"),
        ("Tags", "tags"),
    ):
        if context.role_names.get(role) and context.role_names[role] != fallback_name:
            metadata.pop(fallback_name, None)
    note_type_name = context.role_names.get("note_type")
    if note_type_name:
        role_id = str(_mapping(context.config.get("brain_roles")).get("note_type") or "")
        metadata[note_type_name] = context.dependencies.note_type_value(
            "reading",
            context.config,
            context.props_by_id.get(role_id),
        )
    _apply_role_values(metadata, note, position, context)


def _apply_role_values(
    metadata: PageMetadata,
    note: dict[str, object],
    position: int,
    context: _WriteContext,
) -> None:
    if context.role_names.get("position"):
        metadata[context.role_names["position"]] = position
    page_name = context.role_names.get("page")
    pdf_page = note.get("source_pdf_page")
    if page_name and page_name != context.role_names.get("position") and type(pdf_page) is int and pdf_page > 0:
        metadata[page_name] = pdf_page
    tags_name = context.role_names.get("tags")
    tags_id = str(_mapping(context.config.get("brain_roles")).get("tags") or "")
    if tags_name and tags_id in iterable_values(context.config.get("index_field_ids") or []):
        # Only validated dimensions or explicit source/fixed mappings may fill
        # configured Tags. The legacy free-form list must not bypass an abstention.
        metadata[tags_name] = []
    elif tags_name and note.get("tags"):
        metadata[tags_name] = list(
            dict.fromkeys(str(tag) for tag in iterable_values(note["tags"]) if tag)
        )


def _collect_existing_notes(
    brain_table_id: str,
    source_page_id: str,
    dependencies: WritingDependencies,
) -> _ExistingNotes:
    existing = _ExistingNotes({}, {}, [])
    for page in dependencies.get_pages_for_table(brain_table_id) or []:
        metadata = dependencies.page_metadata(page)
        if str(metadata.get("llm_wiki_resource_id") or "") == source_page_id:
            existing.managed_for_resource.append(page)
            key = str(metadata.get("llm_wiki_key") or "")
            path = dependencies.page_path(page)
            previous = existing.by_key.get(key)
            if key and path and path.is_file() and (previous is None or
                    _managed_candidate_priority(page, dependencies) < _managed_candidate_priority(previous, dependencies)):
                existing.by_key[key] = page
        elif (
            source_page_id in dependencies.fonts_ids(metadata)
            and str(metadata.get("note_type") or "").casefold() == "lectura"
        ):
            try:
                position = integer_value(
                    role_value(
                        metadata,
                        dependencies.table_by_id(brain_table_id) or {},
                        dependencies.load_config(),
                        "position",
                    )
                    or 0
                )
            except (TypeError, ValueError):
                continue
            existing.legacy_by_position.setdefault(position, []).append(page)
    return existing


def _managed_candidate_priority(page: object, dependencies: WritingDependencies) -> tuple[bool, str]:
    metadata = dependencies.page_metadata(page)
    return bool(metadata.get("llm_wiki_stale")), str(dependencies.page_path(page))


def _existing_page(
    note: dict[str, object],
    managed_key: str,
    existing: _ExistingNotes,
) -> object:
    page = existing.by_key.get(managed_key)
    if page is not None:
        return page
    position = integer_value(note.get("position") or 0)
    candidates = existing.legacy_by_position.get(position, [])
    if len(candidates) == 1:
        existing.legacy_by_position[position] = []
        return candidates[0]
    return None


def _update_existing_page(
    page: object,
    metadata: PageMetadata,
    managed_key: str,
    managed_body: str,
    dependencies: WritingDependencies,
    *,
    editorial_ancestry: dict[str, str] | None = None,
) -> bool:
    path = dependencies.page_path(page)
    if not path or not path.exists():
        return False
    old_metadata, old_body = dependencies.parse_frontmatter(
        path.read_text(encoding="utf-8"),
        path,
    )
    old_metadata = dependencies.merge_page_metadata(
        old_metadata,
        str(getattr(page, "id", "") or old_metadata.get("id") or ""),
    )
    _preserve_user_fields(old_metadata, metadata, dependencies)
    _project_editorial_parent(metadata, old_metadata, dependencies, editorial_ancestry or {})
    for field in ("llm_wiki_review_status", "llm_wiki_review_reason"):
        if field not in metadata:
            old_metadata.pop(field, None)
    old_metadata.update(metadata)
    _stamp_existing_dates(old_metadata, path, dependencies)
    dependencies.write_managed_page(
        path,
        old_metadata,
        lambda: dependencies.replace_note_block(old_body, managed_key, managed_body),
    )
    return True


def _project_editorial_parent(incoming: PageMetadata, old: PageMetadata, dependencies: WritingDependencies,
                              ancestry: dict[str, str]) -> None:
    if not is_record(incoming.get("llm_wiki_editorial_baseline")):
        return
    from backend.domains.llm_wiki.editorial_subitems import project_parent, single_target
    from backend.services.plugin_fields import role_property

    table = dependencies.table_by_id(str(incoming.get("table_id") or old.get("table_id") or "")) or {}
    state = role_property(table, "llm-wiki", "editorial_selection")
    related = role_property(table, "llm-wiki", "editorial_primary")
    if not state or not related:
        return
    combined = {**old, **incoming}
    outcome = get_meta_value(combined, table, str(state["id"]))
    target = single_target(get_meta_value(combined, table, str(related["id"]))) if outcome == catalog_value(state, "support") else ""
    child = str(combined.get("id") or "")
    seen = {child}
    cursor = target
    while cursor:
        if cursor in seen or cursor not in ancestry:
            target = ""
            break
        seen.add(cursor)
        cursor = ancestry[cursor]
    project_parent(incoming, old, target, child)
    if child and "parent_id" in incoming:
        ancestry[child] = str(incoming["parent_id"] or "")


def _preserve_user_fields(old: PageMetadata, incoming: PageMetadata, dependencies: WritingDependencies) -> None:
    table = dependencies.table_by_id(str(incoming.get("table_id") or old.get("table_id") or "")) or {}
    for prop in properties(table):
        name = str(prop.get("name") or "")
        if processing_owned(prop):
            for key in (name, str(prop.get("id") or ""), *iterable_values(prop.get("aliases") or [])):
                incoming.pop(key, None)
                if str(bindings(prop).get("llm-wiki") or "") in RETIRED_ROLES:
                    old.pop(key, None)
    baseline = old.get("llm_wiki_editorial_baseline")
    next_baseline = incoming.get("llm_wiki_editorial_baseline")
    if is_record(next_baseline):
        preserved = {str(role): value for role, value in next_baseline.items()}
        for prop in properties(table):
            role = str(bindings(prop).get("llm-wiki") or "")
            if role not in preserved:
                continue
            current = get_meta_value(old, table, str(prop.get("id") or ""))
            before = baseline.get(role) if is_record(baseline) else None
            if (is_record(baseline) and current != before) or (not is_record(baseline) and current not in (None, "", [])):
                incoming.pop(str(prop.get("name") or ""), None)
                preserved[role] = before
            else:
                # The record API may have already migrated a value to the stable ID.
                # Remove old aliases so a generated value wins only when unmodified.
                for ref in (str(prop.get("id") or ""), *iterable_values(prop.get("aliases") or [])):
                    if isinstance(ref, str) and ref != prop.get("name"):
                        old.pop(ref, None)
        incoming["llm_wiki_editorial_baseline"] = preserved
    idea = classification_property(table, dependencies.load_config())
    if not idea:
        return
    name = str(idea.get("name") or "")
    current = get_meta_value(old, table, str(idea.get("id") or ""))
    baseline = old.get("llm_wiki_idea_classification")
    manually_set = (is_record(baseline) and current != baseline.get("value")) or (
        not is_record(baseline) and current not in (None, "", catalog_value(idea, "concepte")))
    if manually_set:
        incoming[name] = current
        incoming.pop("llm_wiki_idea_classification", None)


def _stamp_existing_dates(
    metadata: PageMetadata,
    path: Path,
    dependencies: WritingDependencies,
) -> None:
    table = dependencies.table_by_id(str(metadata.get("table_id") or ""))
    stat = path.stat()
    created = getattr(stat, "st_birthtime", 0) or stat.st_ctime
    stamp_system_dates(
        metadata,
        table,
        is_create=False,
        created_fallback=datetime.fromtimestamp(created, timezone.utc).isoformat(),
    )


def _index_page_id(page: object, metadata: PageMetadata) -> str:
    return str((page.get("id") if is_record(page) else getattr(page, "id", None)) or metadata.get("id") or "")


def _mark_stale_notes(context: _WriteContext, active_keys: set[str]) -> list[str]:
    stale_ids: list[str] = []
    for page in context.existing.managed_for_resource:
        metadata = context.dependencies.page_metadata(page)
        key = str(metadata.get("llm_wiki_key") or "")
        canonical_active = key in active_keys and page is context.existing.by_key.get(key)
        if not key or canonical_active or metadata.get("llm_wiki_stale"):
            continue
        path = context.dependencies.page_path(page)
        if not path or not path.exists():
            continue
        old_metadata, old_body = context.dependencies.parse_frontmatter(
            path.read_text(encoding="utf-8"),
            path,
        )
        old_metadata = context.dependencies.merge_page_metadata(
            old_metadata,
            str(getattr(page, "id", "") or old_metadata.get("id") or ""),
        )
        old_metadata["llm_wiki_stale"] = True
        _stamp_existing_dates(old_metadata, path, context.dependencies)
        context.dependencies.write_managed_page(path, old_metadata, old_body)
        identifier = _index_page_id(page, old_metadata)
        if identifier:
            stale_ids.append(identifier)
    return stale_ids


def _properties_by_id(table: RegistryData) -> dict[str, RegistryData]:
    raw_properties = table.get("properties") or []
    return {
        str(prop.get("id") or ""): dict(prop)
        for prop in iterable_values(raw_properties)
        if is_record(prop) and prop.get("id")
    }


def _role_names(
    config: dict[str, object],
    props_by_id: dict[str, RegistryData],
) -> dict[str, str]:
    names = {
        str(role): str((props_by_id.get(str(prop_id)) or {}).get("name") or "")
        for role, prop_id in _mapping(config.get("brain_roles")).items()
        if role != "page" or (props_by_id.get(str(prop_id)) or {}).get("type") == "number"
    }
    for prop in props_by_id.values():
        role = bindings(prop).get("llm-wiki")
        if role == "page" and prop.get("type") == "number":
            names[role] = str(prop.get("name") or "")
        elif role and role != "page" and not names.get(role):
            names[role] = str(prop.get("name") or "")
    return names


def _relation_name(
    config: dict[str, object],
    source_config: dict[str, object],
    props_by_id: dict[str, RegistryData],
) -> str:
    relation_prop = props_by_id.get(str(source_config.get("relation_property_id") or ""))
    locale = str(config.get("ui_locale") or "en").split("-", 1)[0].lower()
    fallback = {
        "ca": "Font",
        "en": "Source",
        "es": "Fuente",
        "fr": "Source",
    }.get(locale, "Source")
    return str((relation_prop or {}).get("name") or fallback)


def _mapping(value: object) -> dict[str, object]:
    return dict(value) if isinstance(value, dict) else {}


__all__ = ["WritingDependencies", "apply_plan"]
