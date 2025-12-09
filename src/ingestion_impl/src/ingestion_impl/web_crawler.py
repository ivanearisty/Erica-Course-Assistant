from __future__ import annotations

from typing import TYPE_CHECKING

import requests  # type: ignore[import-untyped]
from bs4 import BeautifulSoup
from knowledge_api import DocumentStore, RawDocument

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


class CourseCrawler:
    """Fetch course web pages and persist them as raw documents."""

    def __init__(self, document_store: DocumentStore, text_filter: Callable[[str], str] | None = None) -> None:
        self._store = document_store
        self._text_filter = text_filter

    def crawl(self, urls: Iterable[str]) -> list[str]:
        inserted: list[str] = []
        for url in urls:
            response = requests.get(url, timeout=15)
            response.raise_for_status()
            text = self._extract_text(response.text)
            if self._text_filter:
                text = self._text_filter(text)
            doc = RawDocument(url=url, content=text, metadata={"source": "web"})
            inserted.append(self._store.save_raw_page(doc))
        return inserted

    def _extract_text(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for script in soup(["script", "style", "noscript"]):
            script.extract()
        return soup.get_text(separator="\n", strip=True)
