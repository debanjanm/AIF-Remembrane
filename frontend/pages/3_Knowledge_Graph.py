"""Knowledge Graph — interactive Neo4j entity-relationship visualisation."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
import api
import theme
import sidebar
import graph_utils
from theme import PALETTE

st.set_page_config(
    page_title="Remembrane — Knowledge Graph",
    page_icon="🕸️",
    layout="wide",
)
theme.inject_css()

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    user_id, agent_id = sidebar.render_sidebar("Knowledge Graph")

    st.divider()
    st.markdown('<p class="section-title">Graph Options</p>', unsafe_allow_html=True)
    show_agent_filter = st.toggle("Filter by agent", value=False)
    agent_filter: Optional[str] = agent_id if show_agent_filter else None

    canvas_height = st.slider("Canvas height", 400, 900, 580, step=50)

    st.divider()
    st.markdown(
        f"""
        <div style="font-size:12px;color:{PALETTE['text_muted']};line-height:1.8">
        <b style="color:{PALETTE['text']}">Legend</b><br>
        <span style="color:{PALETTE['accent']}">●</span> User<br>
        <span style="color:#1F2328;background:#D0D7DE;border-radius:2px;padding:0 4px">▪</span> Memory<br>
        <span style="color:#6E40C9">●</span> Person entity<br>
        <span style="color:#1A7F37">●</span> Topic entity<br>
        <span style="color:#9A6700">●</span> Event entity<br>
        <span style="color:#9A3FCF">●</span> Preference entity<br>
        <span style="color:#636C76">●</span> Other entity<br>
        <br>
        <b style="color:{PALETTE['text']}">Edges</b><br>
        ── HAS_MEMORY<br>
        ╌╌ MENTIONS<br>
        <span style="color:{PALETTE['accent']}">──</span> RELATED_TO<br>
        <span style="color:{PALETTE['red']}">╌╌</span> CONTRADICTS
        </div>
        """,
        unsafe_allow_html=True,
    )

# ── Page header ────────────────────────────────────────────────────────────────
st.markdown('<h1 class="page-title">Knowledge Graph</h1>', unsafe_allow_html=True)
st.markdown(
    f'<p class="page-subtitle">User <code>{user_id}</code>'
    + (f' · Agent <code>{agent_filter}</code>' if agent_filter else '')
    + '</p>',
    unsafe_allow_html=True,
)

# ── Load graph data ────────────────────────────────────────────────────────────
with st.spinner("Loading graph from Neo4j…"):
    try:
        graph_data = api.get_graph(user_id=user_id, agent_id=agent_filter)
    except Exception as e:
        st.error(f"Could not fetch graph: {e}")
        graph_data = {"nodes": [], "edges": [], "stats": {}}

stats = graph_data.get("stats", {})
n_memories  = stats.get("memories", 0)
n_entities  = stats.get("entities", 0)
n_rels      = stats.get("relationships", 0)
total_nodes = len(graph_data.get("nodes", []))

# ── Stats row ──────────────────────────────────────────────────────────────────
st.markdown(
    f'<div class="stat-row">'
    f'<div class="stat-pill"><div class="stat-pill-value">{total_nodes}</div>'
    f'<div class="stat-pill-label">Total nodes</div></div>'
    f'<div class="stat-pill"><div class="stat-pill-value">{n_memories}</div>'
    f'<div class="stat-pill-label">Memory nodes</div></div>'
    f'<div class="stat-pill"><div class="stat-pill-value">{n_entities}</div>'
    f'<div class="stat-pill-label">Entities</div></div>'
    f'<div class="stat-pill"><div class="stat-pill-value">{n_rels}</div>'
    f'<div class="stat-pill-label">Relationships</div></div>'
    f'</div>',
    unsafe_allow_html=True,
)

# ── Empty state ────────────────────────────────────────────────────────────────
if not graph_data.get("nodes"):
    st.info(
        "🧠 No graph data found for this user yet.\n\n"
        "Start chatting on the **Chat** page — every conversation extracts entities "
        "and builds the knowledge graph automatically."
    )
    st.stop()

# ── Graph canvas ───────────────────────────────────────────────────────────────
selected_id = st.session_state.get("graph_selected_node")

nodes, edges, config = graph_utils.build_agraph(
    graph_data,
    selected_node_id=selected_id,
    height=canvas_height,
)

# agraph() returns the last-clicked node ID (or None)
try:
    from streamlit_agraph import agraph
    clicked = agraph(nodes=nodes, edges=edges, config=config)
except Exception as e:
    st.error(f"Graph render error: {e}")
    clicked = None

if clicked and clicked != selected_id:
    st.session_state["graph_selected_node"] = clicked
    st.rerun()

# ── Detail panel below graph ───────────────────────────────────────────────────
if selected_id:
    node = graph_utils.node_info(selected_id, graph_data)
    if node:
        st.divider()
        col_info, col_memories = st.columns([1, 2])

        with col_info:
            ntype = node.get("node_type", "")
            icon = {"User": "👤", "Memory": "💭", "Entity": "🏷️"}.get(ntype, "●")
            st.markdown(
                f'<div style="background:{PALETTE["surface"]};border:1px solid {PALETTE["border"]};'
                f'border-radius:8px;padding:16px">'
                f'<div style="font-size:11px;text-transform:uppercase;letter-spacing:1px;'
                f'color:{PALETTE["text_muted"]};margin-bottom:8px">{icon} {ntype}</div>'
                f'<div style="font-size:16px;font-weight:600;color:{PALETTE["text"]};margin-bottom:12px">'
                f'{node.get("label","")}</div>',
                unsafe_allow_html=True,
            )

            # Show type-specific fields
            if ntype == "Entity" and node.get("entity_type"):
                st.markdown(
                    f'<div style="font-size:12px;color:{PALETTE["text_muted"]}">'
                    f'Type: <code>{node["entity_type"]}</code></div>',
                    unsafe_allow_html=True,
                )
            if ntype == "Memory" and node.get("content"):
                st.markdown(
                    f'<div style="font-size:13px;color:{PALETTE["text"]};margin-top:8px;'
                    f'font-style:italic">"{node["content"]}"</div>',
                    unsafe_allow_html=True,
                )

            st.markdown("</div>", unsafe_allow_html=True)

            if st.button("✕ Deselect", key="deselect_node"):
                st.session_state.pop("graph_selected_node", None)
                st.rerun()

        with col_memories:
            # Show related memories
            st.markdown(
                f'<p class="section-title">Related Memories</p>',
                unsafe_allow_html=True,
            )

            ntype = node.get("node_type", "")

            if ntype == "Memory":
                # This IS a memory — show it directly
                content = node.get("content", "")
                if content:
                    st.markdown(
                        f'<div class="mem-card">'
                        f'<div class="mem-card-content">{content}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.caption("No content stored for this memory node.")

            elif ntype in ("Entity", "User"):
                # Find Memory nodes connected to this node via edges
                node_id = node["id"]
                connected_mem_ids: set[str] = set()

                for e in graph_data.get("edges", []):
                    if e["rel_type"] in ("MENTIONS", "HAS_MEMORY"):
                        if e["target"] == node_id or e["source"] == node_id:
                            other = e["source"] if e["target"] == node_id else e["target"]
                            if other.startswith("mem:"):
                                connected_mem_ids.add(other)

                mem_nodes = [
                    n for n in graph_data.get("nodes", [])
                    if n["id"] in connected_mem_ids and n.get("content")
                ]

                if not mem_nodes:
                    # Fallback: semantic search for entities
                    try:
                        results = api.search_memories(
                            query=node.get("label", ""),
                            user_id=user_id,
                            agent_id=agent_filter,
                            top_k=5,
                        )
                        for mem in results:
                            badge = theme.type_badge(mem["memory_type"])
                            score = int(mem["score"] * 100)
                            st.markdown(
                                f'<div class="mem-card">'
                                f'<div class="mem-card-content">{mem["content"]}</div>'
                                f'<div class="mem-card-meta">{badge}'
                                f'<span style="font-size:11px;color:{PALETTE["text_muted"]}">'
                                f'{score}% match</span></div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
                    except Exception:
                        st.caption("No related memories found.")
                else:
                    for mn in mem_nodes:
                        st.markdown(
                            f'<div class="mem-card">'
                            f'<div class="mem-card-content">{mn["content"]}</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
            else:
                st.caption("Select a node in the graph to see its related memories.")
    else:
        # Node was deselected or not found
        st.session_state.pop("graph_selected_node", None)

# ── Refresh button ─────────────────────────────────────────────────────────────
st.divider()
col_r, _ = st.columns([1, 5])
if col_r.button("🔄 Refresh graph", use_container_width=True):
    st.session_state.pop("graph_selected_node", None)
    st.rerun()
