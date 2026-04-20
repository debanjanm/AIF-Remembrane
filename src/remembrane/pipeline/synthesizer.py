"""Memory synthesizer.

Formats retrieved memories into a concise context string for injection
into an agent's system prompt. Ranked by relevance score, then recency.
"""
from __future__ import annotations

from datetime import datetime

from remembrane.models.memory import ScoredMemory


_CONTEXT_HEADER = "## Relevant memories about this user\n"
_NO_MEMORIES = ""  # Return empty string when no memories — don't clutter the prompt


class MemorySynthesizer:
    """Formats scored memories into an LLM-injectable context block."""

    def __init__(
        self,
        max_memories: int = 10,
        min_score: float = 0.4,
    ) -> None:
        self._max_memories = max_memories
        self._min_score = min_score

    def synthesize(self, scored_memories: list[ScoredMemory]) -> str:
        """Return a formatted context string from a list of scored memories."""
        if not scored_memories:
            return _NO_MEMORIES

        # Filter by minimum relevance score
        filtered = [sm for sm in scored_memories if sm.score >= self._min_score]
        if not filtered:
            return _NO_MEMORIES

        # Sort: primary by score (desc), secondary by recency (desc)
        sorted_memories = sorted(
            filtered,
            key=lambda sm: (
                round(sm.score, 1),           # bucket by 0.1 score increments
                sm.memory.metadata.updated_at or datetime.min,
            ),
            reverse=True,
        )

        top = sorted_memories[: self._max_memories]
        lines = [_CONTEXT_HEADER]
        for i, sm in enumerate(top, 1):
            lines.append(f"{i}. {sm.memory.content}")

        return "\n".join(lines)

    def format_for_display(self, scored_memories: list[ScoredMemory]) -> list[dict]:
        """Return memories as a list of dicts for API responses."""
        return [
            {
                "id": sm.memory.id,
                "content": sm.memory.content,
                "score": round(sm.score, 4),
                "memory_type": sm.memory.metadata.memory_type.value,
                "created_at": sm.memory.metadata.created_at.isoformat(),
                "updated_at": sm.memory.metadata.updated_at.isoformat(),
            }
            for sm in scored_memories
        ]
