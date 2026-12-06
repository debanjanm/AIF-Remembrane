# 🧠 Remembrane

[![CI](https://github.com/debanjanm/Agentic-Memory/actions/workflows/ci.yml/badge.svg)](https://github.com/debanjanm/Agentic-Memory/actions/workflows/ci.yml)

**Production-ready AI agents with scalable long-term memory.**  
Implements the [Mem0](https://arxiv.org/abs/2504.19413) memory architecture: Extract → Search → Update → Store, with a hybrid ChromaDB + Neo4j backend and an OpenRouter LLM.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                   Streamlit Frontend                     │
│   Chat  │  Memories  │  Knowledge Graph  │  Settings    │
└────────────────────┬────────────────────────────────────┘
                     │  REST + SSE
┌────────────────────▼────────────────────────────────────┐
│                   FastAPI Backend                        │
│                                                          │
│  /v1/agents/{id}/chat      ← memory-augmented chat      │
│  /v1/memories              ← CRUD on stored memories    │
│  /v1/graph                 ← Neo4j entity graph          │
│  /v1/users                 ← user discovery & delete    │
└──────┬──────────────────────────────────┬───────────────┘
       │                                  │
┌──────▼──────┐                  ┌────────▼────────┐
│  ChromaDB   │                  │   Neo4j AuraDB  │
│  (vectors)  │                  │  (entity graph) │
│  local disk │                  │  cloud (free)   │
└─────────────┘                  └─────────────────┘
       │                                  │
       └──────────────┬───────────────────┘
                      │
              ┌───────▼───────┐
              │  OpenRouter   │
              │  (LLM + embed)│
              └───────────────┘
```

### Memory Pipeline (Mem0)

Every conversation turn runs this pipeline in the background:

```
User message + assistant reply
        │
        ▼
  1. EXTRACT  ──  LLM reads the exchange and pulls structured facts
        │         e.g. "User's name is Debanjan", "Prefers Python"
        ▼
  2. SEARCH   ──  Embed each fact → vector search ChromaDB for similar
        │         existing memories + entity graph expansion via Neo4j
        ▼
  3. UPDATE   ──  LLM compares each new fact against existing ones:
        │         ADD  (new information)
        │         UPDATE  (more specific / corrected version)
        │         DELETE  (fact is now false)
        │         SKIP  (duplicate, nothing new)
        ▼
  4. STORE    ──  Write changes to ChromaDB (vectors) + Neo4j (graph)
```

At retrieval time the agent runs a cross-session hybrid search (vector + graph entity expansion) so it recalls facts from every previous conversation with that user.

---

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Python | ≥ 3.11 | `python --version` |
| [uv](https://docs.astral.sh/uv/) | latest | fast Python package manager |
| Neo4j AuraDB account | free tier | cloud-hosted, no install needed |
| OpenRouter API key | free tier available | for LLM + embeddings |

Install `uv` if you don't have it:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

---

## Quickstart

### 1 — Clone & enter the project

```bash
git clone https://github.com/your-org/AIF-Remembrane.git
cd AIF-Remembrane
```

### 2 — Copy and fill in the environment file

```bash
cp .env.example .env
```

Open `.env` and fill in the three required sections:

```env
# ── OpenRouter ────────────────────────────────────────────
OPENROUTER_API_KEY=sk-or-v1-...       # from https://openrouter.ai/keys
LLM_MODEL=google/gemma-4-31b-it:free  # any model on OpenRouter
EMBEDDING_MODEL=openai/text-embedding-3-small
EMBEDDING_DIMENSIONS=1536

# ── ChromaDB ──────────────────────────────────────────────
CHROMA_PERSIST_PATH=./data/chroma      # local folder, created automatically
CHROMA_COLLECTION=memories

# ── Neo4j AuraDB ──────────────────────────────────────────
NEO4J_URI=neo4j+s://<instance-id>.databases.neo4j.io
NEO4J_USERNAME=<instance-id>           # shown in AuraDB console
NEO4J_PASSWORD=<your-password>
NEO4J_DATABASE=<instance-id>
```

> **Neo4j free instance**: create one at [console.neo4j.io](https://console.neo4j.io) → **New Instance → AuraDB Free**. Download the credentials text file; it contains all four values above.

### 3 — Install dependencies

```bash
uv sync
```

This creates a `.venv` and installs everything from `pyproject.toml` in one step.

### 4 — Run the backend

```bash
uv run uvicorn remembrane.api.app:create_app --factory \
    --host 0.0.0.0 --port 8000 --reload
```

Verify it's up:

```bash
curl http://localhost:8000/health
# → {"status":"ok","version":"0.1.0"}

curl http://localhost:8000/ready
# → {"chroma":true,"neo4j":true,"openrouter":true,"ready":true}
```

### 5 — Run the frontend (separate terminal)

```bash
uv run streamlit run frontend/app.py
```

Open [http://localhost:8501](http://localhost:8501) in your browser.

---

## Running Both at Once (optional)

Create a simple shell script `run.sh`:

```bash
#!/usr/bin/env bash
set -e

echo "Starting backend…"
uv run uvicorn remembrane.api.app:create_app --factory \
    --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

echo "Starting frontend…"
uv run streamlit run frontend/app.py &
FRONTEND_PID=$!

trap "kill $BACKEND_PID $FRONTEND_PID" EXIT
wait
```

```bash
chmod +x run.sh && ./run.sh
```

---

## Pages

| Page | URL | Description |
|------|-----|-------------|
| **Chat** | `/` | Memory-augmented chat. Shows `🧠 N memories recalled` chip per response. |
| **Memories** | `/Memories` | Browse, filter, search and delete stored memories. Cards / Table / Semantic Search tabs. |
| **Knowledge Graph** | `/Knowledge_Graph` | Interactive Neo4j entity graph. Click any node to inspect its content and relationships. |
| **Settings** | `/Settings` | Service status (FastAPI / ChromaDB / Neo4j / OpenRouter), graph stats, connection config, **Danger Zone** (delete user data). |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Basic liveness check |
| `GET` | `/ready` | Checks ChromaDB, Neo4j, OpenRouter |
| `POST` | `/v1/agents/{id}/chat` | Memory-augmented chat (supports `stream: true` for SSE) |
| `POST` | `/v1/agents/{id}/context` | Preview the memory context for a query |
| `GET` | `/v1/memories` | List memories for a user/agent/run |
| `POST` | `/v1/memories/search` | Semantic search over memories |
| `DELETE` | `/v1/memories/{id}` | Delete a single memory |
| `DELETE` | `/v1/memories` | Delete all memories for a scope |
| `GET` | `/v1/users` | List all known user IDs from Neo4j |
| `DELETE` | `/v1/users/{user_id}` | Delete all data for a user (ChromaDB + Neo4j) |
| `GET` | `/v1/graph` | Fetch entity-relationship graph for a user |
| `GET` | `/v1/graph/stats` | Global node/edge counts |

Full interactive docs at [http://localhost:8000/docs](http://localhost:8000/docs).

---

## Project Structure

```
AIF-Remembrane/
├── src/remembrane/
│   ├── agents/
│   │   └── base.py              # BaseMemoryAgent + ConversationalAgent
│   ├── api/
│   │   ├── app.py               # FastAPI factory + lifespan
│   │   ├── dependencies.py      # DI singletons
│   │   ├── middleware.py        # CORS, logging
│   │   └── routers/
│   │       ├── agents.py        # /v1/agents — chat + context
│   │       ├── memories.py      # /v1/memories — CRUD
│   │       ├── graph.py         # /v1/graph + /v1/users
│   │       └── health.py        # /health + /ready
│   ├── clients/
│   │   ├── chroma_client.py     # ChromaDB wrapper (vector store)
│   │   ├── neo4j_client.py      # Neo4j AuraDB wrapper (graph store)
│   │   └── openrouter.py        # OpenRouter HTTP client (LLM + embed)
│   ├── config/
│   │   └── settings.py          # Pydantic-settings from .env
│   ├── memory/
│   │   └── manager.py           # MemoryManager — orchestrates the pipeline
│   ├── models/
│   │   ├── memory.py            # Memory, MemoryScope, ScoredMemory
│   │   ├── message.py           # Message, Role
│   │   └── graph.py             # GraphNode, GraphRelationship
│   └── pipeline/
│       ├── extractor.py         # Step 1 — LLM fact extraction
│       ├── searcher.py          # Step 2 — Hybrid vector + graph search
│       ├── updater.py           # Step 3 — ADD/UPDATE/DELETE/SKIP decisions
│       └── synthesizer.py       # Formats memories for LLM injection
│
├── frontend/
│   ├── app.py                   # Chat page (main entry point)
│   ├── api.py                   # Thin REST client for all pages
│   ├── theme.py                 # Light palette + inject_css() + helpers
│   ├── sidebar.py               # Shared sidebar (logo, status, user picker)
│   ├── graph_utils.py           # streamlit-agraph node/edge builder
│   └── pages/
│       ├── 1_Memories.py        # Memory browser
│       ├── 2_Settings.py        # Settings + Danger Zone
│       └── 3_Knowledge_Graph.py # Neo4j graph visualisation
│
├── .env.example                 # Template — copy to .env and fill in
├── pyproject.toml               # Dependencies + tooling config
└── PLANNER.md                   # Phase-by-phase feature roadmap
```

---

## Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENROUTER_API_KEY` | ✅ | — | API key from openrouter.ai |
| `LLM_MODEL` | | `google/gemma-4-31b-it:free` | Model for chat + extraction |
| `EMBEDDING_MODEL` | | `openai/text-embedding-3-small` | Embedding model |
| `EMBEDDING_DIMENSIONS` | | `1536` | Must match the embedding model output |
| `CHROMA_PERSIST_PATH` | | `./data/chroma` | Local folder for ChromaDB data |
| `CHROMA_COLLECTION` | | `memories` | Collection name |
| `NEO4J_URI` | ✅ | — | AuraDB bolt URI (`neo4j+s://...`) |
| `NEO4J_USERNAME` | ✅ | — | AuraDB instance username |
| `NEO4J_PASSWORD` | ✅ | — | AuraDB instance password |
| `NEO4J_DATABASE` | ✅ | — | AuraDB database name (same as username) |
| `API_HOST` | | `0.0.0.0` | FastAPI bind host |
| `API_PORT` | | `8000` | FastAPI bind port |
| `API_KEY_AUTH_ENABLED` | | `false` | Require `X-API-Key` header |
| `API_KEY` | | — | The key to require (if auth enabled) |

---

## Troubleshooting

**`/ready` returns `neo4j: false`**  
→ AuraDB free instances pause after inactivity. Go to [console.neo4j.io](https://console.neo4j.io), find your instance, click **▶ Resume**, wait ~60 seconds, then retry.

**ChromaDB dimension mismatch error**  
→ The collection was created with a different embedding size. Delete `./data/chroma` and restart the backend. Make sure `EMBEDDING_DIMENSIONS` in `.env` matches your embedding model (1536 for `text-embedding-3-small`).

**Agent forgets everything across sessions**  
→ Confirm `/ready` shows all services green. Check that memories are being stored via the **Memories** page after a chat. The agent retrieves memories cross-session by `user_id` + `agent_id` — make sure both are consistent across logins.

**Stream error: `'data'`**  
→ OpenRouter returned a soft 429 rate-limit inside a 200 response. Switch to a less loaded model in `LLM_MODEL`, or add an OpenRouter API key with higher limits.

---

## License

GPL-3.0 © Debanjan Mondal
