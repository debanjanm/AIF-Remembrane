"""Text utilities for cleaning and chunking."""
from __future__ import annotations

import re


def clean_text(text: str) -> str:
    """Strip extra whitespace and normalize line endings."""
    text = re.sub(r"\r\n|\r", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, max_chars: int = 2000, overlap: int = 100) -> list[str]:
    """Split text into overlapping chunks for large document processing."""
    if len(text) <= max_chars:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = start + max_chars
        chunk = text[start:end]
        # Try to break at sentence boundary
        last_period = chunk.rfind(". ")
        if last_period > max_chars // 2:
            chunk = chunk[: last_period + 1]
        chunks.append(chunk.strip())
        start += len(chunk) - overlap

    return [c for c in chunks if c]


def truncate(text: str, max_chars: int = 500) -> str:
    """Truncate text to max_chars, adding ellipsis if needed."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "..."
