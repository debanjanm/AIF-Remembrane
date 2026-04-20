"""Memory CRUD and search endpoints."""
from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from remembrane.api.dependencies import get_memory_manager, verify_api_key
from remembrane.memory.manager import MemoryManager
from remembrane.models.memory import MemoryScope
from remembrane.models.message import Message, Role

router = APIRouter(prefix="/v1/memories", tags=["memories"])

Auth = Annotated[None, Depends(verify_api_key)]


# ── Request / Response models ──────────────────────────────────────────────────

class MessageIn(BaseModel):
    role: str = Field(pattern="^(user|assistant|system)$")
    content: str


class AddMemoriesRequest(BaseModel):
    messages: list[MessageIn] = Field(min_length=1)
    user_id: str
    agent_id: Optional[str] = None
    run_id: Optional[str] = None


class AddMemoriesResponse(BaseModel):
    added: int
    updated: int
    deleted: int
    skipped: int
    memory_ids: list[str]


class MemoryOut(BaseModel):
    id: str
    content: str
    memory_type: str
    confidence: float
    created_at: str
    updated_at: str
    user_id: str
    agent_id: Optional[str]
    run_id: Optional[str]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    user_id: str
    agent_id: Optional[str] = None
    run_id: Optional[str] = None
    top_k: int = Field(default=10, ge=1, le=50)


class ScoredMemoryOut(MemoryOut):
    score: float


# ── Helpers ────────────────────────────────────────────────────────────────────

def _memory_to_out(memory: object) -> MemoryOut:
    from remembrane.models.memory import Memory
    m: Memory = memory  # type: ignore[assignment]
    return MemoryOut(
        id=m.id,
        content=m.content,
        memory_type=m.metadata.memory_type.value,
        confidence=m.metadata.confidence,
        created_at=m.metadata.created_at.isoformat(),
        updated_at=m.metadata.updated_at.isoformat(),
        user_id=m.metadata.scope.user_id,
        agent_id=m.metadata.scope.agent_id,
        run_id=m.metadata.scope.run_id,
    )


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("", response_model=AddMemoriesResponse, status_code=status.HTTP_201_CREATED)
async def add_memories(
    req: AddMemoriesRequest,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
) -> AddMemoriesResponse:
    """Run the full Mem0 pipeline: Extract → Search → Update → Store."""
    scope = MemoryScope(
        user_id=req.user_id,
        agent_id=req.agent_id,
        run_id=req.run_id,
    )
    messages = [
        Message(role=Role(m.role), content=m.content) for m in req.messages
    ]
    result = await manager.add(messages, scope)
    summary = result.summary()
    return AddMemoriesResponse(**summary)


@router.get("", response_model=list[MemoryOut])
async def list_memories(
    user_id: str,
    _: Auth,
    agent_id: Optional[str] = Query(default=None),
    run_id: Optional[str] = Query(default=None),
    manager: MemoryManager = Depends(get_memory_manager),
) -> list[MemoryOut]:
    """List all memories for a given scope."""
    scope = MemoryScope(user_id=user_id, agent_id=agent_id, run_id=run_id)
    memories = await manager.get_all(scope)
    return [_memory_to_out(m) for m in memories]


@router.get("/{memory_id}", response_model=MemoryOut)
async def get_memory(
    memory_id: str,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
) -> MemoryOut:
    """Fetch a single memory by ID."""
    memory = await manager.get_memory(memory_id)
    if not memory:
        raise HTTPException(status_code=404, detail=f"Memory {memory_id} not found")
    return _memory_to_out(memory)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: str,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
) -> None:
    """Delete a single memory."""
    await manager.delete(memory_id)


@router.delete("", status_code=status.HTTP_200_OK)
async def delete_all_memories(
    user_id: str,
    _: Auth,
    agent_id: Optional[str] = Query(default=None),
    run_id: Optional[str] = Query(default=None),
    manager: MemoryManager = Depends(get_memory_manager),
) -> dict:
    """Delete all memories in a scope."""
    scope = MemoryScope(user_id=user_id, agent_id=agent_id, run_id=run_id)
    count = await manager.delete_all(scope)
    return {"deleted": count}


@router.post("/search", response_model=list[ScoredMemoryOut])
async def search_memories(
    req: SearchRequest,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
) -> list[ScoredMemoryOut]:
    """Hybrid vector + graph memory search."""
    scope = MemoryScope(
        user_id=req.user_id,
        agent_id=req.agent_id,
        run_id=req.run_id,
    )
    results = await manager.search(query=req.query, scope=scope, top_k=req.top_k)
    output = []
    for sm in results:
        base = _memory_to_out(sm.memory)
        output.append(ScoredMemoryOut(**base.model_dump(), score=round(sm.score, 4)))
    return output
