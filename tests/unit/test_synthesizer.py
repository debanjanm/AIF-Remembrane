"""Unit tests for MemorySynthesizer."""
from __future__ import annotations

import pytest
from datetime import datetime

from remembrane.models.memory import Memory, MemoryMetadata, MemoryScope, MemoryType, ScoredMemory
from remembrane.pipeline.synthesizer import MemorySynthesizer


def make_scored(id: str, content: str, score: float) -> ScoredMemory:
    scope = MemoryScope(user_id="u1")
    meta = MemoryMetadata(scope=scope, memory_type=MemoryType.USER)
    return ScoredMemory(memory=Memory(id=id, content=content, metadata=meta), score=score)


def test_synthesize_empty():
    s = MemorySynthesizer()
    result = s.synthesize([])
    assert result == ""


def test_synthesize_filters_low_score():
    s = MemorySynthesizer(min_score=0.5)
    memories = [
        make_scored("1", "High relevance fact", 0.9),
        make_scored("2", "Low relevance fact", 0.2),
    ]
    result = s.synthesize(memories)
    assert "High relevance fact" in result
    assert "Low relevance fact" not in result


def test_synthesize_respects_max_memories():
    s = MemorySynthesizer(max_memories=2, min_score=0.0)
    memories = [make_scored(str(i), f"Fact {i}", 0.9 - i * 0.1) for i in range(5)]
    result = s.synthesize(memories)
    # Only 2 memories should appear
    assert result.count("Fact") == 2


def test_synthesize_includes_header():
    s = MemorySynthesizer()
    memories = [make_scored("1", "The user is a developer.", 0.9)]
    result = s.synthesize(memories)
    assert "## Relevant memories" in result
    assert "The user is a developer." in result


def test_format_for_display():
    s = MemorySynthesizer()
    memories = [make_scored("1", "Test memory", 0.85)]
    display = s.format_for_display(memories)
    assert len(display) == 1
    assert display[0]["id"] == "1"
    assert display[0]["content"] == "Test memory"
    assert display[0]["score"] == 0.85
