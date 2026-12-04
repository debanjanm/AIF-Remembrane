from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Role(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass
class Message:
    role: Role
    content: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=datetime.utcnow)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"role": self.role.value, "content": self.content}

    @classmethod
    def user(cls, content: str, **kwargs: object) -> "Message":
        return cls(role=Role.USER, content=content, **kwargs)  # type: ignore[arg-type]

    @classmethod
    def assistant(cls, content: str, **kwargs: object) -> "Message":
        return cls(role=Role.ASSISTANT, content=content, **kwargs)  # type: ignore[arg-type]

    @classmethod
    def system(cls, content: str, **kwargs: object) -> "Message":
        return cls(role=Role.SYSTEM, content=content, **kwargs)  # type: ignore[arg-type]


@dataclass
class Conversation:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    messages: list[Message] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    user_id: Optional[str] = None
    agent_id: Optional[str] = None

    def add(self, message: Message) -> None:
        self.messages.append(message)

    def to_openai_format(self) -> list[dict]:
        return [m.to_dict() for m in self.messages]
