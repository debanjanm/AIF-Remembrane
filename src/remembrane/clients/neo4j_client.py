"""Neo4j AuraDB graph store client.

Connects to a cloud-hosted Neo4j AuraDB instance via the bolt protocol.
Manages entity nodes, memory nodes, and their relationships for structured
knowledge retrieval alongside vector search.

Graph Schema:
    Nodes:  Entity {id, name, normalized_name, entity_type}
            User   {user_id}
            Agent  {agent_id}
    Rels:   (:Memory)-[:MENTIONS]->(:Entity)
            (:Entity)-[:RELATED_TO {strength}]->(:Entity)
            (:Memory)-[:CONTRADICTS]->(:Memory)
            (:Memory)-[:UPDATES]->(:Memory)
            (:User)-[:HAS_MEMORY {memory_id, content, created_at}]->(:User)
"""
from __future__ import annotations

import structlog
from typing import Any, Optional

from neo4j import AsyncGraphDatabase, AsyncDriver

from remembrane.config.settings import Settings
from remembrane.models.graph import EntityType, GraphNode, GraphRelationship

logger = structlog.get_logger(__name__)


class Neo4jGraphStore:
    """Async Neo4j driver wrapper for entity-relationship memory graph."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._driver: Optional[AsyncDriver] = None

    async def connect(self) -> None:
        """Open the Neo4j async driver. Call at application startup."""
        logger.info(
            "Connecting to Neo4j",
            uri=self._settings.neo4j_uri,
            user=self._settings.neo4j_user,
            database=self._settings.neo4j_database,
        )
        self._driver = AsyncGraphDatabase.driver(
            self._settings.neo4j_uri,
            auth=(self._settings.neo4j_user, self._settings.neo4j_password),
            max_connection_pool_size=50,
        )
        try:
            await self._driver.verify_connectivity()
        except Exception as e:
            err_str = str(e)
            is_unauth = "Unauthorized" in err_str or "Security.Unauthorized" in err_str
            hint = (
                "Possible causes: (1) AuraDB free instance is paused — go to "
                "console.neo4j.io, find your instance, click ▶ Resume, wait 30–60 s. "
                "(2) Wrong username — AuraDB username can be 'neo4j' OR the instance ID. "
                "Run: uv run python scripts/debug_neo4j.py to probe both."
                if is_unauth else
                "Check NEO4J_URI, NEO4J_AUTH_USER and NEO4J_PASSWORD in .env"
            )
            logger.error(
                "Neo4j connection failed",
                uri=self._settings.neo4j_uri,
                user=self._settings.neo4j_user,
                error=err_str,
                hint=hint,
            )
            raise
        logger.info("Connected to Neo4j AuraDB", uri=self._settings.neo4j_uri)

    async def close(self) -> None:
        """Close the driver. Call at application shutdown."""
        if self._driver:
            await self._driver.close()
            self._driver = None

    def _drv(self) -> AsyncDriver:
        if self._driver is None:
            raise RuntimeError("Neo4jGraphStore.connect() must be called first.")
        return self._driver

    async def setup_schema(self) -> None:
        """Create indexes and constraints. Safe to call multiple times (idempotent)."""
        queries = [
            "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.id IS UNIQUE",
            "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.user_id IS UNIQUE",
            "CREATE CONSTRAINT agent_id IF NOT EXISTS FOR (a:Agent) REQUIRE a.agent_id IS UNIQUE",
            "CREATE INDEX entity_name IF NOT EXISTS FOR (e:Entity) ON (e.normalized_name)",
        ]
        async with self._drv().session() as session:
            for q in queries:
                await session.run(q)
        logger.info("Neo4j schema initialized")

    async def upsert_entity(self, entity: GraphNode) -> str:
        """Insert or update an Entity node. Returns the entity ID."""
        query = """
        MERGE (e:Entity {normalized_name: $normalized_name})
        ON CREATE SET e.id = $id, e.name = $name,
                      e.entity_type = $entity_type
        ON MATCH  SET e.entity_type = $entity_type
        RETURN e.id AS id
        """
        async with self._drv().session() as session:
            result = await session.run(
                query,
                id=entity.id,
                name=entity.name,
                normalized_name=entity.normalized_name,
                entity_type=entity.entity_type.value,
            )
            record = await result.single()
            return record["id"]  # type: ignore[index]

    async def upsert_relationship(self, rel: GraphRelationship) -> None:
        """Create or update a directed relationship between two nodes."""
        query = f"""
        MATCH (a {{id: $source_id}}), (b {{id: $target_id}})
        MERGE (a)-[r:{rel.rel_type}]->(b)
        SET r += $props
        """
        props = {**rel.properties, "strength": rel.strength}
        async with self._drv().session() as session:
            await session.run(
                query,
                source_id=rel.source_id,
                target_id=rel.target_id,
                props=props,
            )

    async def link_memory_to_entities(
        self,
        memory_id: str,
        entity_ids: list[str],
        user_id: str,
        agent_id: Optional[str] = None,
    ) -> None:
        """Create a memory node and MENTIONS relationships to entities."""
        # Ensure User node exists
        user_query = "MERGE (u:User {user_id: $user_id}) RETURN u"
        memory_query = """
        MERGE (m:MemoryRef {memory_id: $memory_id})
        ON CREATE SET m.user_id = $user_id, m.agent_id = $agent_id
        WITH m
        MATCH (u:User {user_id: $user_id})
        MERGE (u)-[:HAS_MEMORY]->(m)
        """
        mentions_query = """
        MATCH (m:MemoryRef {memory_id: $memory_id})
        MATCH (e:Entity {id: $entity_id})
        MERGE (m)-[:MENTIONS]->(e)
        """
        async with self._drv().session() as session:
            await session.run(user_query, user_id=user_id)
            await session.run(
                memory_query,
                memory_id=memory_id,
                user_id=user_id,
                agent_id=agent_id or "",
            )
            for eid in entity_ids:
                await session.run(mentions_query, memory_id=memory_id, entity_id=eid)

    async def find_related_entities(
        self,
        entity_names: list[str],
        depth: int = 2,
        user_id: Optional[str] = None,
    ) -> list[GraphNode]:
        """Traverse entity graph to find related entities within `depth` hops."""
        if not entity_names:
            return []

        normalized = [n.lower().strip() for n in entity_names]
        query = """
        MATCH (e:Entity)
        WHERE e.normalized_name IN $names
        CALL apoc.path.subgraphNodes(e, {
            relationshipFilter: 'RELATED_TO>|<RELATED_TO',
            maxLevel: $depth
        }) YIELD node
        RETURN DISTINCT node.id AS id, node.name AS name,
               node.normalized_name AS normalized_name,
               node.entity_type AS entity_type
        """
        # Fallback without APOC
        query_no_apoc = """
        MATCH (e:Entity)-[:RELATED_TO*1..2]-(related:Entity)
        WHERE e.normalized_name IN $names
        RETURN DISTINCT related.id AS id, related.name AS name,
               related.normalized_name AS normalized_name,
               related.entity_type AS entity_type
        UNION
        MATCH (e:Entity)
        WHERE e.normalized_name IN $names
        RETURN e.id AS id, e.name AS name,
               e.normalized_name AS normalized_name,
               e.entity_type AS entity_type
        """
        nodes: list[GraphNode] = []
        async with self._drv().session() as session:
            try:
                result = await session.run(query, names=normalized, depth=depth)
                records = await result.data()
            except Exception:
                result = await session.run(query_no_apoc, names=normalized)
                records = await result.data()

        for rec in records:
            try:
                etype = EntityType(rec["entity_type"])
            except ValueError:
                etype = EntityType.UNKNOWN
            nodes.append(
                GraphNode(
                    id=rec["id"],
                    name=rec["name"],
                    normalized_name=rec["normalized_name"],
                    entity_type=etype,
                )
            )
        return nodes

    async def get_entity_memory_ids(self, entity_id: str) -> list[str]:
        """Return memory IDs that mention a given entity."""
        query = """
        MATCH (m:MemoryRef)-[:MENTIONS]->(e:Entity {id: $entity_id})
        RETURN m.memory_id AS memory_id
        """
        async with self._drv().session() as session:
            result = await session.run(query, entity_id=entity_id)
            records = await result.data()
        return [r["memory_id"] for r in records]

    async def delete_memory_node(self, memory_id: str) -> None:
        """Remove a memory node and all its relationships from the graph."""
        query = """
        MATCH (m:MemoryRef {memory_id: $memory_id})
        DETACH DELETE m
        """
        async with self._drv().session() as session:
            await session.run(query, memory_id=memory_id)

    async def delete_user_data(self, user_id: str) -> int:
        """Delete a User node and all its MemoryRef nodes. Returns count of memory nodes deleted."""
        query = """
        MATCH (u:User {user_id: $user_id})
        OPTIONAL MATCH (u)-[:HAS_MEMORY]->(m:MemoryRef)
        WITH u, collect(m) AS memories
        FOREACH (m IN memories | DETACH DELETE m)
        DETACH DELETE u
        RETURN size(memories) AS deleted_count
        """
        async with self._drv().session() as session:
            result = await session.run(query, user_id=user_id)
            record = await result.single()
            return int(record["deleted_count"]) if record else 0

    async def mark_contradiction(self, old_memory_id: str, new_memory_id: str) -> None:
        """Record that new_memory_id contradicts/supersedes old_memory_id."""
        query = """
        MATCH (old:MemoryRef {memory_id: $old_id})
        MATCH (new:MemoryRef {memory_id: $new_id})
        MERGE (new)-[:CONTRADICTS]->(old)
        MERGE (new)-[:UPDATES]->(old)
        """
        async with self._drv().session() as session:
            await session.run(query, old_id=old_memory_id, new_id=new_memory_id)

    async def run_cypher(self, query: str, params: Optional[dict] = None) -> list[dict[str, Any]]:
        """Run an arbitrary Cypher query and return results as dicts."""
        async with self._drv().session() as session:
            result = await session.run(query, parameters=params or {})
            return await result.data()
