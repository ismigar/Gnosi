"""Non-billable guards for local writes and repeated tool cycles."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
from typing import Any

from langgraph.errors import GraphRecursionError
from backend.platform.files.availability import MetadataUnavailable
from backend.services.agent_reliability import current
from backend.services.agent_steps import digest


def guarded_write() -> bool:
    from backend.agent.action_confirmations import current_confirmation_scope
    from backend.services.agent_steps import active
    if active():
        return True
    try:
        return bool(current_confirmation_scope())
    except RuntimeError:
        return False


def check_destination(path: Path, size: int = 0) -> None:
    if not guarded_write():
        return
    if (path.is_symlink() or not os.access(path.parent, os.W_OK | os.X_OK)
            or (path.exists() and (not path.is_file() or not os.access(path, os.W_OK | os.R_OK)))):
        raise MetadataUnavailable(path=path, reason="permission")
    if size and shutil.disk_usage(path.parent).free < size:
        raise MetadataUnavailable(path=path, reason="no_space")


def cycle(history: list[tuple[str, str]], key: str) -> bool:
    """Stop before starting a third identical cycle. A different observation resets it."""
    for width in range(1, 4):
        if (len(history) >= 2 * width and history[-width][0] == key
                and history[-width:] == history[-2 * width:-width]):
            return True
    return False


def before_step(name: str, args: Any) -> None:
    trace = current.get()
    if not trace or not trace.turn:
        return
    if trace.loop or cycle(trace.history, digest(name, args)):
        trace.loop = True
        raise GraphRecursionError("agent_loop_exhausted")


def after_step(name: str, args: Any, result: Any) -> None:
    trace = current.get()
    if trace and trace.turn:
        trace.history.append((digest(name, args), digest(getattr(result, "status", ""), getattr(result, "content", result))))
        del trace.history[:-6]
