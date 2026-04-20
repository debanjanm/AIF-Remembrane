"""Agent chat endpoints with memory-augmented responses."""
from __future__ import annotations

from typing import Annotated, AsyncIterator, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import json
import structlog

from remembrane.agents.base import ConversationalAgent
from remembrane.api.dependencies import get_llm, get_memory_manager, verify_api_key
from remembrane.clients.openrouter import OpenRouterClient, OpenRouterError
from remembrane.memory.manager import MemoryManager
from remembrane.models.message import Message, Role

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1/agents", tags=["agents"])

Auth = Annotated[None, Depends(verify_api_key)]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    user_id: str
    run_id: Optional[str] = None
    stream: bool = False
    system_prompt: Optional[str] = None
    # Recent turns from the client's conversation buffer.
    # Format: [{"role": "user"|"assistant", "content": "..."}]
    # The agent prepends these to the LLM call so it has short-term context,
    # complementing the long-term memories retrieved from ChromaDB.
    conversation_history: list[dict] = Field(default_factory=list)


class ChatResponse(BaseModel):
    response: str
    run_id: str
    agent_id: str


class ContextRequest(BaseModel):
    query: str
    user_id: str
    run_id: Optional[str] = None
    top_k: int = Field(default=8, ge=1, le=50)


class ContextResponse(BaseModel):
    context: str
    agent_id: str
    user_id: str


def _get_agent(
    agent_id: str,
    memory_manager: MemoryManager,
    llm: OpenRouterClient,
    system_prompt: Optional[str] = None,
) -> ConversationalAgent:
    return ConversationalAgent(
        agent_id=agent_id,
        memory_manager=memory_manager,
        llm=llm,
        system_prompt=system_prompt,
    )


@router.post("/{agent_id}/chat", response_model=None)
async def agent_chat(
    agent_id: str,
    req: ChatRequest,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
    llm: OpenRouterClient = Depends(get_llm),
) -> ChatResponse | StreamingResponse:
    """Memory-augmented chat with a named agent.

    Set `stream: true` in the request body for Server-Sent Events streaming.
    """
    import uuid
    run_id = req.run_id or str(uuid.uuid4())
    agent = _get_agent(agent_id, manager, llm, req.system_prompt)

    # Convert raw dicts from the request into typed Message objects
    history: list[Message] = []
    for turn in req.conversation_history:
        try:
            history.append(Message(role=Role(turn["role"]), content=turn["content"]))
        except (KeyError, ValueError):
            continue  # skip malformed entries

    if req.stream:
        async def event_stream() -> AsyncIterator[str]:
            try:
                async for chunk in agent.stream_chat(
                    user_message=req.message,
                    user_id=req.user_id,
                    run_id=run_id,
                    conversation_history=history,
                ):
                    yield f"data: {chunk}\n\n"
                yield "data: [DONE]\n\n"
            except OpenRouterError as e:
                # Send the error as a structured SSE event so the client
                # can display it instead of seeing a broken stream.
                err = json.dumps({"error": str(e)})
                logger.error("Stream error", error=str(e), agent_id=agent_id)
                yield f"data: {err}\n\n"
                yield "data: [DONE]\n\n"
            except Exception as e:
                err = json.dumps({"error": f"Unexpected error: {e}"})
                logger.error("Unexpected stream error", error=str(e))
                yield f"data: {err}\n\n"
                yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    try:
        response = await agent.chat(
            user_message=req.message,
            user_id=req.user_id,
            run_id=run_id,
            conversation_history=history,
        )
    except OpenRouterError as e:
        from fastapi import HTTPException
        status = 429 if "rate limit" in str(e).lower() else 502
        raise HTTPException(status_code=status, detail=str(e))
    return ChatResponse(response=response, run_id=run_id, agent_id=agent_id)


@router.post("/{agent_id}/context", response_model=ContextResponse)
async def get_agent_context(
    agent_id: str,
    req: ContextRequest,
    _: Auth,
    manager: MemoryManager = Depends(get_memory_manager),
) -> ContextResponse:
    """Get the memory context that would be injected for a given query."""
    from remembrane.models.memory import MemoryScope
    scope = MemoryScope(
        user_id=req.user_id,
        agent_id=agent_id,
        run_id=req.run_id,
    )
    context = await manager.get_context(query=req.query, scope=scope, top_k=req.top_k)
    return ContextResponse(context=context, agent_id=agent_id, user_id=req.user_id)
