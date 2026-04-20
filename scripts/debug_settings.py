#!/usr/bin/env python
"""Debug which values Settings actually loads — and why.

    uv run python scripts/debug_settings.py
"""
from __future__ import annotations
import os, sys, pathlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from remembrane.config.settings import Settings, _ENV_FILE

print("── Environment file ───────────────────────────────")
print(f"  Expected path : {_ENV_FILE}")
print(f"  Exists        : {_ENV_FILE.exists()}")
if not _ENV_FILE.exists():
    print("\n  ✗ .env NOT FOUND — all values will be defaults!")
    print(f"    Copy .env.example → {_ENV_FILE} and fill in your keys.")
    sys.exit(1)

print(f"\n── Raw .env contents ──────────────────────────────")
for line in _ENV_FILE.read_text().splitlines():
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        continue
    key, _, val = stripped.partition("=")
    if any(s in key.upper() for s in ("KEY", "PASSWORD", "SECRET", "TOKEN")):
        print(f"  {key}=*** ({len(val)} chars)")
    else:
        print(f"  {key}={val}")

print(f"\n── Resolved Settings values ───────────────────────")
s = Settings()

rows = [
    ("openrouter_api_key",   "SET" if s.openrouter_api_key else "❌ MISSING"),
    ("openrouter_base_url",  s.openrouter_base_url),
    ("llm_model",            s.llm_model),
    ("embedding_model",      s.embedding_model),
    ("embedding_dimensions", str(s.embedding_dimensions)),
    ("chroma_persist_path",  s.chroma_persist_path),
    ("chroma_collection",    s.chroma_collection),
    ("neo4j_uri",            s.neo4j_uri),
    ("neo4j_auth_user",      s.neo4j_auth_user),
    ("neo4j_password",       "SET" if s.neo4j_password else "❌ MISSING"),
    ("neo4j_database",       s.neo4j_database),
    ("api_host",             s.api_host),
    ("api_port",             str(s.api_port)),
]
for k, v in rows:
    flag = "⚠ " if ("MISSING" in v or v == "change-me") else "  "
    print(f"{flag}{k:<26}: {v}")

# AuraDB-specific warnings
print(f"\n── AuraDB sanity checks ───────────────────────────")
if "neo4j+s://" in s.neo4j_uri:
    instance_id = s.neo4j_uri.split("//")[-1].split(".")[0]
    if s.neo4j_auth_user == instance_id:
        print(f"  ❌ neo4j_auth_user='{s.neo4j_auth_user}' looks like the instance ID.")
        print(f"     AuraDB auth username is ALWAYS 'neo4j'. Set NEO4J_AUTH_USER=neo4j")
    elif s.neo4j_auth_user == "neo4j":
        print(f"  ✓ neo4j_auth_user='neo4j' (correct for AuraDB)")
    if s.neo4j_database == instance_id:
        print(f"  ❌ neo4j_database='{s.neo4j_database}' looks like the instance ID.")
        print(f"     AuraDB database is ALWAYS 'neo4j'. Set NEO4J_DATABASE=neo4j (or leave blank)")
    elif s.neo4j_database == "neo4j":
        print(f"  ✓ neo4j_database='neo4j' (correct for AuraDB)")
else:
    print(f"  (non-AuraDB URI, skipping AuraDB checks)")
