"""FastAPI application factory with lifespan management.

All DB connections are created once at startup and torn down at shutdown.
The OpenRouterClient is used as a context manager to manage the httpx session.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI

from remembrane.api.dependencies import build_memory_manager, set_dependencies
from remembrane.api.middleware import add_middleware
from remembrane.api.routers import agents, graph as graph_router, health, memories
from remembrane.config.settings import Settings, get_settings

logger = structlog.get_logger(__name__)


def _configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup: initialize all clients. Shutdown: close connections."""
    _configure_logging()
    settings = get_settings()

    logger.info("Starting AIF-Remembrane", version="0.1.0")

    # Build all components
    llm, vector_store, graph_store, manager = build_memory_manager(settings)

    # Initialize vector store (creates Chroma collection on disk)
    vector_store.initialize()

    # Connect to Neo4j AuraDB
    await graph_store.connect()
    await graph_store.setup_schema()

    # Open httpx session for OpenRouter
    await llm.__aenter__()

    # Register in dependency injection
    set_dependencies(settings, llm, vector_store, graph_store, manager)

    logger.info("All services connected and ready")
    yield

    # Shutdown
    logger.info("Shutting down AIF-Remembrane")
    await llm.__aexit__(None, None, None)
    await graph_store.close()
    logger.info("Shutdown complete")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Call this with `--factory` flag in uvicorn."""
    app = FastAPI(
        title="AIF-Remembrane",
        description="Production-ready AI agents with scalable long-term memory (Mem0)",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    add_middleware(app)

    app.include_router(health.router)
    app.include_router(memories.router)
    app.include_router(agents.router)
    app.include_router(graph_router.router)

    return app
