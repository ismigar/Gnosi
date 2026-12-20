"""Universal planning, verification, privacy, jobs, and evaluation tests."""

from __future__ import annotations

import json
import time

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from backend.agent import factory
from backend.agent.evals.runner import load_cases, run_evaluations
from backend.agent.turn_contract import build_turn_plan, verify_response
from backend.api import vault_routes


def test_continuous_evaluation_corpus_passes_every_case():
    report = run_evaluations(load_cases())

    assert report["total"] >= 16
    assert report["score"] == 1.0, report["results"]


def test_plan_is_enforced_as_a_narrow_request_scoped_tool_surface():
    tools = [
        {"name": "search_contacts", "effects": ["read", "personal_data"], "confirmation": "none"},
        {"name": "send_mail", "effects": ["external_write"], "confirmation": "always"},
        {"name": "delete_page", "effects": ["destructive"], "confirmation": "always"},
    ]

    plan = build_turn_plan(
        "Busca el contacte de Marta",
        mode="lookup",
        tool_metadata=tools,
        provider="mistral",
    )

    assert plan["domains"] == ["contacts"]
    assert plan["allowed_tool_names"] == ["search_contacts"]
    assert plan["privacy"]["cross_domain_reads_blocked"] is True


def test_turn_plan_exposes_bounded_mode_budget():
    conversation = build_turn_plan("Hola", mode="conversation")
    inventory = build_turn_plan(
        "Troba totes les notes sobre coaching",
        mode="inventory",
        required_tool_name="inventory_context",
    )

    assert conversation["budgets"] == {
        "timeout_seconds": 60,
        "max_model_calls": 2,
        "max_tool_calls": 0,
        "max_read_tool_results": 0,
    }
    assert inventory["budgets"]["max_tool_calls"] > 0
    assert inventory["budgets"]["max_read_tool_results"] <= inventory["budgets"]["max_tool_calls"]
    assert inventory["capability_broker"]["broker_version"] == "capability-v1"
    assert inventory["memory"] == {
        "checkpointed": True,
        "scope": "agent_session",
        "historical_tool_payloads_excluded": True,
    }


def test_filtered_row_assignment_keeps_context_reads_and_bulk_action_available():
    message = (
        'Necessito que busquis totes les entrada de la taula Cervell Digital '
        'on recurs és "El papa de mis sueños" i assignis "En revisió" al camp estat.'
    )
    authorized = factory._explicit_brain_write_tool_names(message)
    plan = factory.build_agent_turn_plan(
        message,
        context_refs=[{"id": "vault", "type": "vault", "ref": "active-vault"}],
        authorized_tool_names=authorized,
        tool_metadata=[
            {"name": "inventory_context", "effects": ["read"], "dynamic_context": True},
            {"name": "query_context_table", "effects": ["read"], "dynamic_context": True},
            {"name": "bulk_update_rows", "effects": ["bulk_write"], "confirmation": "always"},
            {"name": "delete_table", "effects": ["destructive"], "confirmation": "always"},
        ],
    )
    assert plan["mode"] == "action"
    assert plan["required_tool"] is None
    assert set(plan["allowed_tool_names"]) == {
        "inventory_context", "query_context_table", "bulk_update_rows",
    }
    assert plan["budgets"]["max_model_calls"] > 0


def test_remote_and_local_private_processing_are_distinguished():
    refs = [{"id": "page", "type": "page", "ref": "page-1"}]
    tools = [{
        "name": "read_context_source",
        "effects": ["read"],
        "confirmation": "none",
        "dynamic_context": True,
    }]

    remote = build_turn_plan(
        "Què diu aquesta nota?",
        mode="lookup",
        context_refs=refs,
        tool_metadata=tools,
        provider="mistral",
        required_tool_name="read_context_source",
    )
    local = build_turn_plan(
        "Què diu aquesta nota?",
        mode="lookup",
        context_refs=refs,
        tool_metadata=tools,
        provider="ollama",
        required_tool_name="read_context_source",
    )

    assert remote["privacy"]["classification"] == "private_remote_processing"
    assert remote["privacy"]["private_evidence_to_remote_model"] is True
    assert local["privacy"]["classification"] == "private_local_processing"
    assert local["privacy"]["private_evidence_to_remote_model"] is False


def test_deterministic_inventory_keeps_private_evidence_local_and_binds_one_tool():
    plan = build_turn_plan(
        "Busca quines notes tinc relacionades amb coaching",
        mode="inventory",
        context_refs=[{"id": "vault", "type": "vault", "ref": "active-vault"}],
        tool_metadata=[
            {"name": "inventory_context", "effects": ["read"], "dynamic_context": True},
            {"name": "read_context_source", "effects": ["read"], "dynamic_context": True},
            {"name": "search_context", "effects": ["read"], "dynamic_context": True},
        ],
        provider="mistral",
        required_tool_name="inventory_context",
    )

    assert plan["output_strategy"] == "deterministic"
    assert plan["allowed_tool_names"] == ["inventory_context"]
    assert plan["privacy"]["classification"] == "private_local_processing"
    assert plan["privacy"]["private_evidence_to_remote_model"] is False


def test_plan_preserves_required_and_authorized_tools_at_capacity():
    tools = [
        {"name": f"vault_read_{index}", "effects": ["read"], "dynamic_context": True}
        for index in range(24)
    ]
    tools.extend([
        {"name": "inventory_context", "effects": ["read"]},
        {"name": "bulk_update_rows", "effects": ["write"], "confirmation": "always"},
    ])

    plan = build_turn_plan(
        "Replace old titles in this view",
        mode="action",
        route="Brain",
        context_refs=[{"id": "table", "type": "table", "ref": "tasks"}],
        tool_metadata=tools,
        required_tool_name="inventory_context",
        authorized_tool_names=["bulk_update_rows"],
    )

    assert len(plan["allowed_tool_names"]) == 24
    assert {"inventory_context", "bulk_update_rows"} <= set(plan["allowed_tool_names"])


def test_verifier_blocks_source_dependent_answer_without_evidence():
    plan = build_turn_plan(
        "Què diu aquesta nota?",
        mode="analysis",
        context_refs=[{"id": "page", "type": "page", "ref": "page-1"}],
        provider="mistral",
        required_tool_name="read_context_source",
    )

    verified = verify_response(
        AIMessage(content="La nota defensa l'autonomia."),
        messages=[HumanMessage(content="Què diu aquesta nota?")],
        plan=plan,
    )

    assert "No puc verificar" in verified.content
    assert verified.additional_kwargs["gnosi_verification"]["status"] == "blocked"
    assert verified.additional_kwargs["gnosi_verification"]["checks"]["required_source_inspected"] is False


def test_verifier_blocks_unsupported_action_completion_claim():
    plan = build_turn_plan(
        "Envia aquest correu",
        mode="action",
        provider="mistral",
        authorized_tool_names=["send_mail"],
    )

    verified = verify_response(
        AIMessage(content="Done, the email was sent."),
        messages=[HumanMessage(content="Send this email")],
        plan=plan,
    )

    assert "No puc confirmar" in verified.content
    assert verified.additional_kwargs["gnosi_verification"]["status"] == "blocked"


def test_verifier_exposes_freshness_and_namespaced_background_job():
    freshness = {
        "status": "stale_while_revalidate",
        "age_seconds": 2_000,
        "coverage_ratio": 0.9,
        "direct_reads": 2,
        "refresh_scheduled": True,
    }
    plan = build_turn_plan(
        "Analyze all Reader articles",
        mode="analysis",
        context_refs=[{"id": "reader", "type": "internal", "ref": "reader"}],
        provider="mistral",
        required_tool_name="start_reader_context_analysis",
        authorized_tool_names=["start_reader_context_analysis"],
    )
    messages = [
        HumanMessage(content="Analyze all Reader articles"),
        ToolMessage(
            content=json.dumps({
                "job_id": "abcdef0123456789abcdef0123456789",
                "status": "running",
                "freshness": freshness,
            }),
            tool_call_id="call-1",
            name="start_reader_context_analysis",
        ),
    ]

    verified = verify_response(
        AIMessage(content="The durable analysis is running."),
        messages=messages,
        plan=plan,
    )

    metadata = verified.additional_kwargs
    assert metadata["gnosi_job"]["job_id"] == "reader:abcdef0123456789abcdef0123456789"
    assert metadata["gnosi_job"]["capabilities"]["cancel"] is True
    assert metadata["gnosi_freshness"] == freshness
    assert metadata["gnosi_explanation"]["execution"] == "background"
    assert metadata["gnosi_explanation"]["budgets"]["max_model_calls"] > 0


def test_deterministic_inventory_maps_each_claim_to_current_turn_sources(monkeypatch):
    monkeypatch.setattr(
        "backend.agent.turn_contract.canonical_vault_browser_path",
        lambda app, resource_path="": f"/@research/{app}/{resource_path}".rstrip("/"),
    )
    plan = build_turn_plan(
        "Troba totes les notes sobre coaching",
        mode="inventory",
        context_refs=[{"id": "vault", "type": "vault", "ref": "active-vault"}],
        provider="mistral",
        required_tool_name="inventory_context",
    )
    messages = [
        HumanMessage(content="Troba totes les notes sobre coaching"),
        ToolMessage(
            content=json.dumps({
                "matching_count": 2,
                "records": [
                    {"id": "note-1", "title": "Coaching values"},
                    {"id": "note-2", "title": "Executive coaching"},
                ],
            }),
            tool_call_id="call-inventory",
            name="inventory_context",
        ),
    ]

    verified = verify_response(
        AIMessage(content="He trobat 2 registres.\n1. Coaching values\n2. Executive coaching"),
        messages=messages,
        plan=plan,
    )

    citations = verified.additional_kwargs["gnosi_citations"]
    assert citations["status"] == "complete"
    assert citations["claim_count"] == 3
    assert citations["source_count"] == 3
    assert {source["href"] for source in citations["sources"]} >= {
        "/@research/knowledge/page/note-1",
        "/@research/knowledge/page/note-2",
    }
    assert verified.additional_kwargs["gnosi_verification"]["status"] == "passed"


def test_model_citation_markers_are_validated_and_removed_from_visible_text():
    plan = build_turn_plan(
        "Resumeix aquestes notes",
        mode="analysis",
        context_refs=[{"id": "vault", "type": "vault", "ref": "active-vault"}],
        provider="mistral",
        required_tool_name="search_context",
    )
    messages = [
        HumanMessage(content="Resumeix aquestes notes"),
        ToolMessage(
            content=json.dumps({
                "records": [{"id": "note-1", "title": "Coaching values"}],
            }),
            tool_call_id="call-search",
            name="search_context",
        ),
    ]

    verified = verify_response(
        AIMessage(content="La nota prioritza els valors [[cite:note-1]]."),
        messages=messages,
        plan=plan,
    )

    assert "[[cite:" not in verified.content
    assert verified.additional_kwargs["gnosi_citations"]["status"] == "complete"
    assert verified.additional_kwargs["gnosi_verification"]["checks"]["claim_citations_complete"] is True


def test_reader_durable_operations_have_deterministic_server_calls():
    start = factory._deterministic_reader_context_call(
        "start_reader_context_analysis",
        "Analitza totes les notícies per temes",
    )
    status = factory._deterministic_reader_context_call(
        "reader_context_analysis_status",
        "Com va reader:abcdef0123456789abcdef0123456789?",
    )

    assert start["args"]["language"] == "Catalan"
    assert start["args"]["request"] == "Analitza totes les notícies per temes"
    assert status["args"] == {"job_id": "abcdef0123456789abcdef0123456789"}
    receipt = factory._reader_job_response(
        json.dumps({
            "job_id": "abcdef0123456789abcdef0123456789",
            "status": "running",
        }),
        "Analitza totes les notícies per temes",
    )
    assert "reader:abcdef0123456789abcdef0123456789" in receipt
    assert "segon pla" in receipt
    failed_receipt = factory._reader_job_response(
        json.dumps({
            "job_id": "abcdef0123456789abcdef0123456789",
            "status": "failed",
        }),
        "Analitza totes les notícies per temes",
    )
    assert "no s'ha pogut iniciar" in failed_receipt
    assert "s'ha iniciat en segon pla" not in failed_receipt


def test_index_freshness_reports_age_coverage_and_nonblocking_policy(monkeypatch):
    monkeypatch.setattr(vault_routes.link_index_state, "built", True)
    monkeypatch.setattr(vault_routes.link_index_state, "build_ts", time.time() - 2_000)
    monkeypatch.setattr(vault_routes, "_current_vault_key", lambda: "")

    freshness = vault_routes.get_agent_index_freshness(
        requested_count=10,
        covered_count=8,
        direct_reads=2,
    )

    assert freshness["status"] == "stale_while_revalidate"
    assert freshness["age_seconds"] >= 1_999
    assert freshness["coverage_ratio"] == 0.8
    assert freshness["direct_reads"] == 2
    assert freshness["refresh_scheduled"] is False


def test_attached_page_editing_request_exposes_page_read_and_write_tools_without_destructive_tools():
    message = "Deixa en negreta només els títols i numera els punts."
    plan = factory.build_agent_turn_plan(
        message,
        context_refs=[
            {"id": "page:index-1", "type": "page", "ref": "index-1", "label": "Índex"},
            {"id": "table:brain", "type": "table", "ref": "brain", "label": "Cervell digital"},
        ],
        tool_metadata=[
            {"name": "read_context_source", "effects": ["read"], "dynamic_context": True},
            {"name": "read_page", "effects": ["read"]},
            {"name": "update_page", "effects": ["local_write"], "confirmation": "explicit_request"},
            {"name": "replace_in_page", "effects": ["local_write"], "confirmation": "explicit_request"},
            {"name": "append_to_page", "effects": ["local_write"], "confirmation": "explicit_request"},
            {"name": "delete_page", "effects": ["destructive"], "confirmation": "always"},
            {"name": "inventory_context", "effects": ["read"], "dynamic_context": True},
        ],
    )

    assert plan["mode"] == "action"
    assert plan["route"] == "Brain"
    assert plan["required_tool"] is None
    assert plan["budgets"]["max_tool_calls"] > 0
    assert {"read_context_source", "read_page", "update_page", "append_to_page"} <= set(
        plan["allowed_tool_names"]
    )
    tools = plan["allowed_tool_names"]
    assert tools.index("read_page") < tools.index("replace_in_page") < tools.index("update_page")
    assert "delete_page" not in plan["allowed_tool_names"]


def test_short_greeting_with_attached_page_stays_conversation_without_tools():
    plan = factory.build_agent_turn_plan(
        "Hola, bon dia",
        context_refs=[{"id": "page:index-1", "type": "page", "ref": "index-1", "label": "Índex"}],
        tool_metadata=[
            {"name": "read_page", "effects": ["read"]},
            {"name": "update_page", "effects": ["local_write"], "confirmation": "explicit_request"},
        ],
    )

    assert plan["mode"] == "conversation"
    assert plan["allowed_tool_names"] == []


def test_natural_orders_on_all_records_plan_as_action_with_confirmation_gated_vault_tools():
    prompts = (
        "Totes les notes de tipús índex aplica'ls-hi la plantilla Nota índex",
        "Totes les notes que no tenen plantilla aplica'ls-hi la plantilla Nota índex",
        "A totes les notes de filosofia posa'ls l'etiqueta filosofia",
        "Aplica la plantilla Nota índice a todas las notas de tipo índice",
        "Apply the index template to all index notes",
        "Applique le modèle Note index à toutes les notes de type index",
        "Marca totes les tasques pendents com a completades",
        "Tag every task in this table as urgent",
        "Aplica la plantilla a totes les files",
        "Actualitza totes les files sense plantilla",
        "Files sense plantilla: aplica'ls la plantilla Nota índex",
        "Busca totes les notes de filosofia i posa'ls l'etiqueta filosofia",
        "Apply the template to all notes that do not have a template",
        "Apply the template to all notes that don't have a template",
        "Tag all tasks that don't have a tag yet",
        "Applique le modèle Note index à toutes les notes qui n'ont pas de modèle",
        "Ajoute l'étiquette philosophie à toutes les notes qui ne sont pas encore étiquetées",
    )
    tools = [
        {"name": "inventory_context", "effects": ["read"], "dynamic_context": True},
        {"name": "query_context_table", "effects": ["read"], "dynamic_context": True},
        {"name": "update_page", "effects": ["local_write"], "confirmation": "explicit_request"},
        {"name": "bulk_update_rows", "effects": ["bulk_write"], "confirmation": "always"},
        {"name": "add_tags", "effects": ["local_write"], "confirmation": "explicit_request"},
        {"name": "delete_page", "effects": ["destructive"], "confirmation": "always"},
        {"name": "delete_table", "effects": ["destructive"], "confirmation": "always"},
    ]
    refs = [{"id": "table:brain", "type": "table", "ref": "brain", "label": "Cervell digital"}]

    for message in prompts:
        plan = factory.build_agent_turn_plan(
            message,
            context_refs=refs,
            tool_metadata=tools,
        )
        assert plan["mode"] == "action", message
        assert plan["required_tool"] is None, message
        assert plan["budgets"]["max_model_calls"] > 0, message
        assert {"inventory_context", "bulk_update_rows", "add_tags", "update_page"} <= set(
            plan["allowed_tool_names"]
        ), message
        assert "delete_page" not in plan["allowed_tool_names"], message
        assert "delete_table" not in plan["allowed_tool_names"], message


def test_typographic_apostrophes_do_not_authorize_denied_or_quoted_orders():
    from backend.domains.agent.write_intent import _explicit_brain_write_tool_names

    for message in (
        "Don’t apply the template X to these rows",
        "N’applique le modèle X à aucune note.",
        "‘Apply the template X to these rows’",
        "Don’t create a page",
        "You really shouldn’t apply the template X to these rows",
        "You absolutely mustn’t apply the template X to these rows",
        "For ‘Project’, don’t edit users’ records or apply the template X to these rows",
        "You aren’t allowed to apply the template X to these rows",
        "You can’t apply the template X to these rows",
        "You shouldn’t apply the template X to these rows",
        "‘For the users’ records, apply the template X to these rows’",
    ):
        assert not _explicit_brain_write_tool_names(message), message
        assert factory._request_mode(message) != "action", message


def test_questions_negations_and_quoted_verbs_do_not_trigger_action_mode():
    cases = (
        ("Quines notes tenen l'etiqueta filosofia?", "inventory"),
        ("Show me all notes with the tag philosophy", "inventory"),
        ("Quin format tenen les notes?", "inventory"),
        ("List all complete tasks", "inventory"),
        ("Mostra'm la llista completa de notes", "inventory"),
        ("Muéstrame la lista completa de notas", "inventory"),
        ("Mostra'm la taula completa", "inventory"),
        ("Mostra totes les notes amb descripció buida", "inventory"),
        ("Llista totes les notes amb plantilla buida", "inventory"),
        ("Lista todas las notas con descripción vacía", "inventory"),
        ("Liste toutes les notes avec une description vide", "inventory"),
        ("Find all notes with empty titles", "inventory"),
        ("Show me all notes with duplicate titles", "inventory"),
        ("Llista totes les tasques per completar", "inventory"),
        ("Mostra el programa del curs", "inventory"),
        ("Find the phone number of Joan", "lookup"),
        ("Find the nearest grocery store", "lookup"),
        ("Resumeix els punts clau de la nota sobre com aplicar plantilles", "analysis"),
        ("Summarize the notes on how to write clean code", "analysis"),
        ("Com puc aplicar una plantilla a totes les notes?", "lookup"),
        ("Show me how to archive email", "lookup"),
        ("Llista totes les notes de filosofia i mostra el seu format", "inventory"),
        ("List all notes and show their format", "inventory"),
        ("Find all notes and show their link", "inventory"),
        ("Liste toutes les notes qui ont un ancien format", "inventory"),
        ("Liste toutes les notes et montre le nouveau format", "inventory"),
        ("Montre toutes les notes et affiche le dernier tag", "inventory"),
        ("Abans d'aplicar la plantilla, llista totes les notes", "inventory"),
        ("Avant d'appliquer le modèle, liste toutes les notes", "inventory"),
        ("Totes les tasques per completar", "inventory"),
        ("Todas las tareas por completar", "inventory"),
        ('Mostra les entrades de la taula on recurs és "Aplica la plantilla"', "inventory"),
    )
    for message, expected in cases:
        assert factory._request_mode(message) == expected, message

    for negated in (
        "No apliquis la plantilla a totes les notes",
        "N'applique pas le modèle à toutes les notes",
        "N'applique jamais le modèle à toutes les notes",
        "N'ajoute pas d'étiquettes aux notes",
        "N'édite pas les notes",
        "Update the page, but do not actually change anything",
        "Apply the template to all notes, don't change anything",
        "Apply the template to all notes, please don't apply anything yet",
        "Applique le modèle à toutes les notes, n'applique rien encore",
        "Applique le modèle à toutes les notes, s'il vous plaît n'édite rien",
        "Applique le modèle à toutes les notes sans rien modifier",
        "Aplica la plantilla a totes les notes, sense aplicar res",
        "Aplica la plantilla a todas las notas sin aplicar cambios",
        "Apply the template to all notes without saving",
        "Apply the template to all notes. Do not actually change anything.",
        "Apply the template to all notes without modifying anything",
        "Aplica la plantilla a totes les notes, però sense tocar res",
        "Aplica la plantilla a totes les notes. No facis cap canvi realment.",
        "Aplica la plantilla a totes les notes, no apliquis res encara",
        "A totes les notes, si us plau no els posis cap etiqueta",
        "Can this agent apply a template to all notes?",
        "Can you explain how to apply a template to all notes?",
        "Em pots explicar com aplicar una plantilla a totes les notes?",
        "¿Puedes explicar cómo aplicar una plantilla a todas las notas?",
        "Peux-tu m'expliquer comment appliquer un modèle à toutes les notes ?",
        "Tell me how to apply a template to all notes",
        "Puc aplicar la plantilla a totes les notes?",
        "¿Puedo aplicar la plantilla a todas las notas?",
        "Can I apply the template to all notes?",
        "Should I apply the template to all notes?",
        "Did I apply the template to all notes?",
        "Did you apply the template to all notes?",
        "Do I need to apply the template to all notes?",
        "He d'aplicar la plantilla a totes les notes?",
        "Cal aplicar la plantilla a totes les notes?",
        "¿Debo aplicar la plantilla a todas las notas?",
        "¿Tengo que aplicar la plantilla a todas las notas?",
        "Dois-je appliquer le modèle à toutes les notes ?",
        "Faut-il appliquer le modèle à toutes les notes ?",
        "Ai-je appliqué le modèle à toutes les notes ?",
        "Est-ce que j'ai appliqué le modèle à toutes les notes ?",
        "Is it possible to apply the template to all notes?",
        "És possible aplicar la plantilla a totes les notes?",
        "¿Es posible aplicar la plantilla a todas las notas?",
        "Est-il possible d'appliquer le modèle à toutes les notes ?",
        "Est-ce que je peux appliquer le modèle à toutes les notes ?",
        "I don't know how to apply a template to all notes",
        "Hauria d'aplicar la plantilla a totes les notes?",
        "¿Debería aplicar la plantilla a todas las notas?",
        "Devrais-je appliquer le modèle à toutes les notes ?",
        "Est-ce qu'il faut appliquer le modèle à toutes les notes ?",
        "Est-ce qu'on peut appliquer le modèle à toutes les notes ?",
        "Est-ce qu'on doit appliquer le modèle à toutes les notes ?",
        "Should we apply the template to all notes?",
        "Do we need to apply the template to all notes?",
        "Did we apply the template to all notes?",
        "Would applying the template change the tags?",
        "Si on applique le modèle à toutes les notes, que se passe-t-il ?",
        "Update the notes — actually don't",
        "If I apply this template to all notes, what happens?",
        "Si j'applique le modèle à toutes les notes, que se passe-t-il ?",
    ):
        assert factory._request_mode(negated) != "action", negated
