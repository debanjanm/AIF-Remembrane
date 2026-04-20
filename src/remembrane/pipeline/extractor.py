"""Memory extraction pipeline.

Uses an LLM (via OpenRouter) to extract structured facts from conversation
messages, returning ExtractedFact objects ready for the update pipeline.
"""
from __future__ import annotations

from typing import Any

import structlog

from remembrane.clients.openrouter import OpenRouterClient
from remembrane.models.memory import ExtractedFact, MemoryScope, MemoryType
from remembrane.models.message import Message

logger = structlog.get_logger(__name__)

_SYSTEM_PROMPT = """You are a memory extraction assistant for an AI agent system.

Your task is to analyze a conversation and extract key facts worth remembering long-term.
These are facts about the USER — their preferences, biographical details, goals, skills,
relationships, and any other information that would help an AI assistant serve them better
in future conversations.

Rules:
- Only extract facts with lasting relevance (skip pleasantries, filler, or one-time requests)
- Write each fact as a concise, standalone third-person statement about the user
  (e.g. "The user prefers Python over Java" not "I like Python")
- IMPORTANT: If the user corrects or updates previously stated information (e.g. "actually my name is X",
  "I meant Y", "I misspelled — it's Z"), extract the CORRECTED fact. Corrections are high-value facts.
- For each fact, identify named entities (people, places, topics, tools)
- Assign confidence: 1.0 = stated explicitly, 0.8 = strongly implied, 0.6 = inferred
- Classify memory_type: "user" (preferences/bio), "agent" (agent context), "run" (session-only)

Return ONLY valid JSON in this exact schema:
{
  "facts": [
    {
      "content": "<fact as a statement>",
      "entities": ["<entity1>", "<entity2>"],
      "confidence": <0.0 to 1.0>,
      "memory_type": "user" | "agent" | "run"
    }
  ]
}

If there are no memorable facts, return {"facts": []}.
"""

_EXAMPLES = [
    # Example 1 — normal fact extraction
    {
        "role": "user",
        "content": (
            "Conversation:\n"
            "User: I'm a backend engineer at a startup in Berlin. I mostly work with Python and FastAPI.\n"
            "Assistant: That's great! Do you use any databases?\n"
            "User: Yes, PostgreSQL mostly. I hate dealing with ORMs though.\n\n"
            "Extract memorable facts."
        ),
    },
    {
        "role": "assistant",
        "content": (
            '{"facts": [\n'
            '  {"content": "The user is a backend engineer at a startup in Berlin.", '
            '"entities": ["Berlin", "backend engineer", "startup"], "confidence": 1.0, "memory_type": "user"},\n'
            '  {"content": "The user primarily works with Python and FastAPI.", '
            '"entities": ["Python", "FastAPI"], "confidence": 1.0, "memory_type": "user"},\n'
            '  {"content": "The user uses PostgreSQL as their primary database.", '
            '"entities": ["PostgreSQL"], "confidence": 1.0, "memory_type": "user"},\n'
            '  {"content": "The user dislikes working with ORMs.", '
            '"entities": ["ORMs"], "confidence": 1.0, "memory_type": "user"}\n'
            "]}"
        ),
    },
    # Example 2 — correction / typo fix (the corrected value is what matters)
    {
        "role": "user",
        "content": (
            "Conversation:\n"
            "User: Sorry, I misspelled my name earlier — it's Sarah Connor, not Sara Connor.\n"
            "Assistant: No problem, Sarah Connor!\n\n"
            "Extract memorable facts."
        ),
    },
    {
        "role": "assistant",
        "content": (
            '{"facts": [\n'
            '  {"content": "The user\'s name is Sarah Connor.", '
            '"entities": ["Sarah Connor"], "confidence": 1.0, "memory_type": "user"}\n'
            "]}"
        ),
    },
]


class MemoryExtractor:
    """Extracts structured facts from conversation messages using an LLM."""

    def __init__(self, llm: OpenRouterClient) -> None:
        self._llm = llm

    async def extract(
        self,
        messages: list[Message],
        scope: MemoryScope,
    ) -> list[ExtractedFact]:
        """Extract memorable facts from a list of conversation messages."""
        if not messages:
            return []

        conversation_text = self._format_conversation(messages)
        extraction_prompt = f"Conversation:\n{conversation_text}\n\nExtract memorable facts."

        llm_messages: list[dict] = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            *_EXAMPLES,
            {"role": "user", "content": extraction_prompt},
        ]

        try:
            result: Any = await self._llm.complete_json(llm_messages, temperature=0.1)
            raw_facts: list[dict] = result.get("facts", [])
        except Exception as e:
            logger.warning("Extraction failed, returning empty facts", error=str(e))
            return []

        facts: list[ExtractedFact] = []
        for item in raw_facts:
            try:
                facts.append(
                    ExtractedFact(
                        content=item["content"],
                        entities=item.get("entities", []),
                        confidence=float(item.get("confidence", 1.0)),
                        memory_type=MemoryType(item.get("memory_type", "user")),
                    )
                )
            except (KeyError, ValueError) as e:
                logger.debug("Skipping malformed fact", item=item, error=str(e))
                continue

        logger.info("Extracted facts", count=len(facts), user_id=scope.user_id)
        return facts

    def _format_conversation(self, messages: list[Message]) -> str:
        lines = []
        for msg in messages:
            role = msg.role.value.capitalize()
            lines.append(f"{role}: {msg.content}")
        return "\n".join(lines)
