"""Static source catalog responsibility: frontend catalog."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from pipeline.skills.technical_documentation.scripts.catalog_common import (
    SOURCE_SUFFIXES,
    TEST_NAME_RE,
    frontend_files,
    generated_header,
    is_owned_inventory_file,
    markdown_cell,
    read_text,
    relative_posix,
    source_link,
)

FRONTEND_API_RE = re.compile(r"['\"](/api/[A-Za-z0-9_?&=./:{}*+%-]+)['\"]")


ROUTE_RE = re.compile(
    r'<Route\s+path\s*=\s*["\']([^"\']+)["\']\s+element\s*=\s*\{\s*<([A-Za-z_$][\w$]*)'
)


STATIC_IMPORT_RE = re.compile(r"\bimport\s+(?!type\b)([^;]+?)\s+from\s+['\"]([^'\"]+)['\"]")


LAZY_IMPORT_RE = re.compile(
    r"const\s+([A-Za-z_$][\w$]*)\s*=\s*lazy\(\s*(?:async\s+)?\(\s*\)\s*=>\s*"
    r"(?:\{\s*return\s+)?import\(['\"]([^'\"]+)['\"]\)",
)

LAZY_LOADER_RE = re.compile(
    r"const\s+([A-Za-z_$][\w$]*)\s*=\s*lazy\(\s*"
    r"([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)\s*\)",
)
_JS_TOKEN = re.compile(
    r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\[\s\S]|[^\"\\])*\"|'(?:\\[\s\S]|[^'\\])*'|"
    r"[A-Za-z_$][\w$]*|\S",
)
_TEMPLATE_TOKEN = re.compile(r"\\[\s\S]|`|\${")


def _code_tokens(text: str, start: int = 0) -> Iterator[re.Match[str]]:
    """Skip comments and template content, tracking nested interpolation scopes."""
    template = False
    braces: list[int] = []
    pos = start
    while token := (_TEMPLATE_TOKEN if template else _JS_TOKEN).search(text, pos):
        pos = token.end()
        value = token.group()
        if template:
            if value == "`":
                template = False
            elif value == "${":
                braces.append(0)
                template = False
            continue
        if value.startswith(("//", "/*")):
            continue
        if not braces:
            yield token
        if value == "`":
            template = True
        elif braces and value == "{":
            braces[-1] += 1
        elif braces and value == "}":
            if braces[-1]:
                braces[-1] -= 1
            else:
                braces.pop()
                template = True


def _module_declarations(text: str, pattern: re.Pattern[str]) -> Iterator[re.Match[str]]:
    """Only accept declarations at an unambiguous module statement boundary."""
    depth = 0
    boundary = True
    for token in _code_tokens(text):
        if depth == 0 and boundary:
            match = pattern.match(text, token.start())
            if match:
                yield match
        value = token.group()
        if value in {"{", "(", "["}:
            depth += 1
        elif value in {"}", ")", "]"}:
            depth -= 1
        boundary = value in {";", "}"}


def _loader_members(text: str, registry: str) -> dict[str, str]:
    """Read top-level members from a single complete exported object."""
    pattern = re.compile(r"\bexport\s+const\s+" + re.escape(registry) + r"\s*=\s*\{")
    opening = next(_module_declarations(text, pattern), None)
    if opening is None:
        return {}
    imports: dict[str, str] = {}
    depth, start = 1, opening.end()
    for token in _code_tokens(text, start):
        value = token.group()
        if value in {"{", "(", "["}:
            depth += 1
        elif value in {"}", ")", "]"}:
            depth -= 1
        if (value == "," and depth == 1) or depth == 0:
            member = re.fullmatch(
                r"\s*([A-Za-z_$][\w$]*)\s*:\s*(.*?)\s*", text[start:token.start()], re.DOTALL,
            )
            if member:
                imports[member.group(1)] = member.group(2)
            start = token.end()
        if depth == 0:
            return imports
    return {}  # An incomplete object cannot certify its member imports.


@dataclass(frozen=True)
class FrontendRoute:
    """Describe a literal JSX route and its outer element's source."""

    path: str
    component: str
    source: str


def resolve_frontend_import(
    source: str,
    app_root: Path,
    *,
    importer: Path | None = None,
) -> str:
    """Resolve a relative import from its declaring module, without executing it."""
    if not source.startswith("."):
        return source
    source_root = (app_root / "frontend" / "src").resolve()
    base = importer.parent if importer is not None else source_root
    candidate = (base / source).resolve()
    suffixes = (".tsx", ".ts", ".jsx", ".js")
    choices = [candidate, *[candidate.with_suffix(suffix) for suffix in suffixes]]
    choices.extend(candidate / f"index{suffix}" for suffix in suffixes)
    for choice in choices:
        if (
            choice.resolve().is_relative_to(source_root)
            and choice.suffix in SOURCE_SUFFIXES
            and is_owned_inventory_file(choice, root=source_root)
        ):
            return relative_posix(choice, app_root)
    return source


_DIRECT_LOADER = re.compile(r"""\(\s*\)\s*=>\s*import\(['"]([^'"]+)['"]\)""")
_FORWARD_LOADER = re.compile(
    r"async\s*\(\s*\)\s*=>\s*\(\s*await\s+([A-Za-z_$][\w$]*)\(\s*\)\s*\)"
    r"\.([A-Za-z_$][\w$]*)\(\s*\)",
)
_REGISTRY_FACTORY = re.compile(
    r"async\s+function\s+([A-Za-z_$][\w$]*)\(\s*\)\s*\{\s*return\s+"
    r"""\(\s*await\s+import\(['"](\.[^'"]+)['"]\)\s*\)\.([A-Za-z_$][\w$]*)\s*;?\s*\}""",
    re.MULTILINE,
)


def _registry_sources(module: Path, registry: str, app_root: Path) -> dict[str, str]:
    """Follow at most one literal async registry import, without executing JS."""
    text = read_text(module)
    factories = {
        match[1]: (match[2], match[3])
        for match in _module_declarations(text, _REGISTRY_FACTORY)
    }
    manifests: dict[str, tuple[Path, dict[str, str]]] = {}
    sources: dict[str, str] = {}
    for member, expression in _loader_members(text, registry).items():
        importer = module
        forward = _FORWARD_LOADER.fullmatch(expression)
        if forward:
            name, key = forward.groups()
            if name not in factories:
                continue
            if name not in manifests:
                source, export = factories[name]
                resolved = resolve_frontend_import(source, app_root, importer=module)
                if not resolved.startswith("frontend/src/"):
                    continue
                target = app_root / resolved
                manifests[name] = target, _loader_members(read_text(target), export)
            importer, members = manifests[name]
            expression = members.get(key, "")
        direct = _DIRECT_LOADER.match(expression)
        if direct:
            sources[member] = resolve_frontend_import(direct.group(1), app_root, importer=importer)
    return sources


def frontend_imports(text: str, path: Path, app_root: Path) -> dict[str, str]:
    """Resolve default, named/aliased and lazy component imports in one module."""
    imports: dict[str, str] = {}
    named_bindings: dict[str, tuple[str, str]] = {}
    for clause, source in STATIC_IMPORT_RE.findall(text):
        resolved = resolve_frontend_import(source, app_root, importer=path)
        default = re.match(r"([A-Za-z_$][\w$]*)", clause)
        if default:
            imports[default.group(1)] = resolved
        named = re.search(r"\{([^}]+)\}", clause)
        if named:
            for item in named.group(1).split(","):
                binding = re.fullmatch(
                    r"([A-Za-z_$][\w$]*)(?:\s+as\s+([A-Za-z_$][\w$]*))?",
                    item.strip(),
                )
                if binding:
                    local_name = binding.group(2) or binding.group(1)
                    imports[local_name] = resolved
                    named_bindings[local_name] = (resolved, binding.group(1))
    for component, source in LAZY_IMPORT_RE.findall(text):
        imports[component] = resolve_frontend_import(source, app_root, importer=path)
    registries: dict[tuple[str, str], dict[str, str]] = {}
    for component, registry, member in LAZY_LOADER_RE.findall(text):
        imports[component] = "unresolved"
        registry_binding = named_bindings.get(registry)
        if registry_binding is None or not registry_binding[0].startswith("frontend/src/"):
            continue
        declaring_module = app_root / registry_binding[0]
        if registry_binding not in registries:
            registries[registry_binding] = _registry_sources(declaring_module, registry_binding[1], app_root)
        imports[component] = registries[registry_binding].get(member, "unresolved")
    return imports


def collect_frontend_routes(
    app_root: Path,
    *,
    files: list[Path] | None = None,
) -> list[FrontendRoute]:
    """Inspect production JSX/TSX route declarations, including split routers.

    This is a static inventory, not a call graph. Keep the outer element (which
    may be a local scope/guard) and do not infer nested pages as direct mounts.
    """
    source_root = app_root / "frontend" / "src"
    files = frontend_files(source_root, include_tests=False) if files is None else files
    routes: list[FrontendRoute] = []
    for path in sorted(files):
        if {"tests", "__tests__", "fixtures", "__fixtures__"}.intersection(
            path.relative_to(source_root).parts
        ) or TEST_NAME_RE.match(path.name):
            continue
        text = read_text(path)
        declarations = ROUTE_RE.findall(text)
        if not declarations:
            continue
        imports = frontend_imports(text, path, app_root)
        if imports.get("Route") != "react-router-dom":
            continue
        local_components = set(
            re.findall(
                r"\b(?:function|class|const|let|var)\s+([A-Za-z_$][\w$]*)",
                text,
            )
        )
        for route_path, component in declarations:
            source = imports.get(component, "unresolved")
            if component in local_components and component not in imports:
                source = relative_posix(path, app_root)
            routes.append(FrontendRoute(route_path, component, source))
    if not routes:
        raise ValueError("No literal React Router routes found in frontend/src production source")
    return routes


def frontend_exports(text: str) -> list[str]:
    """Return conservative named/default export signals from frontend source."""
    names = set(
        re.findall(
            r"\bexport\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|var)\s+([A-Za-z_$][\w$]*)",
            text,
        )
    )
    default_match = re.search(r"\bexport\s+default\s+([A-Za-z_$][\w$]*)", text)
    if default_match:
        names.add(default_match.group(1))
    return sorted(names)


def build_frontend_catalog(app_root: Path) -> str:
    """Generate frontend routes, modules, exports, and literal API references."""
    source_root = app_root / "frontend" / "src"
    files = frontend_files(source_root, include_tests=False)
    routes = collect_frontend_routes(app_root, files=files)

    lines = generated_header(
        "Frontend catalog",
        "Static catalog of owned React source. Literal API paths are a lower bound because "
        "many calls construct URLs dynamically.",
    )
    lines.extend(
        [
            "## Application routes",
            "",
            "| Browser path | Component | Source |",
            "| --- | --- | --- |",
        ]
    )
    for route in routes:
        source = route.source
        source_display = (
            source_link(source)
            if source != "unresolved" and source.startswith("frontend/")
            else f"`{source}`"
        )
        lines.append(f"| `{route.path}` | `{route.component}` | {source_display} |")

    grouped: dict[str, list[Path]] = defaultdict(list)
    metrics: dict[Path, tuple[int, list[str], list[str]]] = {}
    for path in files:
        relative = path.relative_to(source_root)
        group = relative.parts[0] if len(relative.parts) > 1 else "application root"
        grouped[group].append(path)
        text = read_text(path)
        metrics[path] = (
            len(text.splitlines()),
            frontend_exports(text),
            sorted(set(FRONTEND_API_RE.findall(text))),
        )

    lines.extend(
        [
            "",
            "## Source groups",
            "",
            "| Group | Files | Lines | Literal API references |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for group in sorted(grouped):
        group_lines = sum(metrics[path][0] for path in grouped[group])
        group_apis = sum(len(metrics[path][2]) for path in grouped[group])
        lines.append(f"| `{group}` | {len(grouped[group])} | {group_lines} | {group_apis} |")

    for group in sorted(grouped):
        lines.extend(
            [
                "",
                f"## {group}",
                "",
                "| Source | Lines | Export signals | Literal API paths |",
                "| --- | ---: | --- | --- |",
            ]
        )
        for path in grouped[group]:
            source_lines, exports, api_paths = metrics[path]
            lines.append(
                "| "
                + " | ".join(
                    [
                        source_link(relative_posix(path, app_root)),
                        str(source_lines),
                        markdown_cell(", ".join(f"`{item}`" for item in exports)),
                        markdown_cell(", ".join(f"`{item}`" for item in api_paths)),
                    ]
                )
                + " |"
            )
    lines.append("")
    return "\n".join(lines)
