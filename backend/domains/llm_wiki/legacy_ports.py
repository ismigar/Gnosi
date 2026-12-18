"""Typed late-bound ports for historical Vault facade collaborators."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol, cast

from backend.domains.vault.pages.foundation_values import PageMetadata


def path_for(key: str) -> Path:
    """Resolve one historical Vault path through its late-bound facade seam."""
    from backend.api import vault_routes

    get_path = cast(Callable[[str], Path], vault_routes.get_p)
    return get_path(key)


def local_data_path() -> Path:
    return path_for("LOCAL_DATA")


def resolve_table_folder(metadata: dict[str, object]) -> Path | None:
    from backend.api import vault_routes

    resolve = cast(
        Callable[[dict[str, object]], Path | None],
        vault_routes._resolve_table_folder_from_metadata,
    )
    return resolve(metadata)


def unique_filepath(directory: Path, title: str, suffix: str) -> Path:
    from backend.api import vault_routes

    resolve = cast(
        Callable[[Path, str, str], Path],
        vault_routes._get_unique_filepath,
    )
    return resolve(directory, title, suffix)


def save_page(path: Path, metadata: PageMetadata, body: str) -> None:
    from backend.api import vault_routes

    save = vault_routes.save_page_md
    save(path, metadata, body)


def register_page(path: Path) -> None:
    from backend.api import vault_routes

    register = cast(Callable[[Path], None], vault_routes.register_page_in_index)
    register(path)


def parse_frontmatter(raw: str, path: Path) -> tuple[PageMetadata, str]:
    from backend.api import vault_routes

    parse = vault_routes.parse_frontmatter
    return parse(raw, path)


def table_pages(table_id: object) -> list[object]:
    from backend.api import vault_routes

    get_pages = cast(Callable[[object], Iterable[object]], vault_routes._get_pages_for_table)
    return list(get_pages(table_id) or [])


def table_by_id(table_id: object) -> dict[str, object] | None:
    from backend.api import vault_routes

    get_table = cast(
        Callable[[object], dict[str, object] | None],
        vault_routes._table_by_id,
    )
    return get_table(table_id)


def id_title_index() -> dict[str, str]:
    from backend.domains.vault.links.runtime import build_id_title_index

    return build_id_title_index()


class _MarkResourceProcessed(Protocol):
    def __call__(
        self, page_id: str, processed_at: str, /, *, source_table_id: str = "", thesis: tuple[str, ...] = (),
    ) -> object: ...


def mark_resource_processed(
    page_id: str, processed_at: str, *, source_table_id: str = "", thesis: tuple[str, ...] = (),
) -> None:
    from backend.api import vault_routes

    mark = cast(_MarkResourceProcessed, vault_routes.mark_resource_processed)
    if thesis:
        mark(page_id, processed_at, source_table_id=source_table_id, thesis=thesis)
    else:
        mark(page_id, processed_at)
