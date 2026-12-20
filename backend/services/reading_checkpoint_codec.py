"""Store repeated source evidence once per atomic semantic checkpoint."""
from __future__ import annotations

from copy import deepcopy
import base64
import json
import zlib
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
    block: dict[str, Any] = {"version": 1, "sources": pool}
    raw = ("[" + ",".join(positions) + "]").encode()
    if 8192 <= len(raw) <= 64 * 1024**2:
        encoded = base64.b64encode(zlib.compress(raw, 1)).decode("ascii")
        if len(encoded) < len(raw) * 0.9:
            block = {"version": 2, "compressed": encoded, "length": len(raw)}
    block["digest"] = canonical_hash([pool, _refs(plans)])
    return {**state, "plans": plans, "_source_pool": block}


def _refs(plans: dict[str, Any]) -> dict[str, Any]:
    return {k: v.get("evidence_segments") for k, v in plans.items()}


def unpack(state: Any) -> Any:
    if not isinstance(state, dict) or "_source_pool" not in state:
        return state
    data = state.pop("_source_pool")
    if data["version"] == 2 and 0 < data["length"] <= 64 * 1024**2:
        decoder = zlib.decompressobj()
        try:
            raw = decoder.decompress(base64.b64decode(data["compressed"], validate=True), data["length"] + 1)
        except zlib.error as exc:
            raise ValueError("Invalid compressed evidence") from exc
        if len(raw) != data["length"] or not decoder.eof or decoder.unused_data:
            raise ValueError("Invalid evidence length")
        pool = json.loads(raw)
    elif data["version"] == 1:
        pool = data["sources"]
    else:
        raise ValueError("Invalid checkpoint version or size")
    if data["digest"] != canonical_hash([pool, _refs(state["plans"])]):
        raise ValueError("Invalid semantic checkpoint evidence")
    for plan in state["plans"].values():
        if "evidence_segments" in plan:
            plan["evidence_segments"] = [deepcopy(pool[i]) for i in plan["evidence_segments"]]
    return state
