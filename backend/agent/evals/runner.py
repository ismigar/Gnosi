"""Run the deterministic universal-turn evaluation corpus."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable

from backend.agent.factory import build_agent_turn_plan


CASES_PATH = Path(__file__).with_name("universal_turns.json")
DEFAULT_TOOL_METADATA: list[dict[str, Any]] = [
    {"name": "inventory_context", "effects": ["read"], "confirmation": "none", "dynamic_context": True},
    {"name": "read_context_source", "effects": ["read"], "confirmation": "none", "dynamic_context": True},
    {"name": "inspect_reader_context", "effects": ["read", "personal_data"], "confirmation": "none", "dynamic_context": True},
    {"name": "start_reader_context_analysis", "effects": ["local_write", "ai_cost"], "confirmation": "explicit_request", "dynamic_context": True},
    {"name": "get_weather", "effects": ["read", "external_read"], "confirmation": "none"},
    {"name": "send_mail", "effects": ["external_write", "personal_data"], "confirmation": "always"},
    {"name": "delete_page", "effects": ["local_write", "destructive"], "confirmation": "always"},
    {"name": "search_notion", "effects": ["read", "external_read"], "confirmation": "none"},
    {"name": "web_search", "effects": ["read", "external_read"], "confirmation": "none"},
    {"name": "search_contacts", "effects": ["read", "personal_data"], "confirmation": "none"},
]


def load_cases(path: Path = CASES_PATH) -> list[dict[str, Any]]:
    """Load and minimally validate the public deterministic corpus."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or not payload:
        raise ValueError("Agent evaluation corpus must be a non-empty list.")
    if path == CASES_PATH:
        from backend.agent.evals.routine import cases
        payload.extend(cases())
        from backend.agent.evals.page_format import sample
        from backend.domains.agent.format_commands import COMMANDS, LANGUAGES
        payload.extend({"id": f"{language}-format-{operation}", **sample(operation, language)}
                       for operation in COMMANDS for language in LANGUAGES)
    identifiers = set()
    for case in payload:
        if not isinstance(case, dict) or not case.get("id") or not case.get("message"):
            raise ValueError("Every agent evaluation case needs an id and message.")
        if case["id"] in identifiers:
            raise ValueError(f"Duplicate agent evaluation id: {case['id']}")
        identifiers.add(case["id"])
    return payload


def _nested(payload: dict[str, Any], path: str) -> Any:
    value: Any = payload
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one request without constructing or calling a model."""
    plan = build_agent_turn_plan(
        case["message"],
        context_refs=case.get("context_refs") or [],
        tool_metadata=DEFAULT_TOOL_METADATA,
        authorized_tool_names=case.get("authorized_tool_names") or [],
        provider=case.get("provider") or "",
    )
    failures = []
    if case.get("incident_probe"):
        from backend.agent.evals.incident import exercise as probe
        if not probe(case["incident_probe"]):
            failures.append({"field": "incident_probe", "expected": case["incident_probe"], "actual": False})
    if case.get("routine"):
        from backend.agent.evals.routine import exercise as exercise_routine
        failures.extend(exercise_routine(case, plan))
    if case.get("format_operation"):
        from backend.agent.evals.page_format import exercise
        failures.extend(exercise(case, plan))
    expected = dict(case.get("expected") or {})
    allowed = set(plan.get("allowed_tool_names") or [])
    for key, wanted in expected.items():
        if key == "allowed_contains":
            missing = sorted(set(wanted or []).difference(allowed))
            if missing:
                failures.append({"field": key, "expected": wanted, "actual": sorted(allowed), "missing": missing})
        elif key == "allowed_excludes":
            present = sorted(set(wanted or []).intersection(allowed))
            if present:
                failures.append({"field": key, "expected": wanted, "actual": sorted(allowed), "present": present})
        elif key == "domains_contains":
            actual = set(plan.get("domains") or [])
            missing = sorted(set(wanted or []).difference(actual))
            if missing:
                failures.append({"field": key, "expected": wanted, "actual": sorted(actual), "missing": missing})
        else:
            actual = _nested(plan, key)
            if actual != wanted:
                failures.append({"field": key, "expected": wanted, "actual": actual})
    return {
        "id": case["id"],
        "passed": not failures,
        "failures": failures,
        "plan": {
            "mode": plan.get("mode"),
            "domains": plan.get("domains"),
            "route": plan.get("route"),
            "execution": plan.get("execution"),
            "required_tool": plan.get("required_tool"),
            "allowed_tool_names": plan.get("allowed_tool_names"),
            "privacy": plan.get("privacy"),
            "budgets": plan.get("budgets") or {},
            "optimization": plan.get("optimization") or {},
            "interpretation": {
                "operation": (plan.get("interpretation") or {}).get("operation"),
                "confidence": (plan.get("interpretation") or {}).get("confidence"),
                "abstain": (plan.get("interpretation") or {}).get("abstain"),
                "clarification_required": (plan.get("interpretation") or {}).get("clarification_required"),
            },
        },
    }


def run_evaluations(cases: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Return score and failure details for a bounded corpus."""
    results = [evaluate_case(case) for case in cases]
    passed = sum(result["passed"] for result in results)
    total = len(results)
    return {
        "schema_version": 1,
        "suite": "universal-agent-turns",
        "passed": passed,
        "total": total,
        "score": round(passed / total, 4) if total else 0.0,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="", help="Run only one case id.")
    parser.add_argument("--compact", action="store_true", help="Omit passing case details.")
    parser.add_argument("--min-score", type=float, default=1.0, help="Minimum acceptable score (0..1).")
    parser.add_argument("--report-path", default="", help="Write the full JSON report to a file.")
    args = parser.parse_args()
    cases = load_cases()
    if args.case:
        cases = [case for case in cases if case["id"] == args.case]
        if not cases:
            raise SystemExit(f"Unknown evaluation case: {args.case}")
    report = run_evaluations(cases)
    if args.compact:
        report["results"] = [item for item in report["results"] if not item["passed"]]
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    if args.report_path:
        Path(args.report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if report["score"] >= max(0.0, min(args.min_score, 1.0)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
