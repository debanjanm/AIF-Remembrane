from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    version: str


class ReadyResponse(BaseModel):
    chroma: bool
    neo4j: bool
    openrouter: bool
    ready: bool


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version="0.1.0")


@router.get("/ready", response_model=ReadyResponse)
async def ready() -> ReadyResponse:
    from remembrane.api.dependencies import _vector_store, _graph_store, _llm

    chroma_ok = False
    neo4j_ok = False

    try:
        if _vector_store:
            _vector_store.count()
            chroma_ok = True
    except Exception:
        pass

    try:
        if _graph_store:
            await _graph_store.run_cypher("RETURN 1 AS ok")
            neo4j_ok = True
    except Exception:
        pass

    # OpenRouter is reachable if its httpx session was opened at startup
    openrouter_ok = _llm is not None

    return ReadyResponse(
        chroma=chroma_ok,
        neo4j=neo4j_ok,
        openrouter=openrouter_ok,
        ready=chroma_ok and neo4j_ok and openrouter_ok,
    )
