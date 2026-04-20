"""MemoryManager — central orchestrator for the Mem0 pipeline.

Coordinates Extract → Search → Update → Store across ChromaDB (vectors)
and Neo4j AuraDB (entity graph).
"""
from __future__ import annotations

import structlog
from typing import Optional

from remembrane.clients.chroma_client import ChromaMemoryStore
from remembrane.clients.neo4j_client import Neo4jGraphStore
from remembrane.clients.openrouter import OpenRouterClient
from remembrane.models.graph import EntityType, GraphNode, GraphRelationship
from remembrane.models.memory import Memory, MemoryScope, MemoryUpdateResult, ScoredMemory
from remembrane.models.message import Message
from remembrane.pipeline.extractor import MemoryExtractor
from remembrane.pipeline.searcher import HybridSearcher
from remembrane.pipeline.synthesizer import MemorySynthesizer
from remembrane.pipeline.updater import MemoryUpdater

logger = structlog.get_logger(__name__)


class MemoryManager:
    """Orchestrates the full Mem0 memory pipeline.

    Usage:
        manager = MemoryManager(...)
        result = await manager.add(messages, scope)
        context = await manager.get_context(query, scope)
    """

    def __init__(
        self,
        vector_store: ChromaMemoryStore,
        graph_store: Neo4jGraphStore,
        llm: OpenRouterClient,
        extractor: MemoryExtractor,
        searcher: HybridSearcher,
        updater: MemoryUpdater,
        synthesizer: MemorySynthesizer,
    ) -> None:
        self._vector = vector_store
        self._graph = graph_store
        self._llm = llm
        self._extractor = extractor
        self._searcher = searcher
        self._updater = updater
        self._synthesizer = synthesizer

    # ── Public API ─────────────────────────────────────────────────────────────

    async def add(
        self,
        messages: list[Message],
        scope: MemoryScope,
    ) -> MemoryUpdateResult:
        """Full pipeline: Extract → Search → Update/Delete → Store.

        1. Extract structured facts from the conversation
        2. Embed each fact and search for existing related memories
        3. LLM decides: ADD / UPDATE / DELETE / SKIP per fact
        4. Apply operations to ChromaDB + Neo4j
        """
        # Step 1: Extract facts
        facts = await self._extractor.extract(messages, scope)
        if not facts:
            logger.info("No facts extracted, skipping memory update", user_id=scope.user_id)
            return MemoryUpdateResult()

        # Step 2: For each extracted fact, search for related existing memories.
        # Search cross-session (drop run_id) so the updater can detect duplicates
        # and issue UPDATE/SKIP instead of storing the same fact again on every login.
        all_entity_names = list({e for fact in facts for e in fact.entities})
        combined_query = " ".join(fact.content for fact in facts)
        cross_session_scope = MemoryScope(user_id=scope.user_id, agent_id=scope.agent_id)

        existing_memories = await self._searcher.search(
            query=combined_query,
            scope=cross_session_scope,
            top_k=20,
            entity_names=all_entity_names,
        )

        # Step 3: Compute operations
        operations = await self._updater.compute_operations(facts, existing_memories)

        # Step 4: Embed new/updated memory contents before storing
        await self._embed_operations(operations, scope)

        # Step 5: Apply to vector store
        result = await self._updater.apply_operations(operations, scope)

        # Step 6: Update entity graph for newly added/updated memories
        await self._update_graph(facts, result, scope)

        return result

    async def search(
        self,
        query: str,
        scope: MemoryScope,
        top_k: int = 10,
        entity_names: Optional[list[str]] = None,
    ) -> list[ScoredMemory]:
        """Hybrid search: vector similarity + graph entity expansion."""
        return await self._searcher.search(
            query=query,
            scope=scope,
            top_k=top_k,
            entity_names=entity_names,
        )

    async def get_context(
        self,
        query: str,
        scope: MemoryScope,
        top_k: int = 10,
    ) -> str:
        """Return a formatted memory context string for agent system prompt injection.

        Searches across ALL sessions for this user+agent — not just the current
        run_id.  Memories accumulate permanently across logins; run_id is only
        used as a tag on stored memories, never as a retrieval filter here.
        """
        # Drop run_id so we recall memories from every previous session.
        recall_scope = MemoryScope(user_id=scope.user_id, agent_id=scope.agent_id)
        memories = await self.search(query=query, scope=recall_scope, top_k=top_k)
        return self._synthesizer.synthesize(memories)

    async def get_all(self, scope: MemoryScope) -> list[Memory]:
        """Return all memories for a given scope."""
        return self._searcher.get_all(scope)

    async def delete(self, memory_id: str) -> None:
        """Delete a single memory from both stores."""
        self._vector.delete([memory_id])
        await self._graph.delete_memory_node(memory_id)
        logger.info("Memory deleted", memory_id=memory_id)

    async def delete_all(self, scope: MemoryScope) -> int:
        """Delete all memories for a given scope. Returns count deleted."""
        memories = self._searcher.get_all(scope)
        count = self._vector.delete_all(scope)
        for memory in memories:
            await self._graph.delete_memory_node(memory.id)
        logger.info("All memories deleted", count=count, user_id=scope.user_id)
        return count

    async def delete_user(self, user_id: str) -> dict:
        """Delete all data for a user from both ChromaDB and Neo4j.

        Returns counts of what was removed from each store.
        """
        scope = MemoryScope(user_id=user_id)
        chroma_deleted = self._vector.delete_all(scope)
        graph_deleted  = await self._graph.delete_user_data(user_id)
        logger.info(
            "User data deleted",
            user_id=user_id,
            chroma_deleted=chroma_deleted,
            graph_deleted=graph_deleted,
        )
        return {"chroma_deleted": chroma_deleted, "graph_deleted": graph_deleted}

    async def get_memory(self, memory_id: str) -> Optional[Memory]:
        """Fetch a single memory by ID."""
        return self._vector.get_by_id(memory_id)

    # ── Private helpers ────────────────────────────────────────────────────────

    async def _embed_operations(self, operations: list, scope: MemoryScope) -> None:
        """Pre-embed fact contents for ADD/UPDATE operations."""
        from remembrane.models.memory import OperationType

        contents = []
        op_indices = []
        for i, op in enumerate(operations):
            if op.action in (OperationType.ADD, OperationType.UPDATE):
                content = op.merged_content or op.fact.content
                contents.append(content)
                op_indices.append(i)

        if not contents:
            return

        try:
            embeddings = await self._llm.embed(contents)
            for idx, embedding in zip(op_indices, embeddings):
                # Store embedding on the fact so updater can use it
                operations[idx].fact._embedding = embedding
        except Exception as e:
            logger.warning("Embedding failed, memories will be stored without embeddings", error=str(e))

    async def _update_graph(
        self,
        facts: list,
        result: MemoryUpdateResult,
        scope: MemoryScope,
    ) -> None:
        """Update Neo4j entity graph for newly stored memories."""
        try:
            # Map entity names to GraphNode objects
            all_entities: dict[str, GraphNode] = {}
            for fact in facts:
                for entity_name in fact.entities:
                    if entity_name not in all_entities:
                        entity = GraphNode(name=entity_name, entity_type=EntityType.UNKNOWN)
                        entity_id = await self._graph.upsert_entity(entity)
                        entity.id = entity_id
                        all_entities[entity_name] = entity

            # Link entities that co-occur in the same fact
            for fact in facts:
                entity_ids = [all_entities[e].id for e in fact.entities if e in all_entities]

                # Link memories to entities
                for memory_id in result.added + result.updated:
                    if entity_ids:
                        await self._graph.link_memory_to_entities(
                            memory_id=memory_id,
                            entity_ids=entity_ids,
                            user_id=scope.user_id,
                            agent_id=scope.agent_id,
                        )

                # Create RELATED_TO edges between co-occurring entities
                for i, eid1 in enumerate(entity_ids):
                    for eid2 in entity_ids[i + 1:]:
                        rel = GraphRelationship(
                            source_id=eid1,
                            target_id=eid2,
                            rel_type="RELATED_TO",
                            strength=1.0,
                        )
                        await self._graph.upsert_relationship(rel)

        except Exception as e:
            logger.warning("Graph update failed (non-fatal)", error=str(e))
