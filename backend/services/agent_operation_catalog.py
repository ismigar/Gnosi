"""Reusable methodology for application operations, published in the skill catalog."""
from __future__ import annotations

from backend.services.agent_behavior import resource as behavior_resource

from collections.abc import Iterable

from backend.models.agent_skills import CatalogOrigin, OriginType, SkillActivation, SkillDescriptor, SkillCatalogEntry

# Feature gates also define the one-time migration's exact assignment boundary.
OPERATIONS: dict[str, tuple[str, str, str]] = {
    "writing": ("ai-platform", "Writing and correction", behavior_resource('operations/writing/SKILL.md')),
    "editing": ("ai-platform", "Article formatting", behavior_resource("operations/editing/SKILL.md")),
    "reader": ("feeds-reader", "Reader analysis", behavior_resource('operations/reader/SKILL.md')),
    "podcast": ("feeds-reader", "Daily podcast", behavior_resource('operations/podcast/SKILL.md')),
    "notebook": ("grounded-notebooks", "Notebook synthesis", behavior_resource('operations/notebook/SKILL.md')),
    "literature": ("resources", "Literature assistance", behavior_resource('operations/literature/SKILL.md')),
    "mail": ("mail", "Mail assistance", behavior_resource('operations/mail/SKILL.md')),
    "social": ("social-publishing", "Social composition", behavior_resource('operations/social/SKILL.md')),
    "meeting": ("calendar", "Meeting preparation and minutes", behavior_resource('operations/meeting/SKILL.md')),
    "translation": ("translation", "Faithful translation", behavior_resource('operations/translation/SKILL.md')),
    "tables": ("ai-platform", "Table actions", behavior_resource('operations/tables/SKILL.md')),
    "knowledge": ("llm-wiki", "Knowledge connections and refinement", behavior_resource('operations/knowledge/SKILL.md')),
    "reading-review": ("llm-wiki", "Source-grounded reading review", behavior_resource('operations/reading-review/SKILL.md')),
    "capture": ("ai-platform", "Structured knowledge capture", behavior_resource('operations/capture/SKILL.md')),
    "learning": ("ai-platform", "Learn and evaluate skills", behavior_resource('operations/learning/SKILL.md')),
}


EXISTING_SKILLS = {
    "reader": "core.gnosi-reader-topic-evolution",
    "podcast": "core.gnosi-daily-briefing",
    "mail": "core.gnosi-inbox-triage",
    "meeting": "core.gnosi-meeting-preparation",
    "capture": "core.gnosi-knowledge-capture",
    "social": "core.gnosi-social-publishing",
    "translation": "core.gnosi-translation-workflow",
    "literature": "core.gnosi-literature",
    "notebook": "core.gnosi-notebooks",
}

DESCRIPTIONS = {
    "editing": "Format an article and highlight key passages while preserving the original text.",
    "writing": "Write, correct, summarize or revise prose and its style. Preserve meaning. Typed record fields and button configuration belong to tables; faithful translation belongs to translation.",
    "translation": "Translate supplied text, instructions, Markdown, Vault pages or rows into the requested language. Preserve conditions, negations, IDs and values.",
    "tables": "Calculate or select typed record field values, including numbers, booleans and options; return the exact value JSON. Configure table buttons with the exact schema and fields.",
    "knowledge": "Classify supplied notes using allowed labels, propose evidence-backed connections, or reformulate knowledge notes. Preserve exact note IDs and the requested JSON contract.",
}

OUTPUT_SIGNATURES = {"knowledge": [["classifications"]],
                     "tables": [["button_label", "button_action", "button_config"]]}

OPERATION_ROLES: dict[str, str] = {
    "writing": "allrounder",
    "editing": "worker",
    "reader": "documentalist",
    "podcast": "documentalist",
    "notebook": "documentalist",
    "literature": "documentalist",
    "mail": "administrative",
    "social": "administrative",
    "meeting": "administrative",
    "translation": "worker",
    "tables": "worker",
    "knowledge": "expert",
    "reading-review": "expert",
    "capture": "worker",
    "learning": "expert",
}


def skill_id(operation: str) -> str:
    if operation not in OPERATIONS:
        raise ValueError("unknown_agent_operation")
    return EXISTING_SKILLS.get(operation, f"core.gnosi-operation-{operation}")


def default_profile_id(operation: str) -> str:
    if operation == "editing":
        return "builtin.ai-platform.editor"
    if operation == "reading-review":
        return "builtin.llm-wiki.reviewer"
    return f"builtin.{OPERATIONS[operation][0]}.default"


def descriptors() -> list[SkillDescriptor]:
    return [SkillDescriptor(
        id=skill_id(key), version="2.0.0", name=name,
        description=DESCRIPTIONS.get(key, name), origin=CatalogOrigin(type=OriginType.CORE, id="gnosi"),
        activation=SkillActivation.EXPLICIT, instructions=instructions,
        metadata={"required_plugins": [plugin], "application_operation": key,
                  "preferred_role": OPERATION_ROLES[key],
                  "output_signatures": OUTPUT_SIGNATURES.get(key, [])},
    ) for key, (plugin, name, instructions) in OPERATIONS.items()]


def extend_descriptors(existing: Iterable[SkillDescriptor]) -> list[SkillDescriptor]:
    """Attach functional procedures to their existing chat skill identities."""
    extensions = {entry.id: entry for entry in descriptors()}
    engines = {"core.gnosi-meeting-preparation": ["core.transcribe-asset"],
               "core.gnosi-knowledge-capture": ["core.transcribe-asset", "core.recognize-asset"],
               "core.gnosi-daily-briefing": ["core.synthesize-speech"],
               "core.gnosi-literature": ["core.rank-literature"]}
    result = []
    for descriptor in existing:
        extension = extensions.pop(descriptor.id, None)
        if extension:
            descriptor = descriptor.model_copy(update={
                "instructions": descriptor.instructions + "\n\nApplication phases:\n" + extension.instructions,
                "description": extension.description if extension.metadata["application_operation"] in DESCRIPTIONS else descriptor.description,
                "metadata": {**descriptor.metadata, **extension.metadata},
                "version": "2.0.0",
                "tool_ids": list(dict.fromkeys([*descriptor.tool_ids, *engines.get(descriptor.id, [])])),
            })
        result.append(descriptor)
    return [*result, *extensions.values()]


def activate_companions(entries: Iterable[SkillCatalogEntry], active: set[str] | None) -> None:
    if active is None:
        return
    for entry in entries:
        companions = entry.descriptor.metadata.get("companion_for", [])
        if isinstance(companions, list) and active.intersection(companions):
            active.add(entry.descriptor.id)
