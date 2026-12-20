"""Store repeated source evidence once per atomic semantic checkpoint."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

from backend.domains.llm_wiki.reading_identity import canonical_hash


def pack(state: Any) -> Any:
    if not isinstance(state, dict) or not state.get("plans") or "_source_pool" in state:
        return state
    pool: list[dict[str, Any]] = []
    positions: dict[str, int] = {}
    plans = {}
    for key, plan in state["plans"].items():
        if "evidence_segments" not in plan:
            plans[key] = plan
            continue
        indices = []
        for source in plan["evidence_segments"]:
            value = json.dumps(source, ensure_ascii=False, separators=(",", ":"))
            index = positions.setdefault(value, len(pool))
            if index == len(pool):
                pool.append(source)
            indices.append(index)
        plans[key] = {**plan, "evidence_segments": indices}
    if not pool:
        return state
    return {**state, "plans": plans, "_source_pool": {"version": 1, "sources": pool,
            "digest": canonical_hash([pool, _refs(plans)])}}


def _refs(plans: dict[str, Any]) -> dict[str, Any]:
    return {k: v.get("evidence_segments") for k, v in plans.items()}


def unpack(state: Any) -> Any:
    if not isinstance(state, dict) or "_source_pool" not in state:
        return state
    data = state.pop("_source_pool")
    pool = data["sources"]
    if data["version"] != 1 or data["digest"] != canonical_hash([pool, _refs(state["plans"])]):
        raise ValueError("Invalid semantic checkpoint evidence")
    for plan in state["plans"].values():
        if "evidence_segments" in plan:
            plan["evidence_segments"] = [deepcopy(pool[i]) for i in plan["evidence_segments"]]
    return state
