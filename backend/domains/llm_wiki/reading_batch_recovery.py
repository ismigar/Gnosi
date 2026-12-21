"""Reduce automatic delivery after output exhaustion without altering evidence."""
from __future__ import annotations

import re
from typing import Any


class ReadingInputTooLarge(RuntimeError):
    """The local input check refused the request before a provider call."""


class ReadingResultInvalid(RuntimeError):
    """The provider returned an invalid answer after corrective attempts."""


class PassageReviewIssue(ValueError):
    """The specialist's answer failed a source or output check for one passage."""


class PendingPassagesRemaining(RuntimeError):
    """Extraction is partial and synthesis must wait for the remaining reviews."""

    def __init__(self, count: int, *, manual: bool = False) -> None:
        self.count = count
        self.manual = manual
        reason = "reading_passages_need_manual_review" if manual else "reading_passages_pending"
        super().__init__(f"{reason}: {count}")


class IncompleteReadingBatch(ValueError):
    """A structured answer ended before its JSON was complete."""

    def __init__(self, text: str = "", source_binding: str = "") -> None:
        super().__init__("reading_batch_response_incomplete")
        self.text = text
        self.source_binding = source_binding


def batch_limit(requested: int, state: dict[str, Any]) -> int:
    limit = state.get("batch_size_limit", 4)
    return max(1, min(4, requested, limit if type(limit) is int else 4))


def delivered_batch_size(state: dict[str, Any]) -> int:
    last = state.get("last_result") or {}
    action = state.get("last_action") or {}
    if action.get("delivery") != "automatic" or last.get("delivery") != "batch":
        return 1
    return len(last.get("sources", []))


def _has_answer_tokens(error: Exception | str) -> bool:
    if isinstance(error, IncompleteReadingBatch) or error == "reading_batch_response_incomplete":
        return True
    from openai import LengthFinishReasonError
    if isinstance(error, LengthFinishReasonError):
        usage = error.completion.usage
        details = usage.completion_tokens_details if usage else None
        if usage and details and details.reasoning_tokens is not None:
            return usage.completion_tokens > details.reasoning_tokens
        return any(bool(choice.message.content) for choice in error.completion.choices)
    # Older jobs persist the SDK diagnostic or parser error, not the exception
    # object. Accept only exact prefixes with measured output; other errors must
    # still stop.
    if not isinstance(error, str):
        return False
    if error.startswith("Could not parse response content as the length limit was reached - CompletionUsage("):
        total = re.search(r"\bcompletion_tokens=(\d+)", error)
        reasoning = re.search(r"\breasoning_tokens=(\d+)", error)
        return bool(total and reasoning and int(total[1]) > int(reasoning[1]))
    if error.startswith("Unterminated string starting at:"):
        pos = re.search(r"\(char (\d+)\)", error)
        return bool(pos and int(pos[1]) >= 4096)
    return False


def reduce_batch(state: dict[str, Any], error: Exception | str) -> bool:
    """Leave automatic mode on exhaustion, then halve down to one."""
    size = delivered_batch_size(state)
    if size <= 1 or not _has_answer_tokens(error):
        return False
    limit = min(3, max(1, size // 2))
    if batch_limit(4, state) <= limit:
        return False
    state["batch_size_limit"] = limit
    lowered(state)
    return True


def resume_incomplete_review(state: dict[str, Any], error: str) -> None:
    """Older interrupted reviews recorded the parser error before split recovery."""
    limit = state.get("review_size_limit")
    if ((state.get("last_action") or {}).get("phase") == "verify"
            and error.startswith("Unterminated string starting at:")
            and type(limit) is int and limit > 1):
        state["review_size_limit"] = max(1, limit // 2)


def lowered(state: dict[str, Any]) -> None:
    state["batch_streak"] = 0
    state["batch_backoff"] = min(16, 2 * state.get("batch_backoff", 2))


def grow_after_success(state: dict[str, Any], requested: int, delivered: int) -> None:
    """Probe a larger batch only after sustained complete deliveries at the reduced limit."""
    cap = batch_limit(requested, state)
    if "batch_size_limit" not in state or cap >= min(requested, 4) or delivered != cap:
        return
    streak = state.get("batch_streak", 0) + 1
    if streak < state.get("batch_backoff", 4):
        state["batch_streak"] = streak
        return
    state.update(batch_size_limit=min(4, requested, cap * 2), batch_streak=0)
