from __future__ import annotations

from typing import TYPE_CHECKING
from collections.abc import Sequence

import chromadb
from knowledge_api import EmbeddingRecord, VectorSearchResult, VectorStore

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .config import ChromaConfig


class ChromaVectorStore(VectorStore):
    """Chroma-backed VectorStore implementation."""

    def __init__(self, config: ChromaConfig) -> None:
        self._client = chromadb.HttpClient(host=config.host, port=config.port)
        self._collection = self._client.get_or_create_collection(name=config.collection)

    def add_embedding(self, record: EmbeddingRecord, vector: list[float] | None = None) -> None:
        self._collection.upsert(
            ids=[record.id],
            documents=[record.text],
            metadatas=[record.metadata],
            embeddings=[vector] if vector else None,  # type: ignore[arg-type]
        )

    def add_embeddings_batch(self, records: Sequence[EmbeddingRecord], vectors: list[list[float]] | None = None) -> None:
        if not records:
            return
        self._collection.upsert(
            ids=[record.id for record in records],
            documents=[record.text for record in records],
            metadatas=[record.metadata for record in records],
            embeddings=vectors if vectors else None,  # type: ignore[arg-type]
        )

    def search(self, query: str, top_k: int = 5) -> Sequence[VectorSearchResult]:
        result = self._collection.query(query_texts=[query], n_results=top_k)
        ids_field = result.get("ids")
        distances_field = result.get("distances")
        metadata_field = result.get("metadatas")

        ids: list[str] = ids_field[0] if isinstance(ids_field, list) and ids_field else []
        scores: list[float] = distances_field[0] if isinstance(distances_field, list) and distances_field else []
        raw_metadatas = metadata_field[0] if isinstance(metadata_field, list) and metadata_field else []
        metadatas: list[dict[str, object]] = [dict(meta or {}) for meta in raw_metadatas]
        matches: list[VectorSearchResult] = []
        for idx, score, metadata in zip(ids, scores, metadatas, strict=False):
            matches.append(VectorSearchResult(id=idx, score=float(score), metadata=metadata or {}))
        return matches
