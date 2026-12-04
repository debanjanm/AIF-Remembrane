from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class EntityType(str, Enum):
    PERSON = "PERSON"
    PLACE = "PLACE"
    TOPIC = "TOPIC"
    PREFERENCE = "PREFERENCE"
    EVENT = "EVENT"
    OBJECT = "OBJECT"
    UNKNOWN = "UNKNOWN"


@dataclass
class GraphNode:
    name: str
    entity_type: EntityType = EntityType.UNKNOWN
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    normalized_name: str = ""
    properties: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.normalized_name:
            self.normalized_name = self.name.lower().strip()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "normalized_name": self.normalized_name,
            "entity_type": self.entity_type.value,
            **self.properties,
        }


@dataclass
class GraphRelationship:
    source_id: str
    target_id: str
    rel_type: str           # e.g. MENTIONS, RELATED_TO, CONTRADICTS, UPDATES
    properties: dict = field(default_factory=dict)
    strength: float = 1.0   # For RELATED_TO edges


@dataclass
class MemoryEntityLink:
    """Links a Memory node to Entity nodes in Neo4j."""
    memory_id: str
    entity_ids: list[str]
    user_id: str
    agent_id: Optional[str] = None
