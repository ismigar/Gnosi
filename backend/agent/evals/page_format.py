"""Public, synthetic examples for testing edits without accessing a Vault."""
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from backend.domains.vault.registry.state import RegistryData

from backend.domains.agent.format_commands import COMMANDS, LANGUAGES, parse_command


def sample(operation: str, language: str) -> dict[str, Any]:
    index = LANGUAGES.index(language) if language in LANGUAGES else 0
    return {
        "message": COMMANDS[operation][index],
        "context_refs": [{"type": "page", "id": "vault-page:example", "ref": "example"}],
        "format_operation": operation,
        "expected": {"mode": "action", "route": "Brain", "required_tool": "replace_in_page",
                     "execution": "foreground", "budgets.max_model_calls": 0},
    }


def _read(path: Path) -> tuple[RegistryData, str, str, str]:
    body = path.read_text(encoding="utf-8")
    return {"id": "example"}, body, body, body


def _write(path: Path, metadata: RegistryData, body: str) -> None:
    path.write_text(body, encoding="utf-8")


def exercise(case: dict[str, Any], plan: dict[str, Any]) -> list[dict[str, Any]]:
    from backend.domains.agent.format_commands import apply_format_plan
    from backend.domains.agent.page_format import commit_format
    from backend.domains.agent.format_workflow import format_selection
    from backend.services.gnosi_ai_contributions import core_gnosi_registrations

    command = parse_command(case["message"], case["context_refs"])
    op = case["format_operation"]
    if not command or command.operation != op or command.page_id != "example":
        return [{"field": "format_command", "expected": op, "actual": None}]
    registered = [(d, h) for d, h in core_gnosi_registrations() if d.id == "core.gnosi.replace-in-page"]
    selection = format_selection(command, case["context_refs"], [h for _, h in registered],
        [{"name": "replace_in_page", "id": d.id, "confirmation": d.confirmation.value, "minimum_role": d.minimum_role}
         for d, _ in registered], ["core.gnosi-vault"])
    apply_format_plan(plan, selection)
    if selection["turn_grant_tool_names"] != ["replace_in_page"]:
        return [{"field": "format_grant", "expected": True, "actual": False}]
    op = op.removeprefix("single_")
    before = "## Heading\n\n- **A**\n- [[B]]\n"
    if op == "notes_numbered":
        before = before.replace("Heading", "Notes")
    if op == "bullet":
        before = before.replace("- **A**", "1. **A**").replace("- [[B]]", "2. [[B]]")
    heading = "## Notes" if op == "notes_numbered" else "## Heading"
    if op.startswith("h"):
        heading = "#" * int(op[1]) + " Heading"
    elif op in {"only_headings", "bold_headings", "numbered_strip"}:
        heading = "## **Heading**"
    first = "A" if op in {"only_headings", "strip", "numbered_strip"} else "**A**"
    items = f"1. {first}\n2. [[B]]" if op.startswith("numbered") or op == "notes_numbered" else f"- {first}\n- [[B]]"
    expected = f"{heading}\n\n{items}\n"
    with TemporaryDirectory(prefix="gnosi-replay-") as root:
        path = Path(root) / "example.md"
        path.write_text(before, encoding="utf-8")
        for _ in range(2):
            result = commit_format(path, command.page_id, command.operation, _read, _write)
            actual = path.read_text(encoding="utf-8")
            if not result.get("verified") or actual != expected:
                return [{"field": "verified_page_body", "expected": expected,
                         "actual": actual, "verified": bool(result.get("verified"))}]
    return []
