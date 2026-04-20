"""Memory update pipeline.

Given newly extracted facts and existing related memories, an LLM decides
which action to take for each fact: ADD, UPDATE, DELETE, or SKIP.
"""
from __future__ import annotations

import structlog
from datetime import datetime
from typing import Any

from remembrane.clients.chroma_client import ChromaMemoryStore
from remembrane.clients.neo4j_client import Neo4jGraphStore
from remembrane.clients.openrouter import OpenRouterClient
from remembrane.models.memory import (
    ExtractedFact,
    Memory,
    MemoryOperation,
    MemoryScope,
    MemoryUpdateResult,
    OperationType,
    ScoredMemory,
)

logger = structlog.get_logger(__name__)

_UPDATE_SYSTEM_PROMPT = """You are a memory management system for an AI agent.

Given a list of NEW FACTS extracted from a conversation and a list of EXISTING MEMORIES
that are related to those facts, determine what to do with each new fact.

For each new fact, choose exactly one action:
- ADD: This is genuinely new information — no existing memory covers it
- UPDATE: An existing memory covers the same topic but needs to be corrected or expanded
  (provide the merged/improved content)
- DELETE: This fact directly contradicts an existing memory which should now be removed
  (the new fact itself will be added as a replacement)
- SKIP: The existing memories already capture this fact — no action needed

Rules:
- Avoid redundant memories; prefer UPDATE/SKIP over ADD when possible
- When updating, write the merged content as a complete, standalone sentence
- Only mark DELETE when the new fact clearly contradicts a specific existing memory

Return ONLY valid JSON:
{
  "operations": [
    {
      "fact_index": <int>,
      "action": "ADD" | "UPDATE" | "DELETE" | "SKIP",
      "target_memory_id": "<id of existing memory to update/delete, or null>",
      "merged_content": "<improved content for UPDATE, or null>"
    }
  ]
}
"""


class MemoryUpdater:
    """Determines and applies memory operations (ADD/UPDATE/DELETE/SKIP)."""

    def __init__(
        self,
        llm: OpenRouterClient,
        vector_store: ChromaMemoryStore,
        graph_store: Neo4jGraphStore,
    ) -> None:
        self._llm = llm
        self._vector = vector_store
        self._graph = graph_store

    async def compute_operations(
        self,
        new_facts: list[ExtractedFact],
        existing_memories: list[ScoredMemory],
    ) -> list[MemoryOperation]:
        """Ask the LLM to determine what to do with each new fact."""
        if not new_facts:
            return []

        # If no existing memories, all facts are ADD
        if not existing_memories:
            return [
                MemoryOperation(action=OperationType.ADD, fact=fact)
                for fact in new_facts
            ]

        facts_text = "\n".join(
            f"[{i}] {fact.content}" for i, fact in enumerate(new_facts)
        )
        existing_text = "\n".join(
            f"[id={sm.memory.id}] {sm.memory.content}" for sm in existing_memories
        )

        prompt_content = (
            f"NEW FACTS:\n{facts_text}\n\n"
            f"EXISTING MEMORIES:\n{existing_text}\n\n"
            "Determine the operation for each new fact."
        )

        messages = [
            {"role": "system", "content": _UPDATE_SYSTEM_PROMPT},
            {"role": "user", "content": prompt_content},
        ]

        try:
            result: Any = await self._llm.complete_json(messages, temperature=0.0)
            raw_ops: list[dict] = result.get("operations", [])
        except Exception as e:
            logger.warning("Update decision failed, defaulting to ADD", error=str(e))
            return [
                MemoryOperation(action=OperationType.ADD, fact=fact)
                for fact in new_facts
            ]

        operations: list[MemoryOperation] = []
        for op in raw_ops:
            try:
                idx = int(op["fact_index"])
                if idx >= len(new_facts):
                    continue
                fact = new_facts[idx]
                action = OperationType(op["action"])
                operations.append(
                    MemoryOperation(
                        action=action,
                        fact=fact,
                        target_id=op.get("target_memory_id"),
                        merged_content=op.get("merged_content"),
                    )
                )
            except (KeyError, ValueError) as e:
                logger.debug("Skipping malformed operation", op=op, error=str(e))
                continue

        # Any facts not covered by LLM ops default to ADD
        covered_indices = {int(op["fact_index"]) for op in raw_ops if "fact_index" in op}
        for i, fact in enumerate(new_facts):
            if i not in covered_indices:
                operations.append(MemoryOperation(action=OperationType.ADD, fact=fact))

        return operations

    async def apply_operations(
        self,
        operations: list[MemoryOperation],
        scope: MemoryScope,
    ) -> MemoryUpdateResult:
        """Apply the computed operations to the vector and graph stores."""
        result = MemoryUpdateResult()

        memories_to_upsert: list[Memory] = []

        for op in operations:
            if op.action == OperationType.SKIP:
                result.skipped += 1
                continue

            if op.action == OperationType.DELETE and op.target_id:
                self._vector.delete([op.target_id])
                await self._graph.delete_memory_node(op.target_id)
                result.deleted.append(op.target_id)
                # The new fact will be added as a replacement
                new_mem = Memory.new(
                    content=op.fact.content,
                    scope=scope,
                    memory_type=op.fact.memory_type,
                    confidence=op.fact.confidence,
                )
                new_mem.metadata.updated_at = datetime.utcnow()
                new_mem.embedding = getattr(op.fact, "_embedding", None)
                memories_to_upsert.append(new_mem)
                result.added.append(new_mem.id)

            elif op.action == OperationType.UPDATE and op.target_id:
                content = op.merged_content or op.fact.content
                existing = self._vector.get_by_id(op.target_id)
                if existing:
                    existing.content = content
                    existing.metadata.updated_at = datetime.utcnow()
                    existing.metadata.confidence = op.fact.confidence
                    # Re-embed the updated content (pre-computed by _embed_operations)
                    existing.embedding = getattr(op.fact, "_embedding", None)
                    memories_to_upsert.append(existing)
                    result.updated.append(op.target_id)
                else:
                    # Target doesn't exist — treat as ADD
                    new_mem = Memory.new(
                        content=content,
                        scope=scope,
                        memory_type=op.fact.memory_type,
                        confidence=op.fact.confidence,
                    )
                    new_mem.embedding = getattr(op.fact, "_embedding", None)
                    memories_to_upsert.append(new_mem)
                    result.added.append(new_mem.id)

            elif op.action == OperationType.ADD:
                new_mem = Memory.new(
                    content=op.fact.content,
                    scope=scope,
                    memory_type=op.fact.memory_type,
                    confidence=op.fact.confidence,
                )
                # Attach pre-computed embedding (set by manager._embed_operations)
                new_mem.embedding = getattr(op.fact, "_embedding", None)
                memories_to_upsert.append(new_mem)
                result.added.append(new_mem.id)

        if memories_to_upsert:
            self._vector.upsert(memories_to_upsert)

        logger.info(
            "Memory update applied",
            added=len(result.added),
            updated=len(result.updated),
            deleted=len(result.deleted),
            skipped=result.skipped,
        )
        return result
