"""Share identical source headers on the wire without altering canonical evidence."""
from __future__ import annotations

import json
from typing import Any


def compact_batch(wire: str, envelope: dict[str, Any]) -> str:
    if envelope.get("phase") != "source-audit-batch" or not envelope.get("source_binding"):
        return wire
    data = json.loads(wire)
    originals = data.get("originals")
    if not isinstance(originals, list) or len(originals) < 2 or "shared_original_fields" in data:
        return wire
    if not all(isinstance(s, dict) and isinstance(s.get("location"), dict) for s in originals):
        return wire
    first = originals[0]
    shared: dict[str, Any] = {}
    if first.get("document") and all(s.get("document") == first["document"] for s in originals):
        shared["document"] = first["document"]
        for source in originals:
            del source["document"]
    location = {}
    for key in ("section", "section_path"):
        value = first["location"].get(key)
        if value and all(s["location"].get(key) == value for s in originals):
            location[key] = value
            for source in originals:
                del source["location"][key]
    if location:
        shared["location"] = location
    if not shared:
        return wire
    data["shared_original_fields"] = shared
    data["instruction"] += " Apply shared_original_fields to EVERY original, merging location fields."
    compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return compact if len(compact.encode()) < len(wire.encode()) else wire
