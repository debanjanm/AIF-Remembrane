#!/usr/bin/env python
"""Initialize ChromaDB collection and Neo4j AuraDB schema.

Run this once before starting the server:
    uv run python scripts/setup_db.py

Safe to run multiple times — all operations are idempotent.
"""
from __future__ import annotations

import asyncio
import os
import sys

# Ensure src/ is on the path when running as a script
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from remembrane.clients.chroma_client import ChromaMemoryStore
from remembrane.clients.neo4j_client import Neo4jGraphStore
from remembrane.config.settings import Settings


async def main() -> None:
    print("AIF-Remembrane — Database Setup")
    print("=" * 40)

    settings = Settings()

    # ── ChromaDB ──────────────────────────────────────────────────────────────
    print("\n[1/2] Initializing ChromaDB...")
    print(f"      Path      : {settings.chroma_persist_path}")
    print(f"      Collection: {settings.chroma_collection}")

    vector_store = ChromaMemoryStore(settings)
    vector_store.initialize()
    print("      ✓ ChromaDB collection ready")

    # ── Neo4j AuraDB ─────────────────────────────────────────────────────────
    print("\n[2/2] Connecting to Neo4j AuraDB...")
    print(f"      URI : {settings.neo4j_uri}")
    print(f"      User: {settings.neo4j_user}")

    graph_store = Neo4jGraphStore(settings)
    try:
        await graph_store.connect()
        await graph_store.setup_schema()
        print("      ✓ Neo4j constraints and indexes created")
    except Exception as e:
        print(f"      ✗ Neo4j connection failed: {e}")
        print("        Check your NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD in .env")
        sys.exit(1)
    finally:
        await graph_store.close()

    print("\n✓ Setup complete! You can now start the server with:")
    print("    make dev")
    print("  or:")
    print("    uv run uvicorn remembrane.api.app:create_app --factory --reload")


if __name__ == "__main__":
    asyncio.run(main())
