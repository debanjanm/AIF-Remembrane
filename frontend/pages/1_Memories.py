"""Memory browser — dark themed with stats, badges, and table view."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
import api
import theme
import sidebar

st.set_page_config(
    page_title="Remembrane — Memories",
    page_icon="🗂️",
    layout="wide",
)
theme.inject_css()

with st.sidebar:
    user_id, agent_id = sidebar.render_sidebar("Memory Browser")

# ── Page header ────────────────────────────────────────────────────────────────
st.markdown('<h1 class="page-title">Memory Browser</h1>', unsafe_allow_html=True)
st.markdown(
    f'<p class="page-subtitle">User <code>{user_id}</code> · Agent <code>{agent_id}</code></p>',
    unsafe_allow_html=True,
)

# ── Load memories (cross-session: no run_id) ───────────────────────────────────
try:
    memories = api.list_memories(user_id=user_id, agent_id=agent_id or None)
except Exception as e:
    st.error(f"Could not load memories: {e}")
    memories = []

# ── Stats row ──────────────────────────────────────────────────────────────────
if memories:
    type_counts: dict[str, int] = {}
    for m in memories:
        type_counts[m["memory_type"]] = type_counts.get(m["memory_type"], 0) + 1
    avg_conf = sum(m["confidence"] for m in memories) / len(memories)

    st.markdown(
        f'<div class="stat-row">'
        f'<div class="stat-pill"><div class="stat-pill-value">{len(memories)}</div>'
        f'<div class="stat-pill-label">Total memories</div></div>'
        + "".join(
            f'<div class="stat-pill">'
            f'<div class="stat-pill-value" style="font-size:18px">{v}</div>'
            f'<div class="stat-pill-label">{k}</div></div>'
            for k, v in sorted(type_counts.items())
        )
        + f'<div class="stat-pill">'
        f'<div class="stat-pill-value" style="font-size:18px">{avg_conf:.0%}</div>'
        f'<div class="stat-pill-label">Avg confidence</div></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

# ── Toolbar ────────────────────────────────────────────────────────────────────
c_refresh, c_del = st.columns([1, 1])

if c_refresh.button("🔄 Refresh", use_container_width=True):
    st.rerun()

if c_del.button("🗑️ Delete all", type="secondary", use_container_width=True):
    st.session_state["confirm_delete_all"] = True

if st.session_state.get("confirm_delete_all"):
    st.warning("⚠️ This will permanently delete ALL memories for this user. Are you sure?")
    y, n = st.columns(2)
    if y.button("Yes, delete all", type="primary", use_container_width=True):
        try:
            result = api.delete_all_memories(
                user_id=user_id,
                agent_id=agent_id or None,
            )
            st.success(f"Deleted {result.get('deleted', 0)} memories")
            st.session_state["confirm_delete_all"] = False
            for key in ("mem_text_filter", "mem_type_filter"):
                st.session_state.pop(key, None)
            st.rerun()
        except Exception as e:
            st.error(str(e))
    if n.button("Cancel", use_container_width=True):
        st.session_state["confirm_delete_all"] = False
        st.rerun()

# ── Tabs ───────────────────────────────────────────────────────────────────────
tab_cards, tab_table, tab_search = st.tabs(["📋 Cards", "📊 Table", "🔍 Semantic Search"])

# ── Tab 1: Cards ───────────────────────────────────────────────────────────────
with tab_cards:
    if not memories:
        st.info("No memories stored yet. Start chatting to create some!")
    else:
        f_text, f_type = st.columns([3, 2])
        text_filter = f_text.text_input(
            "Filter by content",
            placeholder="Search…",
            key="mem_text_filter",
        )
        all_types = sorted({m["memory_type"] for m in memories})
        saved = st.session_state.get("mem_type_filter", all_types)
        valid_saved = [t for t in saved if t in all_types] or all_types
        selected_types = f_type.multiselect(
            "Filter by type",
            options=all_types,
            default=valid_saved,
            key="mem_type_filter",
        )

        filtered = [
            m for m in memories
            if m["memory_type"] in (selected_types or all_types)
            and (not text_filter or text_filter.lower() in m["content"].lower())
        ]
        st.caption(f"Showing **{len(filtered)}** of {len(memories)} memories")

        for mem in filtered:
            badge = theme.type_badge(mem["memory_type"])
            conf_bar = theme.confidence_bar(mem["confidence"])
            run_short = (mem.get("run_id") or "—")[:8]
            updated = mem.get("updated_at", "")[:10]

            with st.container():
                col_content, col_action = st.columns([11, 1])
                with col_content:
                    st.markdown(
                        f'<div class="mem-card">'
                        f'<div class="mem-card-content">{mem["content"]}</div>'
                        f'<div class="mem-card-meta">'
                        f'{badge}&nbsp;'
                        f'{conf_bar}'
                        f'<span>Updated: {updated}</span>'
                        f'<span style="font-family:monospace;font-size:11px">Session: {run_short}…</span>'
                        f'</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                with col_action:
                    if st.button("🗑️", key=f"del_{mem['id']}", help="Delete"):
                        try:
                            api.delete_memory(mem["id"])
                            st.toast("Deleted", icon="🗑️")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))

# ── Tab 2: Table view ──────────────────────────────────────────────────────────
with tab_table:
    if not memories:
        st.info("No memories yet.")
    else:
        import pandas as pd

        df = pd.DataFrame([{
            "Content": m["content"],
            "Type": m["memory_type"],
            "Confidence": round(m["confidence"], 2),
            "Updated": m.get("updated_at", "")[:10],
            "Session": (m.get("run_id") or "")[:8],
        } for m in memories])

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Confidence": st.column_config.ProgressColumn(
                    "Confidence", min_value=0, max_value=1, format="%.0f%%"
                ),
                "Content": st.column_config.TextColumn("Content", width="large"),
            },
        )

        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Export CSV", csv, "memories.csv", "text/csv", use_container_width=False
        )

# ── Tab 3: Semantic Search ─────────────────────────────────────────────────────
with tab_search:
    s_col1, s_col2 = st.columns([5, 1])
    query = s_col1.text_input(
        "Search query",
        placeholder="What do you remember about Python?",
        key="mem_search_query",
    )
    top_k = s_col2.number_input("Top K", min_value=1, max_value=50, value=10, key="mem_top_k")

    if st.button("Search", type="primary", disabled=not query, key="mem_search_btn"):
        with st.spinner("Searching…"):
            try:
                results = api.search_memories(
                    query=query,
                    user_id=user_id,
                    agent_id=agent_id or None,
                    top_k=top_k,
                )
                if not results:
                    st.info("No memories found.")
                else:
                    st.success(f"Found {len(results)} memories")
                    for mem in results:
                        score_pct = int(mem["score"] * 100)
                        badge = theme.type_badge(mem["memory_type"])
                        col_score, col_content, col_action = st.columns([1, 8, 1])
                        col_score.markdown(
                            f'<div class="stat-pill">'
                            f'<div class="stat-pill-value" style="font-size:16px">{score_pct}%</div>'
                            f'<div class="stat-pill-label">Match</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        with col_content:
                            st.markdown(
                                f'<div class="mem-card">'
                                f'<div class="mem-card-content">{mem["content"]}</div>'
                                f'<div class="mem-card-meta">{badge}</div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
                        if col_action.button("🗑️", key=f"del_s_{mem['id']}", help="Delete"):
                            try:
                                api.delete_memory(mem["id"])
                                st.toast("Deleted", icon="🗑️")
                                st.rerun()
                            except Exception as e:
                                st.error(str(e))
            except Exception as e:
                st.error(f"Search failed: {e}")
