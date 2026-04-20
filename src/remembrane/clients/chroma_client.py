"""ChromaDB vector store client.

Uses ChromaDB in embedded (persistent) mode — no separate server process.
All memories live in a single collection, scoped by metadata filters.
"""
from __future__ import annotations

import structlog
from typing import Optional

import chromadb
from chromadb import Collection
from chromadb.api.types import Documents, Embeddings, Where
from chromadb.utils.embedding_functions import EmbeddingFunction

from remembrane.config.settings import Settings
from remembrane.models.memory import Memory, MemoryMetadata, MemoryScope, MemoryType, ScoredMemory

logger = structlog.get_logger(__name__)


class _NoOpEmbeddingFunction(EmbeddingFunction):
    """Stub embedding function that prevents ChromaDB from locking the collection
    to its default 384-dim SentenceTransformer model.

    We always supply pre-computed embeddings directly to upsert/query, so this
    function is never actually called at runtime.  Its sole job is to stop
    ChromaDB from registering the built-in default and hard-coding 384 dims into
    the collection's HNSW index.
    """

    def __call__(self, input: Documents) -> Embeddings:  # type: ignore[override]
        raise RuntimeError(
            "_NoOpEmbeddingFunction should never be invoked — "
            "always pass pre-computed embeddings directly."
        )


def _build_where(scope: MemoryScope) -> Optional[Where]:
    """Build a Chroma `where` filter from a MemoryScope."""
    conditions: list[dict] = [{"user_id": {"$eq": scope.user_id}}]

    if scope.agent_id:
        conditions.append({"agent_id": {"$eq": scope.agent_id}})
    if scope.run_id:
        conditions.append({"run_id": {"$eq": scope.run_id}})

    if len(conditions) == 1:
        return conditions[0]  # type: ignore[return-value]
    return {"$and": conditions}  # type: ignore[return-value]


def _chroma_doc_to_memory(
    id: str,
    document: str,
    metadata: dict,
    embedding: Optional[list[float]] = None,
) -> Memory:
    scope = MemoryScope(
        user_id=metadata.get("user_id", ""),
        agent_id=metadata.get("agent_id") or None,
        run_id=metadata.get("run_id") or None,
    )
    mem_meta = MemoryMetadata(
        scope=scope,
        memory_type=MemoryType(metadata.get("memory_type", MemoryType.USER.value)),
        confidence=float(metadata.get("confidence", 1.0)),
    )
    return Memory(id=id, content=document, metadata=mem_meta, embedding=embedding)


class ChromaMemoryStore:
    """Wrapper around chromadb for memory-specific operations."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._chroma = chromadb.PersistentClient(path=settings.chroma_persist_path)
        self._collection: Optional[Collection] = None

    def initialize(self) -> None:
        """Create (or get) the memories collection. Called at startup.

        We pass embedding_function=_NoOpEmbeddingFunction() so ChromaDB does NOT
        register its built-in default (SentenceTransformer, 384-dim) and hard-code
        384 into the collection's HNSW index.  The dimension is then inferred from
        the first actual embedding we insert (1536 for text-embedding-3-small).
        """
        self._collection = self._chroma.get_or_create_collection(
            name=self._settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
            embedding_function=_NoOpEmbeddingFunction(),
        )
        logger.info(
            "ChromaDB collection ready",
            collection=self._settings.chroma_collection,
            path=self._settings.chroma_persist_path,
        )

    def _col(self) -> Collection:
        if self._collection is None:
            raise RuntimeError("ChromaMemoryStore.initialize() must be called first.")
        return self._collection

    def upsert(self, memories: list[Memory]) -> list[str]:
        """Insert or update memories. Returns list of stored IDs."""
        if not memories:
            return []

        ids = [m.id for m in memories]
        documents = [m.content for m in memories]
        metadatas = [m.metadata.to_dict() for m in memories]
        embeddings = [m.embedding for m in memories if m.embedding is not None]

        kwargs: dict = {
            "ids": ids,
            "documents": documents,
            "metadatas": metadatas,
        }
        if len(embeddings) == len(memories):
            kwargs["embeddings"] = embeddings

        self._col().upsert(**kwargs)
        return ids

    def search(
        self,
        query_embedding: list[float],
        scope: MemoryScope,
        top_k: int = 10,
    ) -> list[ScoredMemory]:
        """Vector similarity search scoped to the given MemoryScope."""
        where = _build_where(scope)

        # Check if collection has any documents before searching.
        # Use the total count only as a fast short-circuit; the actual scoped
        # count may be lower.  We let ChromaDB tell us via the query result
        # rather than issuing a second filtered .get() just to count.
        if self._col().count() == 0:
            return []

        try:
            results = self._col().query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where=where,
                include=["documents", "metadatas", "distances", "embeddings"],
            )
        except Exception as e:
            err = str(e)
            # ChromaDB raises when n_results > number of matching documents.
            # Retry with n_results=1 to get at least the best match, or bail
            # gracefully if truly empty.
            if "greater than number of elements" in err or "Number of requested results" in err:
                try:
                    results = self._col().query(
                        query_embeddings=[query_embedding],
                        n_results=1,
                        where=where,
                        include=["documents", "metadatas", "distances", "embeddings"],
                    )
                except Exception:
                    return []  # nothing matches this scope
            else:
                raise

        scored: list[ScoredMemory] = []
        ids = results["ids"][0]
        docs = results["documents"][0]
        metas = results["metadatas"][0]
        distances = results["distances"][0]
        # ChromaDB may return embeddings as numpy arrays — avoid truthiness checks
        # on arrays (raises ValueError).  Use explicit None check instead.
        raw_emb_outer = results.get("embeddings")
        raw_emb_inner = raw_emb_outer[0] if raw_emb_outer is not None else None

        for i, (mid, doc, meta, dist) in enumerate(zip(ids, docs, metas, distances)):
            # ChromaDB cosine distance: 0 = identical, 2 = opposite
            # Convert to similarity score 0-1
            similarity = 1.0 - (dist / 2.0)
            emb = (list(raw_emb_inner[i]) if raw_emb_inner is not None else None)
            memory = _chroma_doc_to_memory(mid, doc, meta, emb)
            scored.append(ScoredMemory(memory=memory, score=similarity))

        return sorted(scored, key=lambda x: x.score, reverse=True)

    def get_by_id(self, memory_id: str) -> Optional[Memory]:
        """Fetch a single memory by ID."""
        results = self._col().get(
            ids=[memory_id],
            include=["documents", "metadatas", "embeddings"],
        )
        if not results["ids"]:
            return None
        return _chroma_doc_to_memory(
            results["ids"][0],
            results["documents"][0],
            results["metadatas"][0],
            (results.get("embeddings") or [[]])[0] or None,
        )

    def get_all(self, scope: MemoryScope) -> list[Memory]:
        """Return all memories for a given scope."""
        where = _build_where(scope)
        results = self._col().get(
            where=where,
            include=["documents", "metadatas"],
        )
        memories = []
        for mid, doc, meta in zip(results["ids"], results["documents"], results["metadatas"]):
            memories.append(_chroma_doc_to_memory(mid, doc, meta))
        return memories

    def delete(self, memory_ids: list[str]) -> None:
        """Delete memories by ID."""
        if memory_ids:
            self._col().delete(ids=memory_ids)

    def delete_all(self, scope: MemoryScope) -> int:
        """Delete all memories in a scope. Returns count deleted."""
        where = _build_where(scope)
        results = self._col().get(where=where, include=[])
        ids = results["ids"]
        if ids:
            self._col().delete(ids=ids)
        return len(ids)

    def count(self, scope: Optional[MemoryScope] = None) -> int:
        """Return count of memories, optionally scoped."""
        if scope is None:
            return self._col().count()
        where = _build_where(scope)
        results = self._col().get(where=where, include=[])
        return len(results["ids"])
