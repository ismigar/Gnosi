"""Request-local aliases after binding the literal quote IDs on the server."""
from collections import Counter
import json
from typing import Any


def compact(text: str) -> str:
    payload = json.loads(text)
    if "path_node" in text or "literal_table" in text:
        return text
    ids: dict[tuple[str, str], int] = {}

    def visit(value: Any) -> Any:
        if isinstance(value, list):
            return [visit(v) for v in value]
        if not isinstance(value, dict):
            return value
        if set(value) == {"key", "identity", "title", "order"} and isinstance(value["order"], int):
            symbol = ids.setdefault((value["key"], value["identity"]), len(ids) + 1)
            return {"path_node": [symbol, value["title"], value["order"]]}
        return {k: visit(v) for k, v in value.items()}

    spans: list[tuple[Any, Any]] = []
    for row in payload.get("source_quotes", []):
        for quote in (row[4] if isinstance(row, list) else row["quotes"]):
            if isinstance(quote, list) and len(quote) == 2:
                spans.append((quote, 1))
            elif isinstance(quote, dict) and set(quote) == {"quote_id", "text"}:
                spans.append((quote, "text"))
    counts = Counter(q[k] for q, k in spans)
    table = {v: i for i, v in enumerate(v for v, n in counts.items() if n > 1 and len(v) > 40)}
    if table:
        payload["literal_table"] = list(table)
        for q, k in spans:
            if q[k] in table:
                q[k] = {"literal": table[q[k]]}
        payload["instruction"] += (" Replace each {literal:i} with exact literal_table[i] (zero-based)."
                                   " Keep each occurrence's own quote ID and location.")
    payload = visit(payload)
    if ids:
        payload["instruction"] += " path_node lists request-local section ID, exact heading and order."
    if not ids and not table:
        return text
    candidate = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return candidate if len(candidate.encode()) < len(text.encode()) else text
