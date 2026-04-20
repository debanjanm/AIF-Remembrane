from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class MemoryType(str, Enum):
    USER = "user"          # User preferences, biographical facts
    AGENT = "agent"        # Agent-specific knowledge
    RUN = "run"            # Session/conversation-level facts


class OperationType(str, Enum):
    ADD = "ADD"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    SKIP = "SKIP"


@dataclass
class MemoryScope:
    """Defines the ownership/visibility scope of a memory."""
    user_id: str
    agent_id: Optional[str] = None
    run_id: Optional[str] = None

    def to_filter(self) -> dict:
        """Returns a ChromaDB metadata filter dict."""
        f: dict = {"user_id": self.user_id}
        if self.agent_id:
            f["agent_id"] = self.agent_id
        if self.run_id:
            f["run_id"] = self.run_id
        return f

    def to_metadata(self) -> dict:
        """Returns metadata dict for storage."""
        return {
            "user_id": self.user_id,
            "agent_id": self.agent_id or "",
            "run_id": self.run_id or "",
        }


@dataclass
class MemoryMetadata:
    scope: MemoryScope
    memory_type: MemoryType = MemoryType.USER
    confidence: float = 1.0
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    source_run_id: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            **self.scope.to_metadata(),
            "memory_type": self.memory_type.value,
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "source_run_id": self.source_run_id or "",
        }


@dataclass
class Memory:
    id: str
    content: str
    metadata: MemoryMetadata
    embedding: Optional[list[float]] = None
    related_entities: list[str] = field(default_factory=list)

    @classmethod
    def new(
        cls,
        content: str,
        scope: MemoryScope,
        memory_type: MemoryType = MemoryType.USER,
        confidence: float = 1.0,
    ) -> "Memory":
        return cls(
            id=str(uuid.uuid4()),
            content=content,
            metadata=MemoryMetadata(
                scope=scope,
                memory_type=memory_type,
                confidence=confidence,
            ),
        )


@dataclass
class ScoredMemory:
    memory: Memory
    score: float  # similarity score 0.0–1.0


@dataclass
class ExtractedFact:
    content: str
    entities: list[str] = field(default_factory=list)
    confidence: float = 1.0
    memory_type: MemoryType = MemoryType.USER


@dataclass
class MemoryOperation:
    action: OperationType
    fact: ExtractedFact
    target_id: Optional[str] = None      # ID of existing memory to UPDATE/DELETE
    merged_content: Optional[str] = None  # For UPDATE: the merged content


@dataclass
class MemoryUpdateResult:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    skipped: int = 0

    def summary(self) -> dict:
        return {
            "added": len(self.added),
            "updated": len(self.updated),
            "deleted": len(self.deleted),
            "skipped": self.skipped,
            "memory_ids": self.added + self.updated,
        }
