"""FastAPI dependency injection for shared resources.

All heavy objects (DB clients, MemoryManager) are created once at startup
via the app lifespan and accessed here via module-level singletons.
"""
from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, HTTPException, Header, status

from remembrane.config.settings import Settings, get_settings
from remembrane.clients.chroma_client import ChromaMemoryStore
from remembrane.clients.neo4j_client import Neo4jGraphStore
from remembrane.clients.openrouter import OpenRouterClient
from remembrane.memory.manager import MemoryManager
from remembrane.pipeline.extractor import MemoryExtractor
from remembrane.pipeline.searcher import HybridSearcher
from remembrane.pipeline.synthesizer import MemorySynthesizer
from remembrane.pipeline.updater import MemoryUpdater

# ── Module-level singletons set by app lifespan ────────────────────────────────
_settings: Optional[Settings] = None
_llm: Optional[OpenRouterClient] = None
_vector_store: Optional[ChromaMemoryStore] = None
_graph_store: Optional[Neo4jGraphStore] = None
_memory_manager: Optional[MemoryManager] = None


def set_dependencies(
    settings: Settings,
    llm: OpenRouterClient,
    vector_store: ChromaMemoryStore,
    graph_store: Neo4jGraphStore,
    memory_manager: MemoryManager,
) -> None:
    """Called once during app startup to register shared resources."""
    global _settings, _llm, _vector_store, _graph_store, _memory_manager
    _settings = settings
    _llm = llm
    _vector_store = vector_store
    _graph_store = graph_store
    _memory_manager = memory_manager


# ── FastAPI dependency functions ───────────────────────────────────────────────

def get_app_settings() -> Settings:
    if _settings is None:
        raise RuntimeError("App not initialized")
    return _settings


def get_llm() -> OpenRouterClient:
    if _llm is None:
        raise RuntimeError("LLM client not initialized")
    return _llm


def get_graph_store() -> Neo4jGraphStore:
    if _graph_store is None:
        raise RuntimeError("Graph store not initialized")
    return _graph_store


def get_memory_manager() -> MemoryManager:
    if _memory_manager is None:
        raise RuntimeError("MemoryManager not initialized")
    return _memory_manager


async def verify_api_key(
    x_api_key: Annotated[Optional[str], Header()] = None,
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Optional API key authentication gate."""
    if not settings.api_key_auth_enabled:
        return
    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header",
        )


def build_memory_manager(settings: Settings) -> tuple[
    OpenRouterClient,
    ChromaMemoryStore,
    Neo4jGraphStore,
    MemoryManager,
]:
    """Factory: creates all components needed for the MemoryManager.
    Called during app startup (not at request time).
    """
    llm = OpenRouterClient(settings)
    vector_store = ChromaMemoryStore(settings)
    graph_store = Neo4jGraphStore(settings)

    extractor = MemoryExtractor(llm)
    searcher = HybridSearcher(vector_store, graph_store, llm)
    updater = MemoryUpdater(llm, vector_store, graph_store)
    synthesizer = MemorySynthesizer()

    manager = MemoryManager(
        vector_store=vector_store,
        graph_store=graph_store,
        llm=llm,
        extractor=extractor,
        searcher=searcher,
        updater=updater,
        synthesizer=synthesizer,
    )
    return llm, vector_store, graph_store, manager
