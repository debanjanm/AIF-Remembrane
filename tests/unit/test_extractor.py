"""Unit tests for MemoryExtractor."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from remembrane.models.memory import ExtractedFact, MemoryScope, MemoryType
from remembrane.models.message import Message, Role
from remembrane.pipeline.extractor import MemoryExtractor


@pytest.fixture
def mock_llm_facts():
    llm = MagicMock()
    llm.complete_json = AsyncMock(
        return_value={
            "facts": [
                {
                    "content": "The user is a Python developer.",
                    "entities": ["Python"],
                    "confidence": 1.0,
                    "memory_type": "user",
                },
                {
                    "content": "The user works in Berlin.",
                    "entities": ["Berlin"],
                    "confidence": 0.9,
                    "memory_type": "user",
                },
            ]
        }
    )
    return llm


@pytest.mark.asyncio
async def test_extract_returns_facts(mock_llm_facts):
    extractor = MemoryExtractor(mock_llm_facts)
    scope = MemoryScope(user_id="u1")
    messages = [Message(role=Role.USER, content="I'm a Python dev in Berlin.")]

    facts = await extractor.extract(messages, scope)

    assert len(facts) == 2
    assert facts[0].content == "The user is a Python developer."
    assert facts[0].entities == ["Python"]
    assert facts[0].confidence == 1.0
    assert facts[0].memory_type == MemoryType.USER


@pytest.mark.asyncio
async def test_extract_empty_messages(mock_llm_facts):
    extractor = MemoryExtractor(mock_llm_facts)
    scope = MemoryScope(user_id="u1")

    facts = await extractor.extract([], scope)
    assert facts == []
    mock_llm_facts.complete_json.assert_not_called()


@pytest.mark.asyncio
async def test_extract_llm_failure_returns_empty():
    llm = MagicMock()
    llm.complete_json = AsyncMock(side_effect=Exception("API error"))
    extractor = MemoryExtractor(llm)
    scope = MemoryScope(user_id="u1")
    messages = [Message(role=Role.USER, content="Hello")]

    facts = await extractor.extract(messages, scope)
    assert facts == []


@pytest.mark.asyncio
async def test_extract_malformed_facts_skipped():
    llm = MagicMock()
    llm.complete_json = AsyncMock(
        return_value={
            "facts": [
                {"content": "Good fact", "entities": [], "confidence": 1.0, "memory_type": "user"},
                {"bad_key": "missing content"},  # malformed
            ]
        }
    )
    extractor = MemoryExtractor(llm)
    scope = MemoryScope(user_id="u1")
    messages = [Message(role=Role.USER, content="test")]

    facts = await extractor.extract(messages, scope)
    assert len(facts) == 1
    assert facts[0].content == "Good fact"
