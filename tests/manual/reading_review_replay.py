"""Re-encode historical review checks for offline diagnostics only. Never score a new run."""
import re

from backend.services.reading_source_evidence import locations, verdicts


def reencode(raw, notes):
    """Keep order, sources, reasons and verdicts. The current wire must still verify every check."""
    if not isinstance(raw, dict) or set(raw) != {"checks"} or not isinstance(raw["checks"], list):
        raise ValueError("Invalid recorded review")
    keys = locations(notes)
    literals = {}
    for key, (_, text) in keys.items():
        literals.setdefault(text, []).append(key)
    origins = verdicts(notes)
    checks = []
    for row in raw["checks"]:
        if not isinstance(row, dict) or set(row) != {"sentence", "source", "status", "reason", "from_note"}:
            raise ValueError("Invalid recorded check")
        key, status, start = row["sentence"], row["status"], row["from_note"]
        if not isinstance(key, str) or not isinstance(status, str) or type(start) is not int:
            raise ValueError("Invalid recorded reference")
        if re.fullmatch(r"N\d+S\d+", key):
            if key not in keys or key in literals:
                raise ValueError("Unknown or ambiguous recorded key")
        else:
            matches = literals.get(key, [])
            if len(matches) != 1:
                raise ValueError("No unique verbatim match")
            key = matches[0]
        target = keys[key][0]
        if status == "elsewhere":
            status = f"elsewhere:N{start}"
            if status not in origins or start == target:
                raise ValueError("Invalid recorded cross-reference")
        elif status not in origins or origins[status] is not None or start not in (0, target):
            raise ValueError("Conflicting recorded origin or verdict")
        checks.append(dict(sentence=key, source=row["source"], status=status, reason=row["reason"]))
    return dict(checks=checks)
