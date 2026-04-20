"""Hybrid memory searcher.

Combines:
  1. Vector similarity search via ChromaDB
  2. Graph-based entity expansion via Neo4j

Results are merged and deduplicated by memory ID.
"""
from __future__ import annotations

import structlog
from typing import Optional

from remembrane.clients.chroma_client import ChromaMemoryStore
from remembrane.clients.neo4j_client import Neo4jGraphStore
from remembrane.clients.openrouter import OpenRouterClient
from remembrane.models.memory import Memory, MemoryScope, ScoredMemory

logger = structlog.get_logger(__name__)


class HybridSearcher:
    """Performs hybrid (vector + graph) memory search."""

    def __init__(
        self,
        vector_store: ChromaMemoryStore,
        graph_store: Neo4jGraphStore,
        llm: OpenRouterClient,
    ) -> None:
        self._vector = vector_store
        self._graph = graph_store
        self._llm = llm

    async def search(
        self,
        query: str,
        scope: MemoryScope,
        top_k: int = 10,
        entity_names: Optional[list[str]] = None,
    ) -> list[ScoredMemory]:
        """Search memories using vector similarity + graph entity expansion."""
        # 1. Embed the query
        query_embedding = await self._llm.embed_one(query)

        # 2. Vector search
        vector_results = self._vector.search(
            query_embedding=query_embedding,
            scope=scope,
            top_k=top_k,
        )

        # 3. Graph entity expansion (if entity names provided)
        graph_memory_ids: set[str] = set()
        if entity_names:
            try:
                related_entities = await self._graph.find_related_entities(
                    entity_names=entity_names,
                    depth=2,
                    user_id=scope.user_id,
                )
                for entity in related_entities:
                    ids = await self._graph.get_entity_memory_ids(entity.id)
                    graph_memory_ids.update(ids)
            except Exception as e:
                logger.warning("Graph search failed, using vector only", error=str(e))

        # 4. Fetch graph-expanded memories not already in vector results
        seen_ids = {sm.memory.id for sm in vector_results}
        extra_memories: list[ScoredMemory] = []

        for mid in graph_memory_ids:
            if mid in seen_ids:
                continue
            memory = self._vector.get_by_id(mid)
            if memory:
                # Assign a lower base score for graph-expanded results
                extra_memories.append(ScoredMemory(memory=memory, score=0.5))
                seen_ids.add(mid)

        # 5. Merge and sort by score
        all_results = vector_results + extra_memories
        all_results.sort(key=lambda x: x.score, reverse=True)
        return all_results[:top_k]

    async def search_by_embedding(
        self,
        embedding: list[float],
        scope: MemoryScope,
        top_k: int = 10,
    ) -> list[ScoredMemory]:
        """Search using a pre-computed embedding (avoids re-embedding)."""
        return self._vector.search(
            query_embedding=embedding,
            scope=scope,
            top_k=top_k,
        )

    def get_all(self, scope: MemoryScope) -> list[Memory]:
        """Return all memories for a scope (for listing/export)."""
        return self._vector.get_all(scope)
