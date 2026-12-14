"""Small deterministic probes for known failure classes. Never exercise live tools."""
from __future__ import annotations

import errno
from typing import Any


def classify(code: str, issues: list[str]) -> str:
    if code == "agent_loop_exhausted":
        return "loop"
    if code == "metadata_unavailable":
        return "availability"
    if "routine_count" in issues:
        return "list_size"
    if "routine_action_evidence" in issues:
        return "unverified_action"
    if code == "agent_save_unverified":
        return "uncertain_save"
    return ""


def exercise(kind: str) -> bool:
    from backend.domains.agent.routine_checks import problem
    if kind == "loop":
        from backend.domains.agent.turn_guards import cycle
        history = [("list", "same"), ("read", "same")] * 2
        return cycle(history, "list") and not cycle([*history[:-1], ("read", "new")], "list")
    if kind == "availability":
        from backend.services.agent_reliability import transient_read
        from backend.platform.files.availability import MetadataUnavailable
        return transient_read(OSError(errno.EBUSY, "fixture")) and not transient_read(MetadataUnavailable(reason="permission"))
    if kind == "list_size":
        prompt = "Resumeix en 2 punts"
        return problem("summary", prompt, "- A", False) == "routine_count" and not problem("summary", prompt, "- A\n- B", False)
    if kind == "unverified_action":
        return problem("action", "Crea una nota", "Fet", False) == "routine_action_evidence" and not problem("action", "Crea una nota", "Fet", True)
    if kind == "uncertain_save":
        from backend.services.agent_reliability import Diagnostics, UnverifiedWrite, current, model_attempt
        token = current.set(Diagnostics(stopped=True))
        try:
            model_attempt(None, [], None)
        except UnverifiedWrite:
            return True
        finally:
            current.reset(token)
    return False


def attach(entry: dict[str, Any]) -> None:
    scenario = entry["scenario"]
    probe = classify(scenario["error_code"], scenario["limitations"])
    if not probe:
        return
    case = entry["synthetic_case"]
    case["incident_probe"] = probe
    if entry["count"] >= 2:
        try:
            scenario["probe_status"] = "passed" if exercise(probe) else "failed"
        except Exception:
            scenario["probe_status"] = "failed"
