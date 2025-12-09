from __future__ import annotations

import os
from dataclasses import dataclass
from logging import getLogger
from typing import Annotated

from chromadb import __settings, errors as chroma_errors
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from knowledge_api import KnowledgeGraphFragment, Relation, RelationType
from knowledge_impl import (
    ChromaConfig,
    ChromaVectorStore,
    MongoConfig,
    MongoDocumentStore,
    Neo4jConfig,
    Neo4jGraphStore,
)
from llm_service import OpenRouterClient, build_system_prompt
from neo4j.exceptions import Neo4jError, ServiceUnavailable
from pydantic import BaseModel
from pymongo.errors import PyMongoError

logger = getLogger(__name__)

MAX_NEIGHBOR_DEGREE = 25


@dataclass
class Settings:
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str
    mongo_uri: str
    mongo_db: str
    mongo_collection: str
    chroma_host: str
    chroma_port: int
    chroma_collection: str
    openrouter_api_key: str | None
    openrouter_base_url: str
    openrouter_model: str

    @classmethod
    def load(cls) -> Settings:
        return cls(
            neo4j_uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            neo4j_user=os.getenv("NEO4J_USER", "neo4j"),
            neo4j_password=os.getenv("NEO4J_PASSWORD", "please_change_me"),
            mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27017"),
            mongo_db=os.getenv("MONGO_DB", "erica"),
            mongo_collection=os.getenv("MONGO_COLLECTION", "raw_documents"),
            chroma_host=os.getenv("CHROMA_HOST", "localhost"),
            chroma_port=int(os.getenv("CHROMA_PORT", "8000")),
            chroma_collection=os.getenv("CHROMA_COLLECTION", "concepts"),
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY"),
            openrouter_base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            openrouter_model=os.getenv("OPENROUTER_MODEL", "qwen/qwen-2.5-72b-instruct"),
        )

@dataclass
class SeenState:
    concepts: set[str]
    resources: set[str]
    examples: set[str]
    relations: set[tuple[str, str, RelationType]]


settings = Settings.load()

try:
    graph_store: Neo4jGraphStore | None = Neo4jGraphStore(
        Neo4jConfig(uri=settings.neo4j_uri, user=settings.neo4j_user, password=settings.neo4j_password),
    )
except (Neo4jError, ServiceUnavailable) as exc:
    logger.warning("Neo4j unavailable: %s", exc)
    graph_store = None

try:
    vector_store: ChromaVectorStore | None = ChromaVectorStore(
        ChromaConfig(host=settings.chroma_host, port=settings.chroma_port, collection=settings.chroma_collection),
    )
except chroma_errors.ChromaError as exc:
    logger.warning("Chroma unavailable: %s", exc)
    vector_store = None

try:
    document_store: MongoDocumentStore | None = MongoDocumentStore(
        MongoConfig(uri=settings.mongo_uri, db_name=settings.mongo_db, collection=settings.mongo_collection),
    )
except PyMongoError as exc:
    logger.warning("Mongo unavailable: %s", exc)
    document_store = None

llm_client = OpenRouterClient(
    api_key=settings.openrouter_api_key or "",
    model=settings.openrouter_model,
    base_url=settings.openrouter_base_url,
)

app = FastAPI(title="Erica API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    messages: list[ChatMessage]
    stream: bool | None = False


class ChatChoice(BaseModel):
    message: ChatMessage
    finish_reason: str | None = None


class ChatCompletionResponse(BaseModel):
    choices: list[ChatChoice]
    system_prompt: str
    nodes_used: list[str]
    resources_used: list[str]


def get_settings() -> Settings:
    return settings

@app.get("/v1/models")
def list_models(cfg: Annotated[Settings, Depends(get_settings)]) -> dict:
    model_id = cfg.openrouter_model or "model-not-configured"
    return {"object": "list", "data": [{"id": model_id, "object": "model"}]}


def _build_neighborhood_from_query(user_query: str) -> KnowledgeGraphFragment:
    concept_ids = _search_concept_ids(user_query)
    if not concept_ids or graph_store is None:
        return KnowledgeGraphFragment(anchor_concept=None)

    merged = KnowledgeGraphFragment(anchor_concept=concept_ids[0])
    seen = SeenState(concepts=set(), resources=set(), examples=set(), relations=set())

    for concept_id in concept_ids[:3]:
        fragment = _get_fragment(concept_id)
        if fragment is None:
            continue
        _merge_fragment(merged, fragment, seen)

    return merged


def _search_concept_ids(user_query: str) -> list[str]:
    if vector_store is None:
        return []
    try:
        matches = vector_store.search(user_query, top_k=5)
    except chroma_errors.ChromaError as exc:
        logger.warning("Vector search failed: %s", exc)
        return []

    concept_ids: list[str] = []
    for match in matches:
        concept_id = match.metadata.get("concept_id", match.id)
        if concept_id not in concept_ids:
            concept_ids.append(concept_id)
    return concept_ids


def _get_fragment(concept_id: str) -> KnowledgeGraphFragment | None:
    if graph_store is None:
        return None
    try:
        return graph_store.get_neighborhood(concept_id, depth=1)
    except Neo4jError as exc:
        logger.warning("Neo4j lookup failed for %s: %s", concept_id, exc)
    except ServiceUnavailable as exc:
        logger.warning("Neo4j service unavailable during lookup for %s: %s", concept_id, exc)
    return None


def _keep_node(node_id: str, anchor: str | None, degree_map: dict[str, int]) -> bool:
    if node_id == anchor:
        return True
    return degree_map.get(node_id, 0) <= MAX_NEIGHBOR_DEGREE


def _merge_fragment(merged: KnowledgeGraphFragment, fragment: KnowledgeGraphFragment, seen: SeenState) -> None:
    degree_map = _compute_degree(fragment.relations)

    for concept in fragment.concepts:
        if concept.id in seen.concepts or not _keep_node(concept.id, fragment.anchor_concept, degree_map):
            continue
        merged.concepts.append(concept)
        seen.concepts.add(concept.id)

    for resource in fragment.resources:
        if resource.id in seen.resources or not _keep_node(resource.id, fragment.anchor_concept, degree_map):
            continue
        merged.resources.append(resource)
        seen.resources.add(resource.id)

    for example in fragment.examples:
        if example.id in seen.examples or not _keep_node(example.id, fragment.anchor_concept, degree_map):
            continue
        merged.examples.append(example)
        seen.examples.add(example.id)

    for relation in fragment.relations:
        if not (
            _keep_node(relation.source, fragment.anchor_concept, degree_map)
            and _keep_node(relation.target, fragment.anchor_concept, degree_map)
        ):
            continue
        key = (relation.source, relation.target, relation.type)
        if key in seen.relations:
            continue
        merged.relations.append(relation)
        seen.relations.add(key)


def _compute_degree(relations: list[Relation]) -> dict[str, int]:
    degree: dict[str, int] = {}
    for rel in relations:
        degree[rel.source] = degree.get(rel.source, 0) + 1
        degree[rel.target] = degree.get(rel.target, 0) + 1
    return degree


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
def chat_completions(request: ChatCompletionRequest, cfg: Annotated[Settings, Depends(get_settings)]) -> ChatCompletionResponse:
    user_message = next((m.content for m in reversed(request.messages) if m.role == "user"), None)
    if not user_message:
        raise HTTPException(status_code=400, detail="user message required")

    neighborhood = _build_neighborhood_from_query(user_message)
    system_prompt = build_system_prompt(neighborhood, user_query=user_message)

    if not cfg.openrouter_api_key:
        fallback = (
            "OpenRouter API key not configured. Configure OPENROUTER_API_KEY to enable generation.\n"
            f"System prompt preview:\n{system_prompt}"
        )
        return ChatCompletionResponse(
            choices=[ChatChoice(message=ChatMessage(role="assistant", content=fallback), finish_reason="stop")],
            system_prompt=system_prompt,
            nodes_used=[concept.id for concept in neighborhood.concepts],
            resources_used=[resource.url for resource in neighborhood.resources],
        )

    try:
        raw = llm_client.chat(system_prompt, messages=[{"role": "user", "content": user_message}], temperature=0.1)
        content = raw["choices"][0]["message"]["content"]
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM request failed: {exc}") from exc

    nodes_used = [concept.id for concept in neighborhood.concepts]
    resources_used = [resource.url for resource in neighborhood.resources]
    annotated = f"{content}\n\nNodes used: {nodes_used}\nResources: {resources_used}"

    return ChatCompletionResponse(
        choices=[ChatChoice(message=ChatMessage(role="assistant", content=annotated), finish_reason="stop")],
        system_prompt=system_prompt,
        nodes_used=nodes_used,
        resources_used=resources_used,
    )
