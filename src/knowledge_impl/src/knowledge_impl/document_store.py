from __future__ import annotations

from typing import TYPE_CHECKING, Any

from bson import ObjectId
from knowledge_api import DocumentStore, RawDocument
from pymongo import MongoClient

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .config import MongoConfig


class MongoDocumentStore(DocumentStore):
    """Thin wrapper around MongoDB for storing raw and processed documents."""

    def __init__(self, config: MongoConfig) -> None:
        self._client: MongoClient[Any] = MongoClient(config.uri)
        self._collection = self._client[config.db_name][config.collection]

    def save_raw_page(self, document: RawDocument) -> str:
        payload = document.model_dump(exclude_none=True)
        if "id" in payload:
            payload["_id"] = payload.pop("id")
        inserted = self._collection.insert_one(payload)
        return str(inserted.inserted_id)

    def get_unprocessed_chunks(self, limit: int = 20) -> Iterable[RawDocument]:
        cursor = self._collection.find({"processed": False}).limit(limit)
        for doc in cursor:
            yield self._convert(doc)

    def mark_processed(self, document_id: str) -> None:
        self._collection.update_one({"_id": ObjectId(document_id)}, {"$set": {"processed": True}})

    def _convert(self, document: dict[str, Any]) -> RawDocument:
        return RawDocument(
            id=str(document.get("_id")),
            url=document["url"],
            content=document.get("content", ""),
            metadata=document.get("metadata", {}),
            processed=document.get("processed", False),
        )
