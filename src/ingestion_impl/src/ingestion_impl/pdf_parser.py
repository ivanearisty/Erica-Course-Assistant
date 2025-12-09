from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from knowledge_api import DocumentStore, RawDocument
from pypdf import PdfReader

if TYPE_CHECKING:
    from collections.abc import Iterable


class PdfIngestor:
    """Split PDFs into page-level raw documents for later chunking."""

    def __init__(self, document_store: DocumentStore) -> None:
        self._store = document_store

    def ingest(self, pdf_paths: Iterable[str | Path]) -> list[str]:
        inserted: list[str] = []
        for path in pdf_paths:
            resolved = Path(path)
            reader = PdfReader(resolved.open("rb"))
            for idx, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                doc = RawDocument(
                    url=f"file://{resolved.resolve()}#page={idx + 1}",
                    content=text,
                    metadata={"page": idx + 1, "source": "pdf", "filename": resolved.name},
                )
                inserted.append(self._store.save_raw_page(doc))
        return inserted
