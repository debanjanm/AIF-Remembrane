"""Shared pytest fixtures."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from remembrane.config.settings import Settings
from remembrane.models.memory import MemoryScope


@pytest.fixture
def settings() -> Settings:
    """Return test settings with fake credentials."""
    return Settings(
        openrouter_api_key="sk-or-test-key",
        llm_model="openai/gpt-4o-mini",
        embedding_model="openai/text-embedding-3-small",
        embedding_dimensions=4,  # tiny for tests
        chroma_persist_path="/tmp/test-chroma",
        chroma_collection="test-memories",
        neo4j_uri="bolt://localhost:7687",
        neo4j_user="neo4j",
        neo4j_password="test-password",
        api_key_auth_enabled=False,
    )


@pytest.fixture
def scope() -> MemoryScope:
    return MemoryScope(user_id="test-user", agent_id="test-agent")


@pytest.fixture
def mock_llm() -> MagicMock:
    """Mock OpenRouterClient."""
    llm = MagicMock()
    llm.complete = AsyncMock(return_value="Test LLM response")
    llm.complete_json = AsyncMock(return_value={"facts": []})
    llm.embed = AsyncMock(return_value=[[0.1, 0.2, 0.3, 0.4]])
    llm.embed_one = AsyncMock(return_value=[0.1, 0.2, 0.3, 0.4])
    return llm
