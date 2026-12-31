"""Static frontend route discovery for legacy and split TypeScript applications."""

from pathlib import Path

import pytest

from pipeline.skills.technical_documentation.scripts.generate import (
    FrontendRoute,
    build_frontend_catalog,
    collect_frontend_routes,
    resolve_frontend_import,
)


APP_ROOT = Path(__file__).resolve().parents[4]


def write_source(root: Path, relative: str, text: str) -> None:
    """Create synthetic source only inside the test-owned fixture directory."""
    path = root / "frontend" / "src" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_frontend_routes_keep_legacy_jsx_and_lazy_source_links(tmp_path: Path) -> None:
    """The original single-file app still catalogs paths, imports and redirects."""
    write_source(tmp_path, "App.jsx", """
import { lazy } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import Home from './pages/Home';
const Reader = lazy(() => import('./pages/Reader'));
export default function App() {
  return <Routes>
    <Route path="/" element={<Home />} />
    <Route path="/reader/:id" element={<Reader />} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>;
}
""")
    write_source(tmp_path, "pages/Home.jsx", "export default function Home() {}")
    write_source(tmp_path, "pages/Reader.jsx", "export default function Reader() {}")

    assert collect_frontend_routes(tmp_path) == [
        FrontendRoute("/", "Home", "frontend/src/pages/Home.jsx"),
        FrontendRoute("/reader/:id", "Reader", "frontend/src/pages/Reader.jsx"),
        FrontendRoute("*", "Navigate", "react-router-dom"),
    ]
    catalog = build_frontend_catalog(tmp_path)
    assert "| `/reader/:id` | `Reader` | [`frontend/src/pages/Reader.jsx`]" in catalog
    assert catalog == build_frontend_catalog(tmp_path)


def test_frontend_routes_follow_split_tsx_module_imports(tmp_path: Path) -> None:
    """A thin App needs no fake JSX facade; each route resolves its own imports."""
    write_source(tmp_path, "app/App.tsx", """
import { ApplicationRoutes, SharedRoutes } from './routes';
export default function App() { return <><ApplicationRoutes /><SharedRoutes /></>; }
""")
    write_source(tmp_path, "app/routes.tsx", """
import { lazy } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import Home from './Home';
import { Dashboard, ComposerPage as Compose } from '../features/social';
import { SharedPage } from '../features/sharing/index';
const Reader = lazy(() =>
  import('../pages/Reader').then((module) => ({ default: module.Reader })),
);
function VaultRouteScope({ children }: { children: React.ReactNode }) { return children; }
function LegacyVaultRedirect() { return <Navigate to="/" replace />; }
export function SharedRoutes() {
  return <Routes><Route path="/s/:token" element={<SharedPage />} /></Routes>;
}
export function ApplicationRoutes() {
  return <Routes>
    <Route path="/" element={<Home />} />
    <Route path="/dashboard" element={<Dashboard />} />
    <Route path="/compose" element={<Compose />} />
    <Route path="/reader/:id" element={<Reader />} />
    <Route path="/:vaultHandle/graph/*" element={<VaultRouteScope><GraphPage /></VaultRouteScope>} />
    <Route path="/vault/*" element={<LegacyVaultRedirect />} />
    <Route
      path="*"
      element={
        <Navigate to="/" replace />
      }
    />
  </Routes>;
}
""")
    for relative in (
        "app/Home.tsx", "features/social/index.ts", "features/sharing/index.ts",
        "pages/Reader.tsx",
    ):
        write_source(tmp_path, relative, "export const fixture = true;")
    expected = [
        FrontendRoute("/s/:token", "SharedPage", "frontend/src/features/sharing/index.ts"),
        FrontendRoute("/", "Home", "frontend/src/app/Home.tsx"),
        FrontendRoute("/dashboard", "Dashboard", "frontend/src/features/social/index.ts"),
        FrontendRoute("/compose", "Compose", "frontend/src/features/social/index.ts"),
        FrontendRoute("/reader/:id", "Reader", "frontend/src/pages/Reader.tsx"),
        FrontendRoute("/:vaultHandle/graph/*", "VaultRouteScope", "frontend/src/app/routes.tsx"),
        FrontendRoute("/vault/*", "LegacyVaultRedirect", "frontend/src/app/routes.tsx"),
        FrontendRoute("*", "Navigate", "react-router-dom"),
    ]

    assert not (tmp_path / "frontend/src/App.jsx").exists()
    assert collect_frontend_routes(tmp_path) == expected
    catalog = build_frontend_catalog(tmp_path)
    route_table = catalog.split("## Application routes\n", 1)[1].split("## Source groups", 1)[0]
    assert route_table.count("\n| `") == len(expected)
    assert "unresolved" not in route_table
    assert catalog == build_frontend_catalog(tmp_path)


def test_frontend_routes_exclude_tests_fixtures_builds_and_non_router_components(
    tmp_path: Path,
) -> None:
    """Scanning production source cannot turn a fixture or icon into a route."""
    source = """
import { Route } from 'react-router-dom';
export const Routes = <Route path="/real" element={<Home />} />;
"""
    write_source(tmp_path, "app/routes.tsx", source)
    for relative in (
        "app/routes.test.tsx", "app/routes.spec.jsx", "app/__tests__/router.tsx",
        "tests/router.tsx", "fixtures/router.tsx", "__fixtures__/router.tsx",
        "dist/router.tsx", "node_modules/router.tsx",
    ):
        write_source(tmp_path, relative, source.replace("/real", "/fixture"))
    write_source(tmp_path, "app/Icon.tsx", source.replace("react-router-dom", "lucide-react"))

    assert collect_frontend_routes(tmp_path) == [FrontendRoute("/real", "Home", "unresolved")]


def test_frontend_routes_resolve_shared_loaders_without_consuming_a_later_lazy_import(tmp_path: Path) -> None:
    """Follow one imported registry and leave nested/dynamic/missing members unresolved."""
    write_source(tmp_path, "app/routes.tsx", """
import { lazy } from 'react';
import { Route } from 'react-router-dom';
import { routeLoaders as loaders } from './preload';
const Dashboard = lazy(loaders.dashboard);
const Reader = lazy(loaders.reader);
const Missing = lazy(loaders.missing);
const Dynamic = lazy(loaders.dynamic);
const Shared = lazy(() => import('../pages/Shared'));
export const routes = <>
  <Route path="/dashboard" element={<Dashboard />} />
  <Route path="/reader" element={<Reader />} />
  <Route path="/missing" element={<Missing />} />
  <Route path="/dynamic" element={<Dynamic />} />
  <Route path="/shared" element={<Shared />} />
</>;
""")
    write_source(tmp_path, "app/preload.ts", """
export const unrelated = { dashboard: () => import('../pages/Wrong') };
export const routeLoaders = {
  dashboard: () => import('../pages/Dashboard'),
  reader: () => import('../pages/Reader').then(module => ({ default: module.Reader, marker: '},' })),
  nested: { missing: () => import('../pages/Wrong') },
  dynamic: () => import(dynamicPath),
};
export const later = { missing: () => import('../pages/Wrong') };
throw new Error('Source inventory must never execute this module');
""")
    for name in ("Dashboard", "Reader", "Shared", "Wrong"):
        write_source(tmp_path, f"pages/{name}.tsx", "export default function Page() {}")
    expected = [
        FrontendRoute("/dashboard", "Dashboard", "frontend/src/pages/Dashboard.tsx"),
        FrontendRoute("/reader", "Reader", "frontend/src/pages/Reader.tsx"),
        FrontendRoute("/missing", "Missing", "unresolved"),
        FrontendRoute("/dynamic", "Dynamic", "unresolved"),
        FrontendRoute("/shared", "Shared", "frontend/src/pages/Shared.tsx"),
    ]
    assert collect_frontend_routes(tmp_path) == expected
    assert collect_frontend_routes(tmp_path) == expected


def test_frontend_routes_fail_if_no_production_routes_remain(tmp_path: Path) -> None:
    """An obsolete discovery strategy must fail instead of publishing an empty table."""
    write_source(tmp_path, "app/App.tsx", "export default function App() { return null; }")

    with pytest.raises(ValueError, match="No literal React Router routes"):
        build_frontend_catalog(tmp_path)


def test_frontend_route_import_resolution_is_deterministic_and_source_only(tmp_path: Path) -> None:
    """Ambiguous suffixes resolve stably, and imports never link local non-source data."""
    for relative in ("app/Page.tsx", "app/Page.jsx"):
        write_source(tmp_path, relative, "export default function Page() {}")
    importer = tmp_path / "frontend/src/app/routes.tsx"

    assert resolve_frontend_import("./Page", tmp_path, importer=importer) == (
        "frontend/src/app/Page.tsx"
    )
    assert resolve_frontend_import("./Page.jsx", tmp_path, importer=importer) == (
        "frontend/src/app/Page.jsx"
    )
    assert resolve_frontend_import("../../../outside", tmp_path, importer=importer) == (
        "../../../outside"
    )


def test_frontend_routes_inventory_preserves_current_application_routes() -> None:
    """Inspect real source without generating outputs or importing the application."""
    routes = collect_frontend_routes(APP_ROOT)
    expected_paths = {
        "/s/:token", "/forms/:token", "/book/:token", "/", "/dashboard", "/:vaultHandle/graph/*",
        "/:vaultHandle/knowledge/document", "/:vaultHandle/knowledge/*",
        "/:vaultHandle/calendar/*", "/:vaultHandle/reader/*", "/:vaultHandle/mail/*",
        "/:vaultHandle/automations/*", "/:vaultHandle/social/compose/*",
        "/:vaultHandle/social/*", "/:vaultHandle/media/*", "/:vaultHandle/contacts/*",
        "/:vaultHandle/planning/*", "/:vaultHandle/resources/*", "/:vaultHandle/websites/*",
        "/:vaultHandle/notebooks/:notebookId", "/:vaultHandle/notebooks/*",
        "/graph", "/vault/*", "/calendar", "/reader", "/mail", "/scheduler",
        "/composer", "/social-dashboard", "/media", "/contacts", "/planning",
        "/literature", "/notebooks/*", "/websites/*", "*",
    }

    assert {route.path for route in routes} == expected_paths
    assert len(routes) == len(expected_paths) == 36
    assert all(route.source != "unresolved" for route in routes)
    assert FrontendRoute(
        "/s/:token", "SharedPage", "frontend/src/features/sharing/SharedPage.tsx"
    ) in routes
    assert FrontendRoute(
        "/forms/:token", "PublicFormPage", "frontend/src/features/forms/FormPage.tsx"
    ) in routes
    assert FrontendRoute(
        "/book/:token", "BookingPage", "frontend/src/features/booking/BookingPage.tsx"
    ) in routes
    assert FrontendRoute(
        "/dashboard", "Dashboard", "frontend/src/features/control-center/Dashboard.tsx"
    ) in routes
    assert FrontendRoute("/vault/*", "LegacyVaultRedirect", "frontend/src/app/routes.tsx") in routes
    assert FrontendRoute(
        "/:vaultHandle/websites/*", "VaultRouteScope", "frontend/src/app/routes.tsx"
    ) in routes
    assert FrontendRoute("/websites/*", "LegacyVaultRedirect", "frontend/src/app/routes.tsx") in routes


def test_deferred_registry_resolves_only_literal_forwarded_members(tmp_path: Path) -> None:
    write_source(tmp_path, "app/routes.tsx", """
import { lazy } from 'react';
import { Route } from 'react-router-dom';
import { entries as loaders } from './preload';
const Index = lazy(loaders.home);
const Missing = lazy(loaders.absent);
const Dynamic = lazy(loaders.computed);
const Outside = lazy(loaders.external);
export const routes = <>
  <Route path="/" element={<Index />} />
  <Route path="/missing" element={<Missing />} />
  <Route path="/computed" element={<Dynamic />} />
  <Route path="/outside" element={<Outside />} />
</>;
""")
    write_source(tmp_path, "app/preload.ts", """
async function registry() { return (await import('./lazy/modules')).pages; }
async function other() { return (await import(externalName)).pages; }
export const entries = {
  home: async () => (await registry()).start(),
  absent: async () => (await registry()).missing(),
  computed: async () => (await registry())[key](),
  external: async () => (await other()).start(),
};
""")
    write_source(tmp_path, "app/lazy/modules.ts", """
export const pages = {
  start: () => import('../../pages/Home'),
  nested: { missing: () => import('../../pages/Home') },
};
throw new Error('Do not run the manifest');
""")
    write_source(tmp_path, "pages/Home.tsx", "export default function Home() {}")
    assert collect_frontend_routes(tmp_path) == [
        FrontendRoute("/", "Index", "frontend/src/pages/Home.tsx"),
        FrontendRoute("/missing", "Missing", "unresolved"),
        FrontendRoute("/computed", "Dynamic", "unresolved"),
        FrontendRoute("/outside", "Outside", "unresolved"),
    ]


@pytest.mark.parametrize("wrapper", [
    "/*\n%s\n*/", "function unused() {\n%s\n}", "const example = `\n%s\n`;",
    "const msg = `${`\n%s\n`}`;", 'const example = "\\\n%s";',
])
def test_deferred_registry_ignores_inactive_declarations(tmp_path: Path, wrapper: str) -> None:
    write_source(tmp_path, "app/routes.tsx", """
import { lazy } from 'react';
import { Route } from 'react-router-dom';
import { entries } from './preload';
const Index = lazy(entries.home);
const Reader = lazy(entries.reader);
export const routes = <>
  <Route path="/" element={<Index />} />
  <Route path="/reader" element={<Reader />} />
</>;
""")
    inactive = wrapper % "async function hidden() { return (await import('./lazy')).pages; }"
    write_source(tmp_path, "app/preload.ts", inactive + """
async function hidden() { return (await import(dynamicPath)).pages; }
async function live() { return (await import('./lazy')).pages; }
export const entries = {
  home: async () => (await hidden()).home(),
  reader: async () => (await live()).reader(),
};
""")
    decoy = wrapper % "export const pages = { home: () => import('./Home'), reader: () => import('./Wrong') };"
    write_source(tmp_path, "app/lazy.ts", decoy + """
export const pages = { home: () => import('./Home'), reader: () => import(dynamicPath) };
""")
    for name in ("Home", "Wrong"):
        write_source(tmp_path, f"app/{name}.tsx", "export default function Page() {}")
    assert [route.source for route in collect_frontend_routes(tmp_path)] == ["unresolved", "unresolved"]


def test_deferred_registry_ignores_named_function_expressions(tmp_path: Path) -> None:
    write_source(tmp_path, "app/routes.tsx", """
import { lazy } from 'react';
import { Route } from 'react-router-dom';
import { entries } from './preload';
const Index = lazy(entries.home);
export const routes = <Route path="/" element={<Index />} />;
""")
    write_source(tmp_path, "app/preload.ts", """
const example =
  async function hidden() { return (await import('./lazy')).pages; };
async function hidden() { return (await import(dynamicPath)).pages; }
export const entries = { home: async () => (await hidden()).home() };
""")
    write_source(tmp_path, "app/lazy.ts", "export const pages = { home: () => import('./Wrong') };")
    write_source(tmp_path, "app/Wrong.tsx", "export default function Wrong() {}")
    assert collect_frontend_routes(tmp_path) == [FrontendRoute("/", "Index", "unresolved")]
