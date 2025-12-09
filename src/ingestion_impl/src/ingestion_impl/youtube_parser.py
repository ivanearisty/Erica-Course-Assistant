from __future__ import annotations

from logging import getLogger
from typing import TYPE_CHECKING

from knowledge_api import DocumentStore, RawDocument
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled, VideoUnavailable

if TYPE_CHECKING:
    from collections.abc import Iterable

logger = getLogger(__name__)


class YouTubeIngestor:
    """Fetch transcripts for YouTube videos and persist them as RawDocuments."""

    def __init__(self, document_store: DocumentStore, languages: Iterable[str] | None = None) -> None:
        self._store = document_store
        self._languages = list(languages) if languages else ["en"]
        self._api = YouTubeTranscriptApi()

    def ingest(self, video_ids: Iterable[str]) -> list[str]:
        inserted: list[str] = []
        for video_id in video_ids:
            transcript = self._get_transcript(video_id)
            if transcript is None:
                continue

            text = " ".join(segment["text"] for segment in transcript if segment.get("text"))
            doc = RawDocument(
                url=f"https://youtube.com/watch?v={video_id}",
                content=text,
                metadata={"source": "youtube", "video_id": video_id, "language": self._languages},
            )
            inserted.append(self._store.save_raw_page(doc))
        return inserted

    def _get_transcript(self, video_id: str) -> list[dict[str, str]] | None:
        try:
            fetched = self._api.fetch(video_id, languages=self._languages)
            return fetched.to_raw_data()
        except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as exc:
            logger.info("Skipping video %s without transcript: %s", video_id, exc)
        except Exception as exc:  # noqa: BLE001
            logger.info("Failed to fetch transcript for %s: %s", video_id, exc)
        return None
