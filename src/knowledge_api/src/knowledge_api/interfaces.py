from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from .models import (
        EmbeddingRecord,
        GraphNode,
        KnowledgeGraphFragment,
        RawDocument,
        Relation,
        VectorSearchResult,
    )


class GraphStore(Protocol):
    def add_node(self, node: GraphNode) -> None:
        ...

    def add_edge(self, relation: Relation) -> None:
        ...

    def add_nodes_batch(self, nodes: Sequence[GraphNode]) -> None:
        ...

    def add_edges_batch(self, relations: Sequence[Relation]) -> None:
        ...

    def get_neighborhood(self, concept_id: str, depth: int = 1) -> KnowledgeGraphFragment:
        ...


class VectorStore(Protocol):
    def add_embedding(self, record: EmbeddingRecord, vector: list[float] | None = None) -> None:
        ...

    def add_embeddings_batch(self, records: Sequence[EmbeddingRecord], vectors: list[list[float]] | None = None) -> None:
        ...

    def search(self, query: str, top_k: int = 5) -> Sequence[VectorSearchResult]:
        ...


class DocumentStore(Protocol):
    def save_raw_page(self, document: RawDocument) -> str:
        ...

    def get_unprocessed_chunks(self, limit: int = 20) -> Iterable[RawDocument]:
        ...

    def mark_processed(self, document_id: str) -> None:
        ...
