"""Unit tests for MemoryUpdater."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from remembrane.models.memory import (
    ExtractedFact,
    Memory,
    MemoryMetadata,
    MemoryScope,
    MemoryType,
    OperationType,
    ScoredMemory,
)
from remembrane.pipeline.updater import MemoryUpdater


def make_scored_memory(id: str, content: str) -> ScoredMemory:
    scope = MemoryScope(user_id="u1")
    metadata = MemoryMetadata(scope=scope, memory_type=MemoryType.USER)
    memory = Memory(id=id, content=content, metadata=metadata)
    return ScoredMemory(memory=memory, score=0.9)


@pytest.mark.asyncio
async def test_compute_operations_all_add_when_no_existing():
    llm = MagicMock()
    llm.complete_json = AsyncMock()
    vector_store = MagicMock()
    graph_store = MagicMock()

    updater = MemoryUpdater(llm, vector_store, graph_store)
    facts = [
        ExtractedFact("User loves Python", ["Python"], 1.0, MemoryType.USER),
        ExtractedFact("User lives in Berlin", ["Berlin"], 0.9, MemoryType.USER),
    ]

    ops = await updater.compute_operations(facts, existing_memories=[])

    assert len(ops) == 2
    assert all(op.action == OperationType.ADD for op in ops)
    llm.complete_json.assert_not_called()  # No LLM call needed when no existing


@pytest.mark.asyncio
async def test_compute_operations_uses_llm_when_existing():
    llm = MagicMock()
    llm.complete_json = AsyncMock(
        return_value={
            "operations": [
                {
                    "fact_index": 0,
                    "action": "SKIP",
                    "target_memory_id": "mem-1",
                    "merged_content": None,
                }
            ]
        }
    )
    vector_store = MagicMock()
    graph_store = MagicMock()

    updater = MemoryUpdater(llm, vector_store, graph_store)
    facts = [ExtractedFact("User loves Python", ["Python"], 1.0, MemoryType.USER)]
    existing = [make_scored_memory("mem-1", "The user prefers Python.")]

    ops = await updater.compute_operations(facts, existing)

    assert len(ops) == 1
    assert ops[0].action == OperationType.SKIP
    llm.complete_json.assert_called_once()


@pytest.mark.asyncio
async def test_apply_operations_add():
    llm = MagicMock()
    vector_store = MagicMock()
    vector_store.upsert = MagicMock(return_value=["new-id"])
    vector_store.get_by_id = MagicMock(return_value=None)
    graph_store = MagicMock()

    updater = MemoryUpdater(llm, vector_store, graph_store)
    scope = MemoryScope(user_id="u1")
    fact = ExtractedFact("User loves Python", ["Python"], 1.0, MemoryType.USER)

    from remembrane.models.memory import MemoryOperation
    ops = [MemoryOperation(action=OperationType.ADD, fact=fact)]

    result = await updater.apply_operations(ops, scope)

    assert len(result.added) == 1
    assert result.updated == []
    assert result.deleted == []
    vector_store.upsert.assert_called_once()


@pytest.mark.asyncio
async def test_apply_operations_empty():
    updater = MemoryUpdater(MagicMock(), MagicMock(), MagicMock())
    scope = MemoryScope(user_id="u1")
    result = await updater.apply_operations([], scope)

    assert result.added == []
    assert result.updated == []
    assert result.deleted == []
    assert result.skipped == 0
