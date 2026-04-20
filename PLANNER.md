# Remembrane — Implementation Planner

## Status Key
- `[ ]` Not started
- `[x]` Complete
- `[~]` In progress

---

## Phase 1 — Foundation ✅
> Everything else builds on this.

- [x] `frontend/theme.py` — palette + `inject_css()` with background, badge classes, card styles, status pills
- [x] `frontend/sidebar.py` — `render_sidebar(page_title)` with logo, backend status dot, user selectbox returning `(user_id, agent_id)`
- [x] Apply `inject_css()` to all 3 existing pages — verify theme works without breaking anything

---

## Phase 2 — User Discovery ✅
> Populate the user selectbox from live Neo4j data.

- [x] `GET /v1/users` — runs `MATCH (u:User) RETURN u.user_id` from Neo4j (one Cypher query)
- [x] Wire `get_graph_store()` dependency into `src/remembrane/api/dependencies.py` and register router in `app.py`
- [x] `api.list_users()` in `frontend/api.py`
- [x] Replace all `st.text_input("User ID")` across pages with selectbox (known users + "enter manually" fallback)

---

## Phase 3 — Memory Page Polish ✅
> Make the Memories page informative and easy to scan.

- [x] Colored type badges (pill spans) and confidence mini progress bar per card
- [x] Stats row at top: total memories, breakdown by type, avg confidence
- [x] Third "Table View" tab with `st.dataframe` + CSV download button

---

## Phase 4 — Knowledge Graph Page ✅
> Most complex phase — interactive Neo4j visualisation.

- [x] `GET /v1/graph?user_id=` — runs 4 Cypher queries, returns `{nodes, edges, stats}`
- [x] `frontend/graph_utils.py` — maps node types to color/size, edges to thickness
  - `RELATED_TO` width ∝ strength
  - `CONTRADICTS` = red dashed
- [x] `frontend/pages/3_Knowledge_Graph.py` — agraph canvas + click-through panel
  - Click a `MemoryRef` → see its content
  - Click an `Entity` → see related memories

### Cypher Queries

```cypher
-- 1. User's memory nodes
MATCH (u:User {user_id: $uid})-[:HAS_MEMORY]->(m:MemoryRef)
RETURN m.memory_id, m.agent_id

-- 2. Entities mentioned by those memories
MATCH (m:MemoryRef)-[:MENTIONS]->(e:Entity)
WHERE m.memory_id IN $ids
RETURN m.memory_id, e.id, e.name, e.entity_type

-- 3. Entity-to-entity relationships (within the set)
MATCH (a:Entity)-[r:RELATED_TO]->(b:Entity)
WHERE a.id IN $eids AND b.id IN $eids
RETURN a.id, b.id, r.strength

-- 4. Contradictions between memory nodes
MATCH (a:MemoryRef)-[:CONTRADICTS]->(b:MemoryRef)
WHERE a.memory_id IN $ids
RETURN a.memory_id, b.memory_id
```

### Key Technical Decision
- **Graph library: `streamlit-agraph`** (not pyvis)
  - Returns the clicked node ID back to Python, enabling drill-down
  - pyvis renders in an iframe with no callback

---

## Phase 5 — Chat Page Polish ✅
> Make the chat experience feel polished and informative.

- [x] Styled assistant bubbles (enhanced border + padding via CSS)
- [x] Memory-count chip displayed inside each assistant response (`🧠 N memories recalled`)
- [x] Per-service status pills in sidebar (API / ChromaDB / Neo4j — green/red)

---

## Phase 6 — Settings Page ✅
> Operational visibility for developers and admins.

- [x] Four-column service status grid (FastAPI / ChromaDB / Neo4j / OpenRouter) — green/red cards
- [x] `GET /v1/graph/stats` backend endpoint (4 Cypher counts in one query)
- [x] Graph stats subsection: users, memory nodes, entities, relationships

---

## Architecture Notes

### User Discovery
`MATCH (u:User) RETURN u.user_id` — Neo4j already stores a `User` node every time a memory is linked. Zero extra tracking needed.

### Graph Node Types
| Node | Color | Shape |
|------|-------|-------|
| User | Blue (`#0969DA`) | Circle |
| MemoryRef | Light gray box | Box |
| Entity:PERSON | Purple | Circle |
| Entity:TOPIC | Green | Circle |
| Entity:EVENT | Amber | Circle |
| Entity:PREFERENCE | Violet | Circle |
| Entity:PLACE | Coral/Red | Circle |
| Entity:TOOL | Teal | Circle |
| Entity:SKILL | Blue | Circle |

### Graph Edge Types
| Relationship | Style |
|---|---|
| `HAS_MEMORY` | Thin gray |
| `MENTIONS` | Dashed slate |
| `RELATED_TO` | Blue, width ∝ `r.strength` |
| `CONTRADICTS` | Red dashed |

### Dependencies Added
- `streamlit-agraph >= 0.0.45`
- `pandas >= 2.0`
