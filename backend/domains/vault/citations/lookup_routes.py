"""Typed Vault domain extracted from the historical route facade."""

import asyncio
import os
import re
import uuid
from collections.abc import Iterable, Mapping
from logging import getLogger as get_logger
from typing import Literal, TypeAlias

import httpx
from fastapi import Body, Depends, File, UploadFile
from pydantic import BaseModel

from backend.api import vault_routes as _vault
from backend.api.vault_routes import router as router
from backend.domains.vault.citations import io_api as citation_io_api
from backend.domains.vault.citations import keys_api as citation_keys_api
from backend.domains.vault.citations import metadata_lookup
from backend.domains.vault.citations import pdf_book_lookup
from backend.domains.vault.citations import pdf_fallback as citation_pdf_fallback
from backend.domains.vault.citations import search as citation_search
from backend.domains.vault.citations import web_capture as citation_web_capture
from backend.domains.vault.citations.authors import MetadataKey
from backend.domains.vault.citations.cover_metadata import add_page_cover, openlibrary_cover
from backend.domains.vault.citations.normalizers.identifiers import find_isbn_in_text
from backend.domains.vault.citations.pdf_document import (
    extract_text_from_pdf as _extract_text_from_pdf,
    pdf_embedded_metadata as _pdf_embedded_metadata,
    title_from_filename as _title_from_filename,
)
from backend.domains.vault.citations.request_contracts import (
    MetadataLookupRequest,
    UrlTranslationRequest,
    ZoteroExtraPromotionRequest,
    request_payload,
)
from backend.domains.vault.pages import metadata_mutations
from backend.domains.vault.schemas.pages import (
    BulkApplyTemplateRequest,
    BulkMetadataUpdateRequest,
    BulkPageMutationResponse,
)
from backend.platform import translation_server as translation_server_transport
from backend.services.workspace_service import require_role

_log = get_logger("backend.api.vault_routes")


ResourceMetadata: TypeAlias = dict[str, object]
MetadataLookupSource: TypeAlias = Literal[
    "crossref",
    "arxiv",
    "pubmed",
    "openlibrary",
    "bne",
    "googlebooks",
    "url",
]


class MetadataLookupResponse(BaseModel):
    """Metadata suggestion returned for one external identifier."""

    source: MetadataLookupSource | None
    identifier: str | None
    suggested: ResourceMetadata
    error: str | None


class UrlTranslationResponse(BaseModel):
    """Zotero web-capture result, including a count only on success."""

    source: Literal["web"]
    identifier: str
    suggested: ResourceMetadata
    count: int | None = None
    error: str | None


class PdfEditionCandidate(BaseModel):
    """One matching catalogue edition the user can select."""

    id: str
    suggested: ResourceMetadata


class PdfRecognitionResponse(BaseModel):
    """Metadata recognized from an uploaded PDF."""

    identifiers: dict[str, str]
    source: MetadataLookupSource | Literal["pdf"] | None
    suggested: ResourceMetadata
    error: str | None
    candidates: list[PdfEditionCandidate] | None = None


class ZoteroExtraPromotionResponse(BaseModel):
    """Summary of promoting one dynamic Zotero extra field."""

    column_created: bool
    column_id: object
    column_name: str
    migrated: int
    migrated_ids: list[str]
    migrated_with_etags: list[ResourceMetadata]
    skipped: list[str]
    conflicts: list[ResourceMetadata]
    errors: list[ResourceMetadata]


def _ensure_recursos_citation_key(
    metadata: dict[MetadataKey, object],
    table: Mapping[str, object] | Mapping[object, object] | None = None,
    *,
    regenerate: bool = False,
) -> dict[MetadataKey, object]:
    """Guarantees that a page in the REFERENCES TABLE carries a `Citation Key`.

    Previously the key was only generated in the metadata lookup; a new entry
    or a normal save from the browser left the resource without a key and,
    therefore, not citable (`recursosPageToCsl`/`_recursos_metadata_to_csl`
    return None). Called from create/save/patch/duplicate, this function
    closes that gap: any persistence path leaves the resource citable.

    Gate EXCLUSIVE to designation: only acts if the page belongs to the
    references table designated in Settings (`get_reference_table_id`), not by
    any name/column heuristic. If the user changes the table in Settings, the
    generation follows the new one.

    Generates only when (1) the references table defines a citation-key column, (2) the cell is empty
    —or `regenerate=True`, e.g. when duplicating so the copy doesn't collide—
    and (3) there is some bibliographic data (Authors/Any/Title), so as not to
    stamp junk keys on completely empty rows. The key is unique against the
    ones already existing in the vault. Mutates and returns `metadata`."""
    ref_id = _vault.get_reference_table_id()
    if not ref_id or _vault.get_table_id(metadata) != ref_id:
        return metadata
    if table is None:
        table = _vault._table_by_id(ref_id)
    ck_name = _vault._citation_key_prop_name(table)
    if not ck_name:
        return metadata
    if not regenerate and str(metadata.get(ck_name) or "").strip():
        return metadata
    authors = _vault._find_structured_authors(metadata) or metadata.get("Authors")
    year, title = (metadata.get("Any"), metadata.get("Title"))
    has_authors = bool(authors) if isinstance(authors, list) else bool(str(authors or "").strip())
    if not (has_authors or str(year or "").strip() or str(title or "").strip()):
        return metadata
    ck = _vault.generate_citation_key(authors, year, title or "", _vault._existing_citation_keys())
    if ck:
        metadata[ck_name] = ck
    return metadata


def _dedupe_citation_key(
    metadata: dict[MetadataKey, object], page_id: str
) -> dict[MetadataKey, object]:
    """Keeps a hand-typed `Citation Key` unique across the references table.

    The key is the CSL-JSON `id`: two records sharing one means citeproc only
    ever sees one of them and the other is silently cited as its sibling (the
    vault accumulated 18 such collisions before the 2026-07 rebuild). Generated
    keys are already unique (`generate_citation_key` checks the index), but the
    grid lets the user TYPE any key into the cell — this closes that last path
    by suffixing `a`/`b`/`c`… on collision, Better-BibTeX-style; the adjusted
    value is visible immediately in the PATCH response. Best-effort: the check
    reads the cite key index, so a sibling created milliseconds ago may not be
    visible yet. Mutates and returns `metadata`."""
    ref_id = _vault.get_reference_table_id()
    if not ref_id or _vault.get_table_id(metadata) != ref_id:
        return metadata
    ck_name = _vault._citation_key_prop_name(_vault._table_by_id(ref_id)) or "Citation Key"
    ck = str(metadata.get(ck_name) or "").strip()
    if not ck:
        return metadata
    try:
        from backend.services.context_vars import get_active_vault_path

        v_path = get_active_vault_path()
        if not v_path:
            return metadata
        idx = _vault._ensure_cite_key_index(str(v_path))
    except Exception:
        return metadata
    holder = idx.get(ck)
    if not holder or str(holder.get("id")) == str(page_id):
        return metadata
    i = 0
    while True:
        cand = f"{ck}{_vault._alpha_suffix(i)}"
        holder = idx.get(cand)
        if not holder or str(holder.get("id")) == str(page_id):
            metadata[ck_name] = cand
            return metadata
        i += 1


def _reference_autoria_prop(
    table: dict[str, object] | None,
) -> Mapping[object, object] | None:
    """Return the author field, excluding editors, translators and other roles."""
    from backend.services.reference_schema import author_property

    properties = (table or {}).get("properties", []) or []
    return author_property(list(properties)) if isinstance(properties, Iterable) else None


def _authors_string_to_autoria(authors: str) -> list[dict[str, str]]:
    """`"Cognom, Nom; …"` (canonical Recursos author string) → structured
    `autoria` list `[{"nom","cognom1","cognom2"}]`.

    Splits authors on ';'. For each author the text before the first comma is
    the family name(s) (first token → `cognom1`, the rest → `cognom2`) and the
    text after the comma is the given name(s) → `nom`. An author without a comma
    is treated as a single family/institution name (`cognom1`)."""
    out: list[dict[str, str]] = []
    for part in str(authors or "").split(";"):
        part = part.strip()
        if not part:
            continue
        if "," in part:
            family, given = part.split(",", 1)
        else:
            family, given = (part, "")
        fam_tokens = family.strip().split()
        author = {
            "nom": given.strip(),
            "cognom1": fam_tokens[0] if fam_tokens else "",
            "cognom2": " ".join(fam_tokens[1:]) if len(fam_tokens) > 1 else "",
        }
        if author["nom"] or author["cognom1"] or author["cognom2"]:
            out.append(author)
    return out


def _fill_autoria_from_authors(
    metadata: dict[str, object], table: dict[str, object] | None
) -> dict[str, object]:
    """Bind creator roles and route imported authors to the designated author field.

    Structured imported names take precedence over the legacy text alias. Other
    creator columns must never be selected merely because their type is autoria.
    Existing values are retained; repeated normalization is idempotent.
    """
    ref_id = _vault.get_reference_table_id()
    if not ref_id or _vault.get_table_id(metadata) != ref_id:
        return metadata
    from backend.services.reference_schema import bind_roles, property_role
    from backend.services.reference_catalog import REFERENCE_CREATOR_ROLES
    from backend.services.reference_names import structured_names, text_names

    properties = (table or {}).get("properties", [])
    registered_names = {
        prop.get("name") for prop in properties
        if isinstance(prop, dict) and isinstance(prop.get("name"), str)
    } if isinstance(properties, list) else set()
    prop = _reference_autoria_prop(table)
    if isinstance(properties, list):
        bind_roles(metadata, properties)
        for candidate in properties:
            if not isinstance(candidate, dict) or candidate.get("type") != "autoria":
                continue
            role = property_role(candidate)
            if role == "author" and candidate is not prop:
                continue
            source = next((key for key, value in REFERENCE_CREATOR_ROLES.items() if value == role), None)
            target = candidate.get("name")
            if source and source not in registered_names and isinstance(target, str) and source != target and metadata.get(target) in (None, "", []) and metadata.get(source):
                metadata[target] = metadata.pop(source)
    if not prop or not isinstance(prop.get("name"), str):
        return metadata
    name = str(prop["name"])
    accept_legacy = name == "Autoria"
    supplied_value = metadata.get(name)
    if isinstance(supplied_value, str):
        metadata[name] = _authors_string_to_autoria(supplied_value)
    if metadata.get(name) in (None, "", []):
        legacy_autoria = metadata.get("Autoría") if accept_legacy or "Autoría" not in registered_names else None
        legacy_authors = metadata.get("Authors") if accept_legacy or "Authors" not in registered_names else None
        parsed = structured_names(legacy_autoria) or structured_names(legacy_authors)
        for legacy_value in (legacy_autoria, legacy_authors):
            if not parsed and isinstance(legacy_value, str):
                parsed = _authors_string_to_autoria(legacy_value)
        if parsed:
            metadata[name] = parsed
    if structured_names(metadata.get(name)):
        # Remove equivalent aliases while preserving distinct declared values.
        canonical_names = text_names(metadata[name])
        for alias in ("Authors", "Autoría"):
            if alias == name or (not accept_legacy and (alias == "Autoría" or alias in registered_names)):
                continue
            legacy_value = metadata.get(alias)
            legacy_names = text_names(
                _authors_string_to_autoria(legacy_value) if isinstance(legacy_value, str) else legacy_value,
            )
            if (
                legacy_value == "; ".join(canonical_names)
                or legacy_names == canonical_names
                or (isinstance(legacy_value, str) and not legacy_value.strip())
            ):
                metadata.pop(alias, None)
    return metadata


def _normalize_pmid(raw: str) -> str | None:
    """Extracts a PMID (1-8 digits) from a string. Strict match to avoid
    confusing it with ISBN/other numbers: the field arrives already labeled as PMID."""
    if not raw:
        return None
    m = re.match("^\\s*(?:pmid:?\\s*)?(\\d{1,8})\\s*$", str(raw), re.IGNORECASE)
    return m.group(1) if m else None


def _pubmed_author_to_canonical(name: str) -> str:
    """`"Murphy SA"` (PubMed format: surname + initials) → `"Murphy, SA"` so
    the parser handles the surname correctly."""
    name = (name or "").strip()
    if not name or "," in name:
        return name
    toks = name.split()
    if len(toks) >= 2 and re.fullmatch("[A-Za-z]{1,4}", toks[-1]):
        return f"{' '.join(toks[:-1])}, {toks[-1]}"
    return name


def _pubmed_to_recursos(doc: dict[str, object]) -> dict[str, object]:
    """Map a PubMed summary to Resources through the L3 normalizer and central mapper."""
    from backend.services.lookup_normalizers import pubmed_to_zotero_item
    from backend.services.zotero_to_recursos_mapper import zotero_item_to_recursos

    return zotero_item_to_recursos(pubmed_to_zotero_item(doc))


@router.post(
    "/lookup-metadata",
    dependencies=[Depends(require_role("editor"))],
    response_model=MetadataLookupResponse,
)
async def lookup_metadata(
    payload: MetadataLookupRequest,
) -> metadata_lookup.LookupResponse:
    """Resolves external metadata for a given identifier.

    Body (accepts all and picks the best; priority DOI > arXiv > PMID > ISBN > URL):
      { doi?: str, isbn?: str, arxiv?: str, pmid?: str, url?: str }

    Response:
      {
        "source": "crossref" | "arxiv" | "pubmed" | "openlibrary" | "bne" | "googlebooks" | "url" | null,
        "identifier": str | null,
        "suggested": { "Title": ..., "Authors": ..., "Any": ..., "Citation Key": ... },
        "error": null | str
      }

    The `suggested` includes a `Citation Key` generated automatically (unique in
    the vault) so the reference is citable from the very first moment. It never
    modifies the Vault: it only suggests; the frontend accepts fields individually.

    """
    dependencies = metadata_lookup.MetadataLookupDependencies(
        normalize_doi=lambda raw: _vault._normalize_doi(raw),
        normalize_arxiv=lambda raw: _vault._normalize_arxiv(raw),
        normalize_pmid=lambda raw: _normalize_pmid(raw),
        normalize_isbn=lambda raw: _vault._normalize_isbn(raw.upper()),
        http_get=lambda url: _vault._http_get(url),
        http_get_public=lambda url: _vault._http_get_public(url),
        google_books_get=_google_books_get,
        crossref_to_metadata=lambda work: _vault._crossref_to_recursos(work),
        arxiv_to_metadata=lambda body: _vault._arxiv_to_recursos(body),
        pubmed_to_metadata=lambda document: _pubmed_to_recursos(document),
        openlibrary_to_metadata=lambda book: _vault._openlibrary_to_recursos(book),
        html_to_metadata=lambda body, url: _vault._html_meta_to_recursos(body, url),
        inject_citation_key=lambda metadata: _vault._inject_citation_key(metadata),
        normalize_item_type=lambda metadata: _vault._normalize_suggested_item_type(metadata),
    )
    return await metadata_lookup.resolve_metadata(request_payload(payload), dependencies)


def _google_books_get(url: str) -> str | None:
    key = os.getenv("GOOGLE_BOOKS_API_KEY", "").strip()
    headers = {"x-goog-api-key": key} if key else {}
    try:
        response = httpx.get(url, headers=headers, timeout=8.0, follow_redirects=False)
        response.raise_for_status()
    except httpx.HTTPError:
        return None
    return response.text


generate_citation_key_endpoint = citation_keys_api.register_route(
    router, lambda: _vault._existing_citation_keys
)


def _identifiers_from_text(text: str) -> dict[str, object]:
    """Find the first DOI, explicitly labelled arXiv ID, and valid ISBN in PDF text."""
    found: dict[str, object] = {}
    doi = _vault._normalize_doi(text or "")
    if doi:
        found["doi"] = doi
    if re.search("arxiv\\s*[:.]", text or "", re.IGNORECASE):
        arx = _vault._normalize_arxiv(text)
        if arx:
            found["arxiv"] = arx
    isbn = find_isbn_in_text(text)
    if isbn:
        found["isbn"] = isbn
    return found


def _pdf_fallback_to_recursos(
    data: bytes, filename: str, ids: dict[str, object] | None = None
) -> dict[str, object]:
    """Minimal Recursos record for a PDF whose external lookup yielded nothing.

    Builds a Zotero `document` item from the PDF's embedded metadata (falling
    back to the filename for the title) and runs it through the same mapper +
    Citation Key pipeline as the identifier lookups, so the reference is
    registrable and citable even without (a resolvable) DOI/ISBN/arXiv/PMID.
    Any identifier that WAS detected in the text (`ids`) is still carried onto
    the record so it is not lost when the online source is unreachable. Returns
    `{}` when not even a title can be derived.
    """
    dependencies = citation_pdf_fallback.PdfFallbackDependencies(
        embedded_metadata=lambda payload: _pdf_embedded_metadata(payload),
        title_from_filename=lambda value: _title_from_filename(value),
        parse_authors=lambda value: _vault._parse_authors_to_csl(value),
        map_zotero_item=lambda item: _zotero_item_to_recursos(item),
        inject_citation_key=lambda metadata: _vault._inject_citation_key(metadata),
    )
    return citation_pdf_fallback.pdf_fallback_metadata(data, filename, ids, dependencies)


def _pdf_edition_suggestion(edition: pdf_book_lookup.PdfBookEdition, fallback: ResourceMetadata) -> ResourceMetadata:
    book = edition.metadata
    suggested = _vault._openlibrary_to_recursos(book)
    for column in ("Autoría", "Authors"):
        if fallback.get(column):
            suggested.setdefault(column, fallback[column])
    for column, key in (("URL", "url"), ("Idioma", "language"), ("Suport", "format")):
        if book.get(key):
            suggested[column] = book[key]
    cover = openlibrary_cover(book)
    if cover:
        suggested["cover"] = cover
    return _vault._normalize_suggested_item_type(_vault._inject_citation_key(suggested))


@router.post(
    "/recognize-pdf",
    dependencies=[Depends(require_role("editor"))],
    response_model=PdfRecognitionResponse,
    response_model_exclude_unset=True,
)
async def recognize_pdf(
    file: UploadFile = File(...),
) -> ResourceMetadata:
    """Detects a PDF's reference, with a metadata fallback for id-less sources.

    Strategy:
      1. Look for DOI, arXiv and ISBN in the first pages. Use the metadata
         lookup, retrying with just the ISBN if a higher-priority lookup fails.
      2. When no identifier was detected, search editions by PDF title and author.
         Return choices if a unique edition cannot be confirmed.
      3. Otherwise build a minimal record
         from the PDF's own document-info (`/Title`, `/Author`, `/CreationDate`)
         or the filename, so a scanned book / paper with no DOI/ISBN/arXiv can
         still be created and cited.

    Returns metadata suggestions and, when needed, edition candidates. The
    suggestions already carry a citation key. Never writes anything to the Vault.
    """
    data = await file.read()
    text = await asyncio.to_thread(_extract_text_from_pdf, data)
    ids = _identifiers_from_text(text) if text.strip() else {}
    if ids:
        result = await lookup_metadata(MetadataLookupRequest.model_validate(ids))
        isbn = ids.get("isbn")
        if isbn and not result["suggested"] and ("doi" in ids or "arxiv" in ids):
            result = await lookup_metadata(MetadataLookupRequest.model_validate({"isbn": isbn}))
        if result.get("suggested"):
            suggested = result["suggested"]
            if isbn and result["source"] == "openlibrary" and not suggested.get("ISBN"):
                suggested = {**suggested, "ISBN": isbn}
            return {
                "identifiers": ids,
                "source": result.get("source"),
                "suggested": suggested,
                "error": result.get("error"),
            }
    fallback = await asyncio.to_thread(_pdf_fallback_to_recursos, data, file.filename or "", ids)
    if fallback:
        response: ResourceMetadata = {
            "identifiers": ids,
            "source": "pdf",
            "suggested": _vault._normalize_suggested_item_type(fallback),
            "error": None,
        }
        if not ids:
            search = await asyncio.to_thread(
                pdf_book_lookup.search_pdf_book_editions,
                str(fallback.get("Title") or ""),
                str(fallback.get("Authors") or ""),
                _vault._http_get,
            )
            match = search.clear_match()
            if match:
                response.update(source="openlibrary", suggested=_pdf_edition_suggestion(match, fallback))
            elif search.editions:
                response["candidates"] = [
                    {"id": edition.key, "suggested": _pdf_edition_suggestion(edition, fallback)}
                    for edition in search.editions
                ]
        return response
    return {
        "identifiers": ids,
        "source": None,
        "suggested": {},
        "error": "Could not extract any metadata from the PDF",
    }


def _zotero_creators_to_authors(creators: object) -> str:
    """Map Zotero creators to a `"Surname, Name; …"` Resources string."""
    parts = []
    values = creators or []
    if not isinstance(values, Iterable):
        raise TypeError("Zotero creators must be iterable")
    for c in values:
        if not isinstance(c, dict) or (c.get("creatorType") or "author") != "author":
            continue
        last = (c.get("lastName") or "").strip()
        first = (c.get("firstName") or "").strip()
        name = (c.get("name") or "").strip()
        if last and first:
            parts.append(f"{last}, {first}")
        elif last:
            parts.append(last)
        elif name:
            parts.append(name)
    return "; ".join(parts)


def _zotero_item_to_recursos(item: dict[str, object]) -> dict[str, object]:
    """Zotero item (translation-server output) → Recursos fields.

    Thin wrapper around the central declarative mapper
    (`zotero_to_recursos_mapper.zotero_item_to_recursos`, L3.1). Kept
    as an alias to minimize the diff for callers; in a later cleanup
    the import can be substituted directly.

    """
    from backend.services.zotero_to_recursos_mapper import zotero_item_to_recursos

    return zotero_item_to_recursos(item)


@router.post(
    "/translate-url",
    dependencies=[Depends(require_role("editor"))],
    response_model=UrlTranslationResponse,
    response_model_exclude_unset=True,
)
async def translate_url(
    payload: UrlTranslationRequest = Body(...),
) -> ResourceMetadata:
    """Captures a reference from a URL via Zotero translation-server.

    Body: { url }. Response with the same shape as `/lookup-metadata`:
    { source:'web', identifier, suggested (with Citation Key), count, error }.

    """
    dependencies = citation_web_capture.WebCaptureDependencies(
        server_url=lambda: os.environ.get(
            "TRANSLATION_SERVER_URL", "http://translation-server:1969"
        ),
        post_web=lambda server_url, body, content_type: translation_server_transport.post_web(
            server_url, body, content_type, _log
        ),
        map_zotero_item=lambda item: _zotero_item_to_recursos(item),
        inject_citation_key=lambda metadata: _vault._inject_citation_key(metadata),
        normalize_item_type=lambda metadata: _vault._normalize_suggested_item_type(metadata),
    )
    result = await citation_web_capture.capture_url(request_payload(payload), dependencies)
    suggested = result.get("suggested")
    if isinstance(suggested, dict) and suggested:
        await asyncio.to_thread(
            add_page_cover, suggested, payload.url, lambda url: _vault._http_get_public(url),
        )
    return result


def _build_dedup_indexes(v_str: str) -> dict[str, dict[str, str]]:
    return citation_io_api.build_dedup_indexes(v_str, _vault._REFERENCES_IO_DEPENDENCIES)


import_references = citation_io_api.register_import_route(
    router,
    editor_dependencies=[Depends(require_role("editor"))],
    dependencies=_vault._REFERENCES_IO_DEPENDENCIES,
)


def _collect_table_reference_metas(
    table_id: str, wanted: set[str] | None
) -> list[dict[str, object]]:
    return citation_io_api.collect_table_reference_metas(
        table_id, wanted, _vault._REFERENCES_IO_DEPENDENCIES
    )


def _metadata_mutation_dependencies() -> metadata_mutations.MetadataMutationDependencies:
    return metadata_mutations.MetadataMutationDependencies(
        registry_mutation=lambda: _vault.registry_mutation(),
        load_registry=lambda: _vault.load_registry(),
        save_registry=lambda registry: _vault.save_registry(registry),
        new_id=lambda: str(uuid.uuid4()),
        page_snapshot=lambda: _vault._get_pages_snapshot(),
        find_page=lambda page_id: _vault.find_page_path(page_id),
        parse_frontmatter=lambda content, path: _vault.parse_frontmatter(content, path),
        save_page=lambda path, metadata, body: _vault.save_page_md(path, metadata, body),
        file_etag=lambda path: _vault.file_etag(path),
        refresh_page_index=lambda path, metadata, body: _vault._refresh_page_index_entry(
            path, metadata, body
        ),
        invalidate_citation_index=lambda: _invalidate_cite_key_index(),
        invalidate_page_cache=lambda: _vault._pages_cache_invalidate_all(),
        table_id=lambda metadata: _vault.get_table_id(metadata),
        table_by_id=lambda table_id: _vault._table_by_id(table_id),
        page_write_lock=lambda page_id: _vault._get_page_write_lock(page_id),
    )


@router.post(
    "/promote-zotero-extra",
    dependencies=[Depends(require_role("editor"))],
    response_model=ZoteroExtraPromotionResponse,
)
async def promote_zotero_extra(
    payload: ZoteroExtraPromotionRequest,
) -> ResourceMetadata:
    """Promotes a `Zotero Extras` field to its own registry column.

    Body:
        {
          "table_id": "<uuid>",
          "zotero_field": "patentNumber",
          "column_name": "Patent No.",       # optional; default = zotero_field
          "column_type": "text",              # optional; default = "text"
          "page_ids": ["uuid1", ...],         # optional; without this, all
                                              #   pages in the table with the field
          "expected_etags": {"uuid1": "abc", ...}  # optional (collaboration Path A)
        }

    For each page:
      1. If `expected_etags[pid]` is present, validate against the current etag.
         Mismatch → marked as `conflict`, NOT written.
      2. Moves `Extras[zotero_field]` to `metadata[column_name]`.
      3. Deletes `Extras[zotero_field]`. If Extras ends up empty, deletes
         the whole key.
      4. Rewrites via `save_page_md`.

    """
    return await metadata_mutations.promote_zotero_extra(
        request_payload(payload),
        _metadata_mutation_dependencies(),
    )


@router.post(
    "/bulk-update-metadata",
    dependencies=[Depends(require_role("editor"))],
    response_model=BulkPageMutationResponse,
    response_model_exclude_unset=True,
)
async def bulk_update_metadata(
    payload: BulkMetadataUpdateRequest = Body(...),
) -> ResourceMetadata:
    """Applies the same metadata patch to a collection of pages.

    Body:
        {
          "page_ids": ["uuid1", "uuid2", ...],
          "updates": {"Item Type": "preprint", "Idioma": "en"},
          "remove": ["ObsoleteField"],
          "expected_etags": {"uuid1": "abc", ...}   # optional (collaboration Path A)
        }

    For each page:
      1. If `expected_etags[pid]` is present, validate against the current etag.
         Mismatch → marked as `conflict`, NOT written.
      2. Reads .md, parses frontmatter.
      3. Applies `updates` (None/'' → deleted) and `remove`.
      4. If the patch is identical to the current state → `skip`.
      5. `save_page_md` and returns the new etag to the client.

    Response:
        {
          "updated": N, "updated_ids": [...],
          "updated_with_etags": [{"page_id": "...", "etag": "..."}],
          "skipped": [...],
          "conflicts": [{"page_id": "...", "expected_etag": "...", "current_etag": "..."}],
          "errors": [{"page_id": "...", "error": "..."}]
        }

    A single error does NOT abort the rest. Conflicts are recoverable:
    the client can GET the new version, repeat the logic, and resend
    with the new etag.

    """
    payload_data = payload.payload() if isinstance(payload, BulkMetadataUpdateRequest) else payload
    return await metadata_mutations.bulk_update_metadata(
        payload_data,
        _metadata_mutation_dependencies(),
    )


@router.post(
    "/bulk-apply-template",
    dependencies=[Depends(require_role("editor"))],
    response_model=BulkPageMutationResponse,
)
async def bulk_apply_template(
    payload: BulkApplyTemplateRequest = Body(...),
) -> ResourceMetadata:
    """Apply a table template body and declared properties to selected rows."""
    payload_data = (
        payload.model_dump(exclude_unset=True)
        if isinstance(payload, BulkApplyTemplateRequest)
        else payload
    )
    return await metadata_mutations.bulk_apply_template(
        payload_data, _metadata_mutation_dependencies()
    )


list_csl_styles, upload_csl_style, export_references = (
    citation_io_api.register_catalog_export_routes(
        router,
        upload_dependencies=[Depends(require_role("editor"))],
        export_dependencies=[Depends(require_role("editor"))],
        dependencies=_vault._REFERENCES_IO_DEPENDENCIES,
    )
)
search_citations, resolve_by_citation_key = citation_search.register_routes(
    router, _vault._CITATION_SEARCH_DEPENDENCIES
)


def _fold_accents(s: object) -> str:
    return citation_search.fold_accents(s)


def _format_one_author(a: object) -> str:
    return citation_search.format_one_author(a)


def _cite_author_from_metadata(md: dict[str, object]) -> str | None:
    return citation_search.cite_author_from_metadata(md)


def _cite_year_from_metadata(md: dict[str, object]) -> str | None:
    return citation_search.cite_year_from_metadata(md)


def _cite_search_blob(
    title: object, ck: object, author: object, year: object, md: dict[str, object] | None
) -> str:
    return citation_search.cite_search_blob(title, ck, author, year, md)


def _enrich_cite_entry(entry: dict[str, object]) -> dict[str, object]:
    return citation_search.enrich_cite_entry(entry)


def _ensure_cite_key_index(v_str: str) -> dict[str, ResourceMetadata]:
    return citation_search.ensure_citation_index(
        v_str, _vault.citation_index_state, _vault._CITATION_SEARCH_DEPENDENCIES
    )


def _invalidate_cite_key_index(v_str: str | None = None) -> None:
    citation_search.invalidate_citation_index(_vault.citation_index_state, v_str)


def normalize_aliases(val: object) -> list[str]:
    """Normalize the `aliases` field of the frontmatter into a list of strings.

    Accepts a YAML list (`aliases: [a, b]`), a scalar, or a comma-separated
    string (`aliases: a, b`). Discards non-text values.

    """
    if val is None:
        return []
    if isinstance(val, str):
        parts = [p.strip() for p in val.split(",")]
        return [p for p in parts if p]
    if isinstance(val, (list, tuple)):
        out = []
        for item in val:
            s = str(item).strip()
            if s:
                out.append(s)
        return out
    s = str(val).strip()
    return [s] if s else []
