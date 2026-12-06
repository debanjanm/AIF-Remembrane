"""Unit tests for ChromaMemoryStore."""
from __future__ import annotations

import pytest
from unittest.mock import ANY, MagicMock, patch

from remembrane.config.settings import Settings
from remembrane.models.memory import Memory, MemoryMetadata, MemoryScope, MemoryType


@pytest.fixture
def settings():
    return Settings(
        openrouter_api_key="test",
        chroma_persist_path="/tmp/test-chroma-unit",
        chroma_collection="test-col",
        neo4j_password="test",
    )


def make_memory(id: str = "mem-1", content: str = "Test memory") -> Memory:
    scope = MemoryScope(user_id="u1")
    meta = MemoryMetadata(scope=scope)
    return Memory(id=id, content=content, metadata=meta, embedding=[0.1, 0.2, 0.3, 0.4])


@patch("remembrane.clients.chroma_client.chromadb.PersistentClient")
def test_initialize_creates_collection(mock_chroma, settings):
    from remembrane.clients.chroma_client import ChromaMemoryStore

    mock_client = MagicMock()
    mock_chroma.return_value = mock_client

    store = ChromaMemoryStore(settings)
    store.initialize()

    mock_client.get_or_create_collection.assert_called_once_with(
        name="test-col",
        metadata={"hnsw:space": "cosine"},
        embedding_function=ANY,  # no-op: vectors come from OpenRouter, not Chroma
    )


@patch("remembrane.clients.chroma_client.chromadb.PersistentClient")
def test_upsert_calls_collection(mock_chroma, settings):
    from remembrane.clients.chroma_client import ChromaMemoryStore

    mock_collection = MagicMock()
    mock_chroma.return_value.get_or_create_collection.return_value = mock_collection

    store = ChromaMemoryStore(settings)
    store.initialize()

    mem = make_memory()
    ids = store.upsert([mem])

    assert ids == ["mem-1"]
    mock_collection.upsert.assert_called_once()


@patch("remembrane.clients.chroma_client.chromadb.PersistentClient")
def test_delete_calls_collection(mock_chroma, settings):
    from remembrane.clients.chroma_client import ChromaMemoryStore

    mock_collection = MagicMock()
    mock_chroma.return_value.get_or_create_collection.return_value = mock_collection

    store = ChromaMemoryStore(settings)
    store.initialize()
    store.delete(["mem-1", "mem-2"])

    mock_collection.delete.assert_called_once_with(ids=["mem-1", "mem-2"])


@patch("remembrane.clients.chroma_client.chromadb.PersistentClient")
def test_upsert_empty_returns_empty(mock_chroma, settings):
    from remembrane.clients.chroma_client import ChromaMemoryStore

    mock_collection = MagicMock()
    mock_chroma.return_value.get_or_create_collection.return_value = mock_collection

    store = ChromaMemoryStore(settings)
    store.initialize()
    ids = store.upsert([])

    assert ids == []
    mock_collection.upsert.assert_not_called()
