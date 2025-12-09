from __future__ import annotations

from typing import TYPE_CHECKING

from .pdf_parser import PdfIngestor
from .web_crawler import CourseCrawler
from .youtube_parser import YouTubeIngestor

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from knowledge_api import DocumentStore


class IngestionService:
    """Simple façade to ingest course assets into the configured DocumentStore."""

    def __init__(self, document_store: DocumentStore) -> None:
        self._document_store = document_store
        self._crawler = CourseCrawler(document_store)
        self._pdf_ingestor = PdfIngestor(document_store)
        self._youtube_ingestor = YouTubeIngestor(document_store)

    def ingest_web(self, urls: Iterable[str]) -> list[str]:
        """Fetch URLs, strip HTML to text, and persist as RawDocument rows."""
        return self._crawler.crawl(urls)

    def ingest_pdfs(self, pdf_paths: Iterable[str | Path]) -> list[str]:
        """Split PDFs into per-page RawDocuments and persist them."""
        return self._pdf_ingestor.ingest(pdf_paths)

    def ingest_youtube(self, video_ids: Iterable[str]) -> list[str]:
        """Fetch YouTube transcripts and persist them."""
        return self._youtube_ingestor.ingest(video_ids)
