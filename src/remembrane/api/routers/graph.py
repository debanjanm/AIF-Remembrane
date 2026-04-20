"""Graph inspection endpoints for Neo4j node/edge data."""
from __future__ import annotations

from typing import Annotated, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from remembrane.api.dependencies import get_graph_store, get_memory_manager, verify_api_key
from remembrane.clients.neo4j_client import Neo4jGraphStore
from remembrane.memory.manager import MemoryManager

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1", tags=["graph"])

Auth = Annotated[None, Depends(verify_api_key)]


# ── Response models ────────────────────────────────────────────────────────────

class GraphStats(BaseModel):
    entities: int
    memories: int
    relationships: int
    users: int

class GraphNode(BaseModel):
    id: str
    label: str
    node_type: str        # "User", "Memory", "Entity"
    entity_type: str = "" # for Entity nodes: PERSON, TOPIC, etc.
    content: str = ""     # for Memory nodes: memory content


class GraphEdge(BaseModel):
    source: str
    target: str
    rel_type: str
    strength: float = 1.0


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    stats: dict


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/users", response_model=list[str])
async def list_users(
    _: Auth,
    store: Neo4jGraphStore = Depends(get_graph_store),
) -> list[str]:
    """Return a sorted list of all user_id strings from the graph."""
    cypher = "MATCH (u:User) RETURN u.user_id AS user_id ORDER BY u.user_id"
    try:
        records = await store.run_cypher(cypher)
    except Exception as exc:
        logger.error("Neo4j error listing users", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Graph store unavailable",
        ) from exc
    return [r["user_id"] for r in records if r.get("user_id")]


class DeleteUserResponse(BaseModel):
    user_id: str
    chroma_deleted: int
    graph_deleted: int


@router.delete("/users/{user_id}", response_model=DeleteUserResponse)
async def delete_user(
    user_id: str,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
) -> DeleteUserResponse:
    """Permanently delete all memories and graph data for a user."""
    try:
        result = await manager.delete_user(user_id)
        return DeleteUserResponse(
            user_id=user_id,
            chroma_deleted=result["chroma_deleted"],
            graph_deleted=result["graph_deleted"],
        )
    except Exception as exc:
        logger.error("Error deleting user data", user_id=user_id, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to delete user data: {exc}",
        ) from exc


@router.get("/graph/stats", response_model=GraphStats)
async def get_graph_stats(
    _: Auth,
    store: Neo4jGraphStore = Depends(get_graph_store),
) -> GraphStats:
    """Return global node/relationship counts from Neo4j."""
    try:
        q = """
        CALL {
            MATCH (e:Entity)   RETURN count(e) AS entities
        }
        CALL {
            MATCH (m:MemoryRef) RETURN count(m) AS memories
        }
        CALL {
            MATCH (u:User)      RETURN count(u) AS users
        }
        CALL {
            MATCH ()-[r]->()    RETURN count(r) AS relationships
        }
        RETURN entities, memories, users, relationships
        """
        rows = await store.run_cypher(q)
        if rows:
            r = rows[0]
            return GraphStats(
                entities=int(r.get("entities") or 0),
                memories=int(r.get("memories") or 0),
                relationships=int(r.get("relationships") or 0),
                users=int(r.get("users") or 0),
            )
        return GraphStats(entities=0, memories=0, relationships=0, users=0)
    except Exception as exc:
        logger.error("Neo4j error fetching graph stats", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Graph store unavailable",
        ) from exc


@router.get("/graph", response_model=GraphResponse)
async def get_graph(
    _: Auth,
    user_id: str = Query(..., description="User whose memory graph to return"),
    agent_id: Optional[str] = Query(None, description="Optional agent filter"),
    store: Neo4jGraphStore = Depends(get_graph_store),
) -> GraphResponse:
    """Return the node/edge graph for a user's memories and entities."""
    try:
        return await _build_graph(store, user_id, agent_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Neo4j error building graph", user_id=user_id, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Graph store unavailable",
        ) from exc


# ── Internal graph assembly ────────────────────────────────────────────────────

async def _build_graph(
    store: Neo4jGraphStore,
    user_id: str,
    agent_id: Optional[str],
) -> GraphResponse:
    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []

    # Q1: Memory nodes for this user (optionally filtered by agent)
    q1 = """
    MATCH (u:User {user_id: $user_id})-[:HAS_MEMORY]->(m:MemoryRef)
    RETURN m.memory_id AS memory_id, m.agent_id AS agent_id, m.content AS content
    """
    params_q1: dict = {"user_id": user_id}
    memory_records = await store.run_cypher(q1, params_q1)

    # Apply agent_id filter in Python (avoids conditional Cypher complexity)
    if agent_id is not None:
        memory_records = [r for r in memory_records if r.get("agent_id") == agent_id]

    # Empty graph — return gracefully
    if not memory_records:
        return GraphResponse(
            nodes=[],
            edges=[],
            stats={"users": 0, "memories": 0, "entities": 0, "relationships": 0},
        )

    # Always include the User node
    user_node_id = f"user:{user_id}"
    nodes[user_node_id] = GraphNode(
        id=user_node_id,
        label=user_id,
        node_type="User",
    )

    memory_ids: list[str] = []
    for rec in memory_records:
        mid = rec["memory_id"]
        if not mid:
            continue
        memory_ids.append(mid)
        mem_node_id = f"mem:{mid}"
        short_label = (mid[:8] + "…") if len(mid) > 8 else mid
        content = rec.get("content") or ""
        nodes[mem_node_id] = GraphNode(
            id=mem_node_id,
            label=short_label,
            node_type="Memory",
            content=content,
        )
        edges.append(GraphEdge(
            source=user_node_id,
            target=mem_node_id,
            rel_type="HAS_MEMORY",
        ))

    if not memory_ids:
        return GraphResponse(
            nodes=list(nodes.values()),
            edges=edges,
            stats={"users": 1, "memories": 0, "entities": 0, "relationships": 0},
        )

    # Q2: Entities reachable via MENTIONS
    q2 = """
    MATCH (m:MemoryRef)-[:MENTIONS]->(e:Entity)
    WHERE m.memory_id IN $memory_ids
    RETURN m.memory_id AS memory_id, e.id AS entity_id,
           e.name AS entity_name, e.entity_type AS entity_type
    """
    entity_records = await store.run_cypher(q2, {"memory_ids": memory_ids})

    entity_ids: list[str] = []
    for rec in entity_records:
        eid = rec.get("entity_id")
        if not eid:
            continue
        ent_node_id = f"ent:{eid}"
        if eid not in entity_ids:
            entity_ids.append(eid)
        if ent_node_id not in nodes:
            nodes[ent_node_id] = GraphNode(
                id=ent_node_id,
                label=rec.get("entity_name") or eid,
                node_type="Entity",
                entity_type=rec.get("entity_type") or "",
            )
        mem_node_id = f"mem:{rec['memory_id']}"
        edges.append(GraphEdge(
            source=mem_node_id,
            target=ent_node_id,
            rel_type="MENTIONS",
        ))

    # Q3: RELATED_TO edges between entities
    if entity_ids:
        q3 = """
        MATCH (a:Entity)-[r:RELATED_TO]->(b:Entity)
        WHERE a.id IN $entity_ids AND b.id IN $entity_ids
        RETURN a.id AS source, b.id AS target, r.strength AS strength
        """
        rel_records = await store.run_cypher(q3, {"entity_ids": entity_ids})
        for rec in rel_records:
            edges.append(GraphEdge(
                source=f"ent:{rec['source']}",
                target=f"ent:{rec['target']}",
                rel_type="RELATED_TO",
                strength=float(rec.get("strength") or 1.0),
            ))

    # Build stats
    node_list = list(nodes.values())
    stats = {
        "users": sum(1 for n in node_list if n.node_type == "User"),
        "memories": sum(1 for n in node_list if n.node_type == "Memory"),
        "entities": sum(1 for n in node_list if n.node_type == "Entity"),
        "relationships": len(edges),
    }

    return GraphResponse(nodes=node_list, edges=edges, stats=stats)
