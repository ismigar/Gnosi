"""Read independently framed slots from a length-limited correction response."""
from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from backend.domains.llm_wiki.audit_findings import issue_texts


@dataclass
class TruncatedCorrections:
    decisions: dict[str, dict[str, Any]] = field(default_factory=dict)
    findings: dict[str, list[str]] = field(default_factory=dict)
    dispositions: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    new_findings: dict[str, list[str]] = field(default_factory=dict)


class _Fields(list[tuple[str, Any]]):
    """Preserve every occurrence of a JSON object member, including duplicates."""

    def values_for(self, key: str) -> list[Any]:
        return [value for name, value in self if name == key]


_DECODER = json.JSONDecoder(object_pairs_hook=_Fields)


def _prefix(text: str, depth: int = 0) -> Any:
    """Recover only *closed* scalar tokens from the unfinished final container."""
    text = text.lstrip()
    if depth > 64 or not text or text[0] not in '[{':
        return None
    result: list[Any] = _Fields() if text[0] == '{' else []
    text = text[1:].lstrip()
    while text:
        key = ''
        if isinstance(result, _Fields):
            try:
                key, end = _DECODER.raw_decode(text)
            except ValueError:
                break
            text = text[end:].lstrip()
            if not isinstance(key, str) or not text.startswith(':'):
                break
            text = text[1:].lstrip()
        try:
            value, end = _DECODER.raw_decode(text)
        except json.JSONDecodeError:
            value, end = _prefix(text, depth + 1), len(text)
        result.append((key, value) if isinstance(result, _Fields) else value)
        text = text[end:].lstrip()
        if not text.startswith(','):
            break
        text = text[1:].lstrip()
    return result


def _dispositions(proposal: _Fields) -> dict[str, list[str]]:
    issues: dict[str, list[str]] = {}
    for resolutions in proposal.values_for('finding_resolutions'):
        if isinstance(resolutions, _Fields):
            for name, disposition in resolutions:
                if isinstance(disposition, _Fields) and 'unresolved' in disposition.values_for('status'):
                    issues.setdefault(name, []).extend(
                        issue for value in disposition.values_for('reason') for issue in issue_texts(value))
    return issues


def _plain(value: Any) -> Any:
    if isinstance(value, _Fields):
        if len(value) != len(dict(value)):
            raise ValueError('Duplicate correction field')
        return {key: _plain(item) for key, item in value}
    return [_plain(item) for item in value] if isinstance(value, list) else value


def _members(text: str) -> Iterator[tuple[str, _Fields, bool]]:
    remaining = text.lstrip()
    if not remaining.startswith('{'):
        return
    remaining = remaining[1:].lstrip()
    while remaining:
        try:
            name, end = _DECODER.raw_decode(remaining)
        except json.JSONDecodeError:
            return
        remaining = remaining[end:].lstrip()
        if not isinstance(name, str) or not remaining.startswith(':'):
            return
        remaining = remaining[1:].lstrip()
        try:
            decision, end = _DECODER.raw_decode(remaining)
        except json.JSONDecodeError:
            partial = _prefix(remaining)
            yield name, partial if isinstance(partial, _Fields) else _Fields(), False
            return
        tail = remaining[end:].lstrip()
        if tail and tail[0] not in ',}' or tail.startswith('}') and tail[1:].strip():
            raise ValueError('Invalid correction delimiter')
        yield name, decision if isinstance(decision, _Fields) else _Fields(), isinstance(decision, _Fields)
        if not tail.startswith(','):
            return
        remaining = tail[1:].lstrip()


def parse_slots(text: str, slots: list[str]) -> TruncatedCorrections:
    """Complete unique objects may be validated. Ambiguous objects only supply findings."""
    recovered = TruncatedCorrections()
    names = []
    try:
        for name, decision, complete in _members(text):
            names.append(name)
            fresh = [issue for group in decision.values_for('unresolved_issues') for issue in issue_texts(group)]
            by_id = _dispositions(decision)
            recovered.new_findings.setdefault(name, []).extend(fresh)
            recovered.findings.setdefault(name, []).extend(
                dict.fromkeys([*fresh, *(issue for values in by_id.values() for issue in values)]))
            for key, reasons in by_id.items():
                recovered.dispositions.setdefault(name, {}).setdefault(key, []).extend(reasons)
            if complete:
                try:
                    recovered.decisions[name] = _plain(decision)
                except ValueError:
                    pass  # Keep this member's objections and continue with its siblings.
    except (ValueError, RecursionError):
        recovered.decisions.clear()
    if names != slots[:len(names)] or len(recovered.decisions) == len(slots):
        recovered.decisions.clear()
    return recovered
