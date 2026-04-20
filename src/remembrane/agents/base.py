"""Memory-augmented agent base classes.

BaseMemoryAgent provides the core loop:
  1. Retrieve memory context relevant to the user's query
  2. Inject memories into system prompt
  3. Call LLM for response
  4. Store new memories from this exchange (non-blocking background task)

ConversationalAgent is a ready-to-use concrete implementation.
"""
from __future__ import annotations

import asyncio
import structlog
import uuid
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional

from remembrane.clients.openrouter import OpenRouterClient
from remembrane.memory.manager import MemoryManager
from remembrane.models.memory import MemoryScope
from remembrane.models.message import Message, Role

logger = structlog.get_logger(__name__)


class BaseMemoryAgent(ABC):
    """Abstract base for any memory-augmented agent.

    Subclasses must implement `_system_prompt` and `_build_messages`.
    """

    def __init__(
        self,
        agent_id: str,
        memory_manager: MemoryManager,
        llm: OpenRouterClient,
    ) -> None:
        self.agent_id = agent_id
        self._memory = memory_manager
        self._llm = llm

    @property
    @abstractmethod
    def _system_prompt(self) -> str:
        """Base system prompt for this agent (without memory context)."""
        ...

    def _build_messages(
        self,
        user_message: str,
        memory_context: str,
        conversation_history: list[Message],
    ) -> list[dict]:
        """Construct the messages list for the LLM call."""
        system_content = self._system_prompt
        if memory_context:
            system_content = f"{system_content}\n\n{memory_context}"

        messages: list[dict] = [{"role": "system", "content": system_content}]

        # Include recent conversation history
        for msg in conversation_history[-10:]:  # sliding window of last 10 messages
            messages.append(msg.to_dict())

        messages.append({"role": "user", "content": user_message})
        return messages

    async def chat(
        self,
        user_message: str,
        user_id: str,
        run_id: Optional[str] = None,
        conversation_history: Optional[list[Message]] = None,
    ) -> str:
        """Process a user message and return a response string.

        Memory storage happens as a background task so it doesn't
        block the user-facing response.
        """
        run_id = run_id or str(uuid.uuid4())
        scope = MemoryScope(
            user_id=user_id,
            agent_id=self.agent_id,
            run_id=run_id,
        )
        history = conversation_history or []

        # 1. Retrieve relevant memories
        memory_context = await self._memory.get_context(
            query=user_message, scope=scope, top_k=8
        )

        # 2. Build LLM messages
        llm_messages = self._build_messages(user_message, memory_context, history)

        # 3. Get response
        response = await self._llm.complete(llm_messages, temperature=0.7)

        # 4. Store memories in background (non-blocking)
        exchange = [
            Message(role=Role.USER, content=user_message),
            Message(role=Role.ASSISTANT, content=response),
        ]
        asyncio.create_task(
            self._store_memories(exchange, scope),
            name=f"mem-store-{run_id}",
        )

        return response

    async def stream_chat(
        self,
        user_message: str,
        user_id: str,
        run_id: Optional[str] = None,
        conversation_history: Optional[list[Message]] = None,
    ) -> AsyncIterator[str]:
        """Process a user message and stream response chunks.

        Yields text chunks as they arrive from the LLM.
        Memory storage happens after the full response is assembled.
        """
        run_id = run_id or str(uuid.uuid4())
        scope = MemoryScope(
            user_id=user_id,
            agent_id=self.agent_id,
            run_id=run_id,
        )
        history = conversation_history or []

        memory_context = await self._memory.get_context(
            query=user_message, scope=scope, top_k=8
        )
        llm_messages = self._build_messages(user_message, memory_context, history)

        full_response = ""
        async for chunk in self._llm.stream_complete(llm_messages, temperature=0.7):
            full_response += chunk
            yield chunk

        exchange = [
            Message(role=Role.USER, content=user_message),
            Message(role=Role.ASSISTANT, content=full_response),
        ]
        asyncio.create_task(
            self._store_memories(exchange, scope),
            name=f"mem-store-stream-{run_id}",
        )

    async def _store_memories(self, messages: list[Message], scope: MemoryScope) -> None:
        """Background task: run the memory pipeline for the exchange."""
        try:
            result = await self._memory.add(messages, scope)
            logger.debug(
                "Memory stored",
                agent_id=self.agent_id,
                user_id=scope.user_id,
                **result.summary(),
            )
        except Exception as e:
            logger.error("Memory storage failed", error=str(e), agent_id=self.agent_id)


class ConversationalAgent(BaseMemoryAgent):
    """A general-purpose conversational agent with persistent memory.

    This is the default agent implementation — suitable for most use cases.
    Customize by subclassing and overriding `_system_prompt`.
    """

    _DEFAULT_SYSTEM = (
        "You are a helpful, friendly, and knowledgeable AI assistant. "
        "You have access to memories from previous conversations with this user. "
        "Use these memories to personalize your responses without being intrusive. "
        "Never explicitly say 'I remember that...' — instead, seamlessly incorporate "
        "what you know into natural, contextual responses."
    )

    def __init__(
        self,
        agent_id: str,
        memory_manager: MemoryManager,
        llm: OpenRouterClient,
        system_prompt: Optional[str] = None,
    ) -> None:
        super().__init__(agent_id=agent_id, memory_manager=memory_manager, llm=llm)
        self._custom_system = system_prompt

    @property
    def _system_prompt(self) -> str:
        return self._custom_system or self._DEFAULT_SYSTEM
