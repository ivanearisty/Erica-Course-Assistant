from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ResourceType(str, Enum):
    PDF = "pdf"
    SLIDE = "slide"
    VIDEO = "video"
    WEB = "web"


class RelationType(str, Enum):
    PREREQ_OF = "prereq_of"
    EXPLAINS = "explains"
    EXEMPLIFIES = "exemplifies"
    NEAR_TRANSFER = "near_transfer"


class Concept(BaseModel):
    id: str
    title: str
    difficulty: int | None = None
    aliases: list[str] = Field(default_factory=list)
    definitions: list[str] = Field(default_factory=list)
    summary: str | None = None


class Resource(BaseModel):
    id: str
    type: ResourceType
    url: str
    content: str | None = None
    span: str | None = None
    timecodes: list[str] = Field(default_factory=list)
    title: str | None = None


class Example(BaseModel):
    id: str
    concept_id: str
    text: str
    span: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Relation(BaseModel):
    source: str
    target: str
    type: RelationType
    description: str | None = None
    weight: float | None = None
    data: dict[str, Any] = Field(default_factory=dict)


GraphNode = Concept | Resource | Example


class KnowledgeGraph(BaseModel):
    concepts: list[Concept] = Field(default_factory=list)
    resources: list[Resource] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)


class KnowledgeGraphFragment(KnowledgeGraph):
    anchor_concept: str | None = None


class RawDocument(BaseModel):
    id: str | None = None
    url: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    processed: bool = False


class VectorSearchResult(BaseModel):
    id: str
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class EmbeddingRecord(BaseModel):
    id: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
