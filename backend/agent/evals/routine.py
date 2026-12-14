"""Public fixtures. No original text or real source identifiers are needed."""
import json
from typing import Any
from backend.domains.agent.format_commands import LANGUAGES
from backend.domains.agent.routine_commands import PHRASES, TOOLS, apply_routine_plan, parse_routine
from backend.domains.agent.routine_results import answer
from backend.domains.agent.routine_checks import family, problem

LOCAL = {**PHRASES, "math": ("Quant fan 8 + 5", "Cuánto es 8 + 5", "What is 8 + 5", "Combien font 8 + 5"),
         "tag": ("Afegeix l'etiqueta #demo", "Añade la etiqueta #demo", "Add tag #demo", "Ajoute l'étiquette #demo"),
         "tagged": ("Cerca les notes amb #demo", "Busca las notas con #demo", "Find notes tagged #demo",
                    "Cherche les notes avec #demo")}
PASSAGE = "The museum opens early on weekends and closes at seven in the evening."
# Request, example output, counterexample, expected structural signal.
CHECKS = {
    "translation": ("Tradueix al català: Visit https://example.org", "Visita https://example.org", "Visita", "routine_link"),
    "summary": ("Resumeix: " + PASSAGE, "El museu tanca a les set.", PASSAGE, "routine_copy"),
    "table": ("Fes una taula Markdown amb A i B", "| A | B |\n|---|---|\n|1|2|", "A i B", "routine_table"),
    "action": ("Canvia el títol a Demo", "Fet", "Fet", "routine_action_evidence"),
    "writing": ("Redacta una invitació", "Et convidem a la festa.", "", "routine_response"),
    "analysis": ("Analitza la diferència entre 2 i 3", "La diferència és 1.", "Error: unavailable", "routine_response"),
    "lookup": ("Cerca una nota sobre arbres", "Roures", "", "routine_response"),
    "extraction": ("Extreu la data de '1 de maig'", "1 de maig", "Internal Server Error", "routine_response"),
    "calculation": ("Calcula el doble de 8", "16", "", "routine_response"),
    "general": ("Com estàs?", "Bé!", "Error: 500", "routine_response"),
}
REFS = [{"type": "page", "id": "page:demo", "ref": "demo"}, {"type": "table", "id": "table:t", "ref": "t"}]


def sample(strategy: str, language: str, limitations: list[str] | None = None) -> dict[str, Any]:
    prefix, _, op = strategy.partition("_")
    index = LANGUAGES.index(language) if language in LANGUAGES else 0
    if prefix == "local" and op in LOCAL:
        return {"message": LOCAL[op][index], "context_refs": REFS, "routine": strategy,
                "expected": {"required_tool": TOOLS.get(op, ""), "budgets.max_model_calls": 0}}
    if prefix == "routine" and op in CHECKS:
        issue = next((s for s in limitations or [] if s in {
            "routine_json", "routine_tool", "routine_verification", "routine_response", "routine_copy",
            "routine_table", "routine_link", "routine_action_evidence"}), CHECKS[op][3])
        text = CHECKS[op][0]
        if issue == "routine_json":
            text = text.partition(":")[0].replace(" Markdown", "") + ". Només JSON."
        if issue == "routine_copy":
            text = text.partition(":")[0] + ": " + PASSAGE
        return {"message": text, "routine": strategy, "expected": {}, "context_refs": [], "check_issue": issue}
    return {}


def cases() -> list[dict[str, Any]]:
    return [{"id": f"{lang}-local-{op}", **sample("local_" + op, lang)}
            for op in LOCAL for lang in LANGUAGES] + [
        {"id": "check-" + op, **sample("routine_" + op, "ca")} for op in CHECKS] + [
        {"id": op + "-" + issue, **sample("routine_" + op, "ca", [issue])}
        for op in CHECKS for issue in ("routine_json", "routine_tool", "routine_verification", "routine_response")]


def _fixture(tool: str) -> str:
    if tool == "read_page":
        return "---\nid: demo\ntags: [demo]\n---\n# Demo\n\n- [ ] Sample\n"
    row = {"name": "Sample", "title": "Sample", "tag": "demo"}
    if tool == "query_context_table":
        return json.dumps({"source_id": "table:t", "table": {"id": "t"}, "matching_count": 1,
                           "records": [row], "has_more": False})
    if tool == "add_tags":
        return json.dumps({"id": "demo", "verified": True, "tag": "demo"})
    return json.dumps({"tables": [row]} if tool == "list_vault_tables" else [row])


def _probe(kind: str, text: str, issue: str) -> str:
    from backend.domains.agent.routine_checks import monitor
    from backend.domains.agent.routes.chat_stream_state import AgentStreamState
    state = AgentStreamState(0, 0, {}, {"mode": "conversation"}, "example", request_text=text)
    state.action_observed = issue != "routine_action_evidence"
    if issue == "routine_tool":
        state.quality_verification = {"checks": {"tool_results_successful": False}}
    elif issue == "routine_verification":
        state.quality_verification = {"status": "failed"}
    invalid = {"routine_json": "{", "routine_response": "", "routine_copy": PASSAGE,
               "routine_tool": CHECKS[kind][1], "routine_verification": CHECKS[kind][1]}.get(issue, CHECKS[kind][2])
    monitor(state, invalid, {})
    return str((state.quality_verification.get("limitations") or [""])[0])


def exercise(case: dict[str, Any], plan: dict[str, Any]) -> list[dict[str, Any]]:
    prefix, _, op = case["routine"].partition("_")
    text = case["message"]
    if prefix == "routine":
        _, valid, _, signal = CHECKS[op]
        actual = family(text, {"mode": "conversation"})
        signal = case.get("check_issue", signal)
        observed = _probe(op, text, signal)
        if signal == "routine_json":
            valid = '{"example": true}'
        if actual == op and not problem(actual, text, valid, True) and observed == signal:
            return []
        return [{"field": "structural_check", "expected": signal, "actual": observed}]
    cmd = parse_routine(text, case["context_refs"])
    if not cmd or cmd.operation != op:
        return [{"field": "operation", "expected": op, "actual": None}]
    apply_routine_plan(plan, {"operation": op, "language": cmd.language, "tools": [{"name": cmd.tool}] if cmd.tool else []})
    result = answer(cmd, _fixture(cmd.tool))
    expected = {"math": "13", "count": "· 1", "words": "· 2", "page_tags": "demo", "tag": "#demo",
                "tags": "demo", "headings": "Demo", "hello": "!", "time": ":", "date": "-"}.get(op, "Sample")
    return [] if expected in result else [{"field": "answer", "expected": expected, "actual": result}]
