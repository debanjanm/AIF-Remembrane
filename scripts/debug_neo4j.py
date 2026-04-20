#!/usr/bin/env python
"""Debug Neo4j AuraDB connection.

Prints exactly which credentials are being loaded and attempts a test query.
    uv run python scripts/debug_neo4j.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from remembrane.config.settings import Settings


async def main() -> None:
    settings = Settings()

    print("── Loaded Neo4j settings ──────────────────────────")
    print(f"  NEO4J_URI      : {settings.neo4j_uri}")
    print(f"  NEO4J_USER     : {settings.neo4j_user!r}")
    print(f"  NEO4J_PASSWORD : {'*' * len(settings.neo4j_password)} ({len(settings.neo4j_password)} chars)")
    print(f"  NEO4J_DATABASE : {settings.neo4j_database!r}")
    print()

    print("── Attempting connection ───────────────────────────")
    from neo4j import AsyncGraphDatabase

    driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )
    try:
        await driver.verify_connectivity()
        print("✓ verify_connectivity() passed\n")
    except Exception as e:
        err = str(e)
        print(f"✗ verify_connectivity() failed: {err}\n")
        if "Unauthorized" in err or "Security.Unauthorized" in err:
            print("━" * 55)
            print("  ⚠  This looks like an AuraDB PAUSED INSTANCE error,")
            print("     not a credentials problem.")
            print()
            print("  AuraDB free tier auto-pauses after ~72 h of inactivity")
            print("  and returns 'Unauthorized' (confusingly) when paused.")
            print()
            print("  Fix:")
            print("  1. Open  https://console.neo4j.io")
            print("  2. Find your instance and click  ▶ Resume")
            print("  3. Wait 30–60 s for it to start")
            print("  4. Re-run this script")
            print("━" * 55)
        await driver.close()
        sys.exit(1)

    print("── Running test query ──────────────────────────────")
    try:
        async with driver.session(database=settings.neo4j_database) as session:
            result = await session.run("RETURN 'hello' AS msg, 1+1 AS math")
            record = await result.single()
            print(f"✓ Query result: msg={record['msg']!r}, math={record['math']}")
    except Exception as e:
        print(f"✗ Query failed: {e}")
        await driver.close()
        sys.exit(1)
    finally:
        await driver.close()

    print("\n✓ Neo4j connection is working correctly!")


if __name__ == "__main__":
    asyncio.run(main())
