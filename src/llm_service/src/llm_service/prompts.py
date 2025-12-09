from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from knowledge_api import KnowledgeGraphFragment


def build_extraction_prompt(chunk: str) -> str:
    return (
        "Extract a minimal knowledge graph from the chunk below. "
        "Return a single JSON object with keys `concepts`, `resources`, `examples`, and `relations`.\n"
        "Schema:\n"
        "- concepts: [{id, title, difficulty:int (1=beginner, 2=intermediate, 3=advanced), aliases:list[str], definitions:list[str], summary?}]\n"
        "- resources: [{id, type:'pdf'|'slide'|'video'|'web', url, span?, timecodes:list[str], content?, title?}]\n"
        "- examples: [{id, concept_id, text, span?}]\n"
        "- relations: [{source, target, type:'prereq_of'|'explains'|'exemplifies'|'near_transfer', description?}]\n"
        "Rules: use only the allowed enum values above, ensure lists for aliases/definitions/timecodes, "
        "omit unknown fields, prefer concise outputs. Only return JSON.\n\n"
        f"Chunk:\n{chunk}"
    )


def build_system_prompt(neighborhood: KnowledgeGraphFragment, user_query: str) -> str:
    lines = [
        "You are Erica, an AI tutor for Introduction to AI.",
        "Use the provided knowledge graph neighborhood to answer the question.",
        "Cite concept ids and resource URLs you used.",
        "Explain from simpler concepts to harder ones.",
        (
            "If near_transfer or sibling relations appear, end with a short question that compares the two "
            "related concepts to check understanding."
        ),
        f"User question: {user_query}",
        "Knowledge graph snippets:",
    ]

    lines.extend(
        f"- Concept {concept.id}: {concept.title} | defs: {', '.join(concept.definitions)}"
        for concept in neighborhood.concepts
    )
    lines.extend(
        f"- Relation {relation.type.value}: {relation.source} -> {relation.target} ({relation.description})"
        for relation in neighborhood.relations
    )
    lines.extend(
        f"- Resource {resource.id} ({resource.type.value}): {resource.url} span={resource.span}"
        for resource in neighborhood.resources
    )
    return "\n".join(lines)
