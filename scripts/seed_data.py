#!/usr/bin/env python
"""Seed demo memories for development and testing.

Simulates a multi-turn conversation and runs the full pipeline.
Run after setup_db.py:
    uv run python scripts/seed_data.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from remembrane.api.dependencies import build_memory_manager
from remembrane.config.settings import Settings
from remembrane.models.memory import MemoryScope
from remembrane.models.message import Message, Role


DEMO_CONVERSATION = [
    Message(role=Role.USER, content="Hi! I'm Alex, a senior ML engineer at a fintech startup in London."),
    Message(role=Role.ASSISTANT, content="Nice to meet you, Alex! What brings you here today?"),
    Message(role=Role.USER, content="I mainly work with Python, PyTorch, and I love building RAG systems."),
    Message(role=Role.ASSISTANT, content="Great stack! Any specific areas you're focused on?"),
    Message(role=Role.USER, content="Lately I've been obsessed with long-term memory for AI agents. I hate how LLMs forget everything."),
    Message(role=Role.ASSISTANT, content="That's exactly what systems like Mem0 are solving!"),
    Message(role=Role.USER, content="Yes! I also have a dog named Pixel and I love hiking on weekends."),
]

DEMO_USER_ID = "demo-user-alex"
DEMO_AGENT_ID = "assistant"


async def main() -> None:
    print("AIF-Remembrane — Seed Demo Data")
    print("=" * 40)

    settings = Settings()
    llm, vector_store, graph_store, manager = build_memory_manager(settings)

    vector_store.initialize()
    await graph_store.connect()
    await graph_store.setup_schema()

    async with llm:
        scope = MemoryScope(user_id=DEMO_USER_ID, agent_id=DEMO_AGENT_ID)

        print(f"\nRunning memory pipeline for user: {DEMO_USER_ID}")
        result = await manager.add(DEMO_CONVERSATION, scope)
        summary = result.summary()

        print(f"  Added  : {summary['added']} memories")
        print(f"  Updated: {summary['updated']} memories")
        print(f"  Deleted: {summary['deleted']} memories")
        print(f"  Skipped: {summary['skipped']} facts")

        print("\nTop memories retrieved for 'programming background':")
        memories = await manager.search("programming background", scope, top_k=5)
        for i, sm in enumerate(memories, 1):
            print(f"  {i}. [{sm.score:.2f}] {sm.memory.content}")

        print("\nMemory context that would be injected into agent:")
        context = await manager.get_context("Tell me about the user", scope)
        print(context or "  (no context)")

    await graph_store.close()
    print("\n✓ Seed complete!")


if __name__ == "__main__":
    asyncio.run(main())
