"""Provider → model catalog for the model-comparison activation workflow.

Gives the settings UI real, up-to-date model lists with metadata (cost, context
window, capabilities) so the user picks from dropdowns instead of remembering
provider/model ids by heart (cf. `AIModelComparisonModal.jsx`).

Layered sources, most fresh wins:

1. **Remote**: https://models.dev/api.json — the open-source model database the
   OpenCode harness uses. Fetched at most once per `_CACHE_TTL` and cached on
   disk OUTSIDE the vault/OneDrive (`GNOSI_DATA_DIR/cache`, else
   `~/.cache/gnosi`), so offline runs keep the last snapshot.
2. **Vendored**: `backend/data/model_catalog.json`, committed to the repo and
   regenerated with `python -m backend.scripts.refresh_model_catalog`. Works
   with zero network (fresh installs, self-host Docker without egress).
3. **Live local overlay**: the models actually installed in Ollama
   (`GET /api/tags`), merged over whatever static source won.

The transform (`build_catalog`) and heuristics are PURE so they can be tested
without network (cf. memory `feedback_local_backend_test_verification`).
Costs are USD per **1M tokens** (same unit models.dev uses and the values the
router registry already stored).
"""
from __future__ import annotations

import json
import math
import logging
import re
import threading
import time
from concurrent.futures import Future
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

MODELS_DEV_URL = "https://models.dev/api.json"
# Bump when the compact schema gains fields: caches with an older schema are
# treated as stale so the new fields appear right after a deploy, without
# waiting out the TTL.
CATALOG_SCHEMA = 5  # Older snapshots can omit published output limits.
_CACHE_TTL = 24 * 3600  # refresh the remote snapshot at most once a day
_REMOTE_TIMEOUT = 8     # seconds; UI must never hang on models.dev
_OLLAMA_TIMEOUT = 1.5   # seconds; local daemon answers instantly or not at all

# models.dev provider id → Gnosi provider id (only where they differ)
_MODELS_DEV_ALIASES = {"togetherai": "together", "fireworks-ai": "fireworks"}

# Providers pinned to the top of the catalog (the ones Gnosi historically
# supported); every other models.dev provider follows, sorted by name. Kept as
# a module constant because tests and the vendored-refresh sanity floor use it.
FEATURED_PROVIDERS: List[str] = [
    "groq", "openai", "anthropic", "google", "mistral", "deepseek",
    "openrouter", "xai", "together", "fireworks", "perplexity", "cohere",
    "siliconflow", "ollama", "lmstudio",
]
# Backwards-compatible alias (older code/tests imported CATALOG_PROVIDERS)
CATALOG_PROVIDERS = FEATURED_PROVIDERS

LOCAL_PROVIDER_IDS = {"ollama", "lmstudio", "llama-cpp", "local", "generic"}

# OpenAI-compatible base URLs for providers whose models.dev entry ships a
# dedicated SDK (`npm`) instead of an `api` URL. Lets `factory.get_llm` reach
# them through the generic ChatOpenAI path without new dependencies.
OPENAI_COMPAT_URLS: Dict[str, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "xai": "https://api.x.ai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "deepseek": "https://api.deepseek.com",
    "together": "https://api.together.xyz/v1",
    "fireworks": "https://api.fireworks.ai/inference/v1",
    "perplexity": "https://api.perplexity.ai",
    "cohere": "https://api.cohere.ai/compatibility/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "deepinfra": "https://api.deepinfra.com/v1/openai",
}

_FAST_NAME_RE = re.compile(
    r"instant|flash|mini|nano|lite|haiku|micro|tiny|small", re.IGNORECASE)
_CODE_NAME_RE = re.compile(
    r"code|coder|codex|codestral|devstral|starcoder", re.IGNORECASE)


def _infer_tags(model: Dict[str, Any]) -> List[str]:
    """Map models.dev capability fields to the router's capability tags.

    Tags are DATA matched verbatim by backend/agent/model_router.py — never
    translate them (same contract as the comparison registry filters).
    """
    tags: List[str] = []
    name_blob = f"{model.get('id', '')} {model.get('name', '')} {model.get('family', '')}"
    cost = model.get("cost") or {}
    cost_out = float(cost.get("output") or 0)
    if _FAST_NAME_RE.search(name_blob) or 0 < cost_out <= 1.0:
        tags.append("fast")
    if _CODE_NAME_RE.search(name_blob):
        tags.append("code")
    modalities = (model.get("modalities") or {}).get("input") or []
    if model.get("attachment") or "image" in modalities:
        tags.append("vision")
    if int((model.get("limit") or {}).get("context") or 0) >= 100_000:
        tags.append("long")
    if model.get("tool_call"):
        tags.append("tools")
    if model.get("reasoning"):
        tags.append("reasoning")
    return tags


def _infer_quality(model: Dict[str, Any]) -> int:
    """Default 1..3 quality bucket from price + reasoning; user-editable in the UI."""
    cost = model.get("cost") or {}
    avg = (float(cost.get("input") or 0) + float(cost.get("output") or 0)) / 2
    quality = 3 if avg >= 4 else (2 if avg >= 0.5 else 1)
    if model.get("reasoning"):
        quality = 3 if avg >= 2 else max(quality, 2)
    return quality


def _text_output(model: Dict[str, Any]) -> bool:
    outputs = (model.get("modalities") or {}).get("output")
    return "text" in outputs if outputs else True


def _supported_modes(model: Dict[str, Any]) -> List[str]:
    """Return the normalized input and output modalities for a model."""
    modalities = model.get("modalities") or {}
    supported = {
        str(mode).lower()
        for direction in ("input", "output")
        for mode in (modalities.get(direction) or [])
        if str(mode).lower() in {"text", "image", "audio", "video"}
    }
    return sorted(supported or {"text"})


def _connect_base_url(gnosi_id: str, provider: Dict[str, Any]) -> str:
    """OpenAI-compatible base URL for a provider, if one is known (PURE).

    Preference: the curated compat map (native-SDK providers) → the `api`
    field models.dev ships for @ai-sdk/openai-compatible providers.
    """
    return OPENAI_COMPAT_URLS.get(gnosi_id) or (provider.get("api") or "").strip()


def build_catalog(models_dev: Dict[str, Any]) -> Dict[str, Any]:
    """Transform a raw models.dev payload into Gnosi's compact catalog (PURE).

    Every models.dev provider is included (no whitelist): featured providers
    first in their canonical order, the rest sorted by display name. Each
    provider also carries what the connect UI / factory need to reach it:
    `env` (API-key env var names), `api` (OpenAI-compatible base URL when
    known), `npm` (SDK hint) and `doc` (provider docs URL).
    """
    by_gnosi_id = {}
    for raw_id, provider in (models_dev or {}).items():
        gnosi_id = _MODELS_DEV_ALIASES.get(raw_id, raw_id)
        by_gnosi_id[gnosi_id] = provider

    featured_rank = {pid: i for i, pid in enumerate(FEATURED_PROVIDERS)}

    providers: List[Dict[str, Any]] = []
    for gnosi_id, provider in by_gnosi_id.items():
        models = []
        for model in (provider.get("models") or {}).values():
            if not model.get("id") or not _text_output(model):
                continue
            cost = model.get("cost") or {}
            output = (model.get("limit") or {}).get("output")
            models.append({
                "id": model["id"],
                **({"max_output_tokens": output} if type(output) is int and output > 0 else {}),
                "name": model.get("name") or model["id"],
                "pricing_known": all(isinstance(cost.get(key), (int, float)) and not isinstance(cost.get(key), bool) and math.isfinite(cost[key]) and cost[key] >= 0 for key in ("input", "output")),
                "cost_in": round(float(cost.get("input") or 0), 4),
                "cost_out": round(float(cost.get("output") or 0), 4),
                "context_window": int((model.get("limit") or {}).get("context") or 8192),
                "context_known": isinstance((model.get("limit") or {}).get("context"), int) and not isinstance((model.get("limit") or {}).get("context"), bool) and (model.get("limit") or {})["context"] > 0,
                "input_modes": (model.get("modalities") or {}).get("input"),
                "output_modes": (model.get("modalities") or {}).get("output"),
                "tool_call": model.get("tool_call") if isinstance(model.get("tool_call"), bool) else None,
                "reasoning": model.get("reasoning") if isinstance(model.get("reasoning"), bool) else None,
                "modes": _supported_modes(model),
                "tags": _infer_tags(model),
                "quality": _infer_quality(model),
                "release_date": model.get("release_date") or "",
            })
        if not models:
            continue
        models.sort(key=lambda m: (m["release_date"], m["name"]), reverse=True)
        providers.append({
            "id": gnosi_id,
            "name": provider.get("name") or gnosi_id.capitalize(),
            "is_local": gnosi_id in LOCAL_PROVIDER_IDS,
            "env": [str(e) for e in (provider.get("env") or [])],
            "api": _connect_base_url(gnosi_id, provider),
            "npm": provider.get("npm") or "",
            "doc": provider.get("doc") or "",
            "models": models,
        })

    providers.sort(key=lambda p: (
        featured_rank.get(p["id"], len(featured_rank)),
        (p.get("name") or p["id"]).lower(),
    ))

    return {
        "schema": CATALOG_SCHEMA,
        "source": "models.dev",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "providers": providers,
    }


# ---------------------------------------------------------------------------
# Source layers: remote fetch, disk cache, vendored fallback, Ollama overlay
# ---------------------------------------------------------------------------
VENDORED_PATH = Path(__file__).resolve().parent.parent / "data" / "model_catalog.json"


def _cache_path() -> Optional[Path]:
    """Disk cache location; NEVER inside the vault/OneDrive (memory
    `feedback_cache_outside_onedrive`). Mirrors UsageStore._resolve_path.
    Canonical paths key is LOCAL_CACHE — the old "GNOSI_LOCAL_DATA" lookup
    never matched, so this always fell back to ~/.cache/gnosi."""
    base = None
    try:
        from backend.config.app_config import load_params
        paths = load_params(strict_env=False).paths
        base = paths.get("LOCAL_CACHE") or paths.get("LOCAL_DATA")
    except Exception:
        pass
    if base:
        root = Path(base)
        if root.name != "cache":
            root = root / "cache"
    else:
        root = Path.home() / ".cache" / "gnosi"
    try:
        root.mkdir(parents=True, exist_ok=True)
    except Exception:
        return None
    return root / "model_catalog.json"


def _read_json(path: Optional[Path]) -> Optional[Dict[str, Any]]:
    if not path or not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else None
    except Exception:
        return None


def _fetch_remote() -> Optional[Dict[str, Any]]:
    """Download + transform models.dev; returns None on any failure (offline etc.)."""
    try:
        import requests
        resp = requests.get(MODELS_DEV_URL, timeout=_REMOTE_TIMEOUT)
        resp.raise_for_status()
        catalog = build_catalog(resp.json())
        if not catalog["providers"]:
            return None
        return catalog
    except Exception as exc:
        log.info("model catalog: remote refresh unavailable (%s)", exc)
        return None


def _ollama_base_url() -> str:
    try:
        from backend.config.app_config import load_params
        cfg = ((load_params(strict_env=False).get("ai", {}) or {})
               .get("providers", {}) or {}).get("ollama") or {}
        base = (cfg.get("base_url") or "").strip()
        if base:
            return base.rstrip("/")
    except Exception:
        pass
    from backend.config.env_config import default_ollama_base_url
    return default_ollama_base_url()


def _live_ollama_models() -> Optional[List[Dict[str, Any]]]:
    """Models actually installed in the local Ollama daemon (GET /api/tags)."""
    try:
        import requests
        resp = requests.get(f"{_ollama_base_url()}/api/tags", timeout=_OLLAMA_TIMEOUT)
        resp.raise_for_status()
        entries = (resp.json() or {}).get("models") or []
    except Exception:
        return None
    models = []
    for entry in entries:
        name = (entry.get("name") or "").strip()
        if not name:
            continue
        models.append({
            "id": name,
            "name": name,
            "pricing_known": True,
            "cost_in": 0.0,
            "cost_out": 0.0,
            # /api/tags does not expose the context window; conservative default,
            # editable in the UI.
            "context_window": 8192,
            "context_known": False,
            "tags": ["fast"] if _FAST_NAME_RE.search(name) else [],
            "quality": 1,
            "release_date": "",
        })
    return models


def pick_ping_model(catalog: Dict[str, Any], provider_id: str) -> Optional[str]:
    """Cheapest chat model of a provider (PURE) — used by the credential "test
    ping", which only needs a live round-trip, not quality. Ties keep the first
    (= newest, models are sorted newest-first); unknown provider → None."""
    for provider in catalog.get("providers", []):
        if provider.get("id") != provider_id:
            continue
        models = provider.get("models") or []
        if not models:
            return None
        best = min(models, key=lambda m: (float(m.get("cost_in") or 0)
                                          + float(m.get("cost_out") or 0)) / 2)
        model_id = best.get("id")
        return str(model_id) if model_id else None
    return None


def ping_model_for(provider_id: str) -> Optional[str]:
    """Catalog-backed ping model. Blocking (may hit disk/network via
    load_catalog): call via asyncio.to_thread from async endpoints."""
    try:
        return pick_ping_model(load_catalog(), (provider_id or "").strip().lower())
    except Exception:
        return None


def merge_ollama_overlay(catalog: Dict[str, Any],
                         live_models: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Replace/insert the ollama provider with the live local model list (PURE)."""
    if not live_models:
        return catalog
    merged = dict(catalog)
    providers = [p for p in catalog.get("providers", []) if p.get("id") != "ollama"]
    providers.append({"id": "ollama", "name": "Ollama (Local)", "is_local": True,
                      "env": [], "api": "", "npm": "", "doc": "https://ollama.com",
                      "models": live_models, "live": True})
    # Featured providers keep their canonical rank; the rest stay alphabetical
    order = {pid: i for i, pid in enumerate(FEATURED_PROVIDERS)}
    providers.sort(key=lambda p: (
        order.get(p.get("id"), len(order)),
        (p.get("name") or p.get("id") or "").lower(),
    ))
    merged["providers"] = providers
    return merged


_mem_lock = threading.Lock()
_mem_cache: Optional[Dict[str, Any]] = None
_mem_cached_at = 0.0
_MEM_TTL = 300  # avoid re-reading disk / re-probing Ollama on every request


def _is_fresh(catalog: Optional[Dict[str, Any]]) -> bool:
    if not catalog:
        return False
    if catalog.get("schema") != CATALOG_SCHEMA:
        return False
    try:
        fetched = datetime.fromisoformat(catalog.get("fetched_at", ""))
        return (datetime.now(timezone.utc) - fetched).total_seconds() < _CACHE_TTL
    except Exception:
        return False


def load_catalog(force_refresh: bool = False) -> Dict[str, Any]:
    """Best available catalog: remote (day-cached) → disk cache → vendored, plus
    the live Ollama overlay. Sync + blocking: call via asyncio.to_thread from
    async endpoints (upload freeze lesson, PR #813)."""
    global _mem_cache, _mem_cached_at
    with _mem_lock:
        if (not force_refresh and _mem_cache
                and time.monotonic() - _mem_cached_at < _MEM_TTL):
            return _mem_cache

        cache_path = _cache_path()
        cached = _read_json(cache_path)

        catalog = cached if (_is_fresh(cached) and not force_refresh) else None
        if catalog is None:
            remote = _fetch_remote()
            if remote is not None:
                remote["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                catalog = remote
                if cache_path:
                    try:
                        cache_path.write_text(
                            json.dumps(remote, ensure_ascii=False), encoding="utf-8")
                    except Exception:
                        pass
            else:
                catalog = cached  # stale beats vendored: it was fresher once
        if catalog is None:
            catalog = _read_json(VENDORED_PATH) or {"schema": 1, "providers": []}
            catalog.setdefault("source", "vendored")

        from backend.agent.reading_model_catalog import supply_reading_models
        supply_reading_models(catalog)
        catalog = merge_ollama_overlay(catalog, _live_ollama_models())
        _mem_cache = catalog
        _mem_cached_at = time.monotonic()
        return catalog


# ---------------------------------------------------------------------------
# Lookups used by credentials / factory / usage accounting. Model lookups use
# load_catalog (memory-cached ~5 min); credential env aliases use local metadata
# so availability checks do not wait for model discovery.
# ---------------------------------------------------------------------------
def catalog_provider(provider_id: str) -> Optional[Dict[str, Any]]:
    """Catalog entry for a provider id, or None."""
    wanted = (provider_id or "").strip().lower()
    if not wanted:
        return None
    try:
        for provider in load_catalog().get("providers", []):
            if isinstance(provider, dict) and provider.get("id") == wanted:
                return provider
    except Exception:
        pass
    return None


def _env_index(catalog: Dict[str, Any]) -> dict[str, tuple[str, ...]]:
    """Select credential metadata without retaining model descriptions."""
    return {
        provider["id"]: tuple(
            value for value in provider.get("env", []) if isinstance(value, str) and value
        )
        for provider in catalog.get("providers", [])
        if isinstance(provider, dict) and isinstance(provider.get("id"), str)
    }


@lru_cache(maxsize=8)
def _file_env_index(path: Path, _stamp: tuple[int, ...]) -> dict[str, tuple[str, ...]]:
    catalog = _read_json(path)
    if catalog is None:
        # Do not retain failed reads: an unreadable file can recover without
        # changing its modification time.
        raise ValueError("Model catalog metadata is unavailable")
    return _env_index(catalog)


_env_read_guard = threading.Lock()
_env_reads: dict[tuple[Path, tuple[int, ...]], Future[dict[str, tuple[str, ...]]]] = {}


def _shared_file_env_index(path: Path, stamp: tuple[int, ...]) -> dict[str, tuple[str, ...]]:
    """Share cold metadata reads; lru_cache alone permits concurrent decoding."""
    key = (path, stamp)
    with _env_read_guard:
        pending = _env_reads.get(key)
        owner = pending is None
        if pending is None:
            pending = Future()
            _env_reads[key] = pending
    if not owner:
        return pending.result()
    try:
        index = _file_env_index(path, stamp)
        pending.set_result(index)
        return index
    except BaseException as error:
        pending.set_exception(error)
        raise
    finally:
        with _env_read_guard:
            if _env_reads.get(key) is pending:
                _env_reads.pop(key)


def catalog_env_keys(provider_id: str) -> List[str]:
    """Resolve env names from local metadata without refreshing remote models.

    Credential checks run while opening unrelated Settings and plugin panels.
    They need env aliases, never the Ollama model inventory or a models.dev
    round trip. Explicit catalog reads/refreshes still update the shared snapshot.
    """
    wanted = (provider_id or "").strip().lower()
    if not wanted:
        return []
    # Read the published snapshot without waiting on _mem_lock: another caller
    # may hold it throughout an optional remote refresh.
    snapshot = _mem_cache
    if snapshot is not None:
        aliases = _env_index(snapshot).get(wanted)
        if aliases is not None:
            return list(aliases)
    for path in (_cache_path(), VENDORED_PATH):
        if path is None:
            continue
        try:
            stat = path.stat()
            stamp = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            aliases = _shared_file_env_index(path, stamp).get(wanted)
        except (OSError, ValueError, TypeError):
            continue
        if aliases is not None:
            return list(aliases)
    return []


def catalog_base_url(provider_id: str) -> str:
    """OpenAI-compatible base URL for the provider ('' if unknown)."""
    normalized = (provider_id or "").strip().lower()
    if normalized in OPENAI_COMPAT_URLS:
        return OPENAI_COMPAT_URLS[normalized]
    provider = catalog_provider(normalized)
    return ((provider or {}).get("api") or "").strip()


def build_price_index(catalog: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    """{"provider:model_id": {cost_in, cost_out}} for the whole catalog (PURE).

    Prices are USD per 1M tokens. Built in one pass so callers that price a
    whole registry don't rescan 5k+ models per row.
    """
    index: Dict[str, Dict[str, float]] = {}
    for provider in (catalog or {}).get("providers", []):
        pid = provider.get("id")
        if not pid:
            continue
        for model in provider.get("models") or []:
            mid = model.get("id")
            if not mid:
                continue
            index[f"{pid}:{mid}"] = {
                "cost_in": float(model.get("cost_in") or 0),
                "cost_out": float(model.get("cost_out") or 0),
            }
    return index


def build_model_metadata_index(catalog: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Flatten canonical runtime metadata for every exact provider/model route."""
    index: Dict[str, Dict[str, Any]] = {}
    for provider in (catalog or {}).get("providers", []):
        provider_id = str(provider.get("id") or "").strip().lower()
        if not provider_id:
            continue
        for model in provider.get("models") or []:
            model_id = str(model.get("id") or "").strip()
            if not model_id:
                continue
            output = model.get("max_output_tokens")
            index[f"{provider_id}:{model_id}"] = {
                **({"max_output_tokens": output} if type(output) is int and output > 0 else {}),
                "is_local": bool(provider.get("is_local", False)),
                "cost_in": float(model.get("cost_in") or 0),
                "cost_out": float(model.get("cost_out") or 0),
                "context_window": int(model.get("context_window") or 8192),
                "quality": int(model.get("quality") or 2),
                "tags": [str(tag) for tag in (model.get("tags") or [])],
            }
    return index


_price_index_cache: Optional[Dict[str, Dict[str, float]]] = None
_price_index_src: Optional[int] = None
_metadata_index_cache: Optional[Dict[str, Dict[str, Any]]] = None
_metadata_index_src: Optional[int] = None


def catalog_price_index() -> Dict[str, Dict[str, float]]:
    """Cached price index for the live catalog; {} if unavailable.

    Keyed on the identity of the memoized catalog object, so it is rebuilt
    exactly once per catalog refresh (load_catalog returns the same dict for
    ~5 minutes).
    """
    global _price_index_cache, _price_index_src
    try:
        catalog = load_catalog()
    except Exception:
        return {}
    if _price_index_cache is None or _price_index_src != id(catalog):
        _price_index_cache = build_price_index(catalog)
        _price_index_src = id(catalog)
    return _price_index_cache


def catalog_model_metadata_index() -> Dict[str, Dict[str, Any]]:
    """Cached canonical runtime metadata keyed by ``provider:model_id``."""
    global _metadata_index_cache, _metadata_index_src
    try:
        catalog = load_catalog()
    except Exception:
        return {}
    if _metadata_index_cache is None or _metadata_index_src != id(catalog):
        _metadata_index_cache = build_model_metadata_index(catalog)
        _metadata_index_src = id(catalog)
    return _metadata_index_cache


@lru_cache(maxsize=2)
def _disk_model_catalog(path: Path, stamp: tuple[int, ...]) -> Dict[str, Any]:
    """Share the published cloud model rows until the file changes."""
    catalog = _read_json(path)
    if not catalog or not _is_fresh(catalog) or not isinstance(catalog.get("providers"), list):
        raise ValueError("No published model catalog")
    # A damaged or older cache must fall back to discovery before applying the
    # built-in offers, whose transformation expects a valid catalog.
    for provider in catalog["providers"]:
        if not isinstance(provider, dict) or not isinstance(provider.get("models"), list):
            raise ValueError("Invalid published provider")
        if any(not isinstance(model, dict) or not isinstance(model.get("id"), str) for model in provider["models"]):
            raise ValueError("Invalid published model")
    from backend.agent.reading_model_catalog import supply_reading_models
    supply_reading_models(catalog)
    return catalog


def _published_cloud_catalog() -> Optional[Dict[str, Any]]:
    snapshot = _mem_cache
    if snapshot is not None and time.monotonic() - _mem_cached_at < _MEM_TTL:
        return snapshot
    path = _cache_path()
    if path is not None:
        try:
            stat = path.stat()
            cached = _disk_model_catalog(path, (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
            if _is_fresh(cached):
                return cached
        except (OSError, ValueError):
            pass
    return None


def published_cloud_model(provider_id: str, model_id: str | None) -> Optional[Dict[str, Any]]:
    """A known exact route needs neither a remote refresh nor an Ollama probe."""
    wanted = provider_id.strip().lower()
    model_id = (model_id or "").strip()
    if wanted == "ollama" or not model_id:
        return None
    snapshot = _published_cloud_catalog()
    for provider in (snapshot or {}).get("providers", []):
        if isinstance(provider, dict) and provider.get("id") == wanted:
            for model in provider.get("models") or []:
                if isinstance(model, dict) and model.get("id") == model_id:
                    return {**model, "is_local": bool(provider.get("is_local"))}
    return None


def catalog_model_cost(provider_id: str, model_id: str, prefer_published: bool = False) -> Optional[Dict[str, float]]:
    """{cost_in, cost_out} in USD per 1M tokens, or None if unknown."""
    model = published_cloud_model(provider_id, model_id) if prefer_published else None
    if model is None:
        provider = catalog_provider(provider_id)
        model = next((row for row in (provider or {}).get("models") or []
                      if isinstance(row, dict) and row.get("id") == model_id), None)
    if model is not None:
        values = [model.get(key) for key in ("cost_in", "cost_out")]
        if model.get("pricing_known") is False or not all(
            isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0 for value in values
        ):
            return None
        if not any(values) and model.get("pricing_known") is not True:
            return None
        return {key: float(model[key]) for key in ("cost_in", "cost_out")}
    from backend.agent.reading_model_catalog import DEFAULT_OFFERS
    if provider_id == "openai" and model_id in DEFAULT_OFFERS:
        _, inputs, outputs = DEFAULT_OFFERS[model_id]
        return {"cost_in": inputs, "cost_out": outputs}
    return None
