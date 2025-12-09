from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator


def chunk_text(text: str, max_tokens: int = 512, overlap: int = 64) -> Iterator[str]:
    """Rough text chunker based on whitespace token counting.
    Keeps a small overlap to preserve context for downstream extraction.
    """
    if max_tokens <= overlap:
        msg = "max_tokens must be larger than overlap"
        raise ValueError(msg)

    tokens = text.split()
    start = 0
    total = len(tokens)
    while start < total:
        end = min(total, start + max_tokens)
        yield " ".join(tokens[start:end])
        if end == total:
            break  # avoid infinite loop when the final slice is smaller than overlap
        start = end - overlap


def chunk_many(texts: Iterable[str], max_tokens: int = 512, overlap: int = 64) -> Iterator[str]:
    """Chunk multiple text inputs sequentially."""
    for text in texts:
        yield from chunk_text(text, max_tokens=max_tokens, overlap=overlap)
