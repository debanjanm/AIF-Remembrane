"""Settings & diagnostics — light theme."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
import api
import theme
import sidebar
from theme import PALETTE

st.set_page_config(
    page_title="Remembrane — Settings",
    page_icon="⚙️",
    layout="wide",
)
theme.inject_css()

with st.sidebar:
    user_id, agent_id = sidebar.render_sidebar("Settings")
    st.divider()
    st.markdown('<p class="section-title">Connection</p>', unsafe_allow_html=True)
    st.session_state.api_base_url = st.text_input(
        "API URL",
        value=st.session_state.get("api_base_url", "http://localhost:8000"),
    )

st.markdown('<h1 class="page-title">Settings & Diagnostics</h1>', unsafe_allow_html=True)

# ── Service status grid (4 services) ──────────────────────────────────────────
st.markdown(
    '<p class="section-title" style="margin-top:16px">Service Status</p>',
    unsafe_allow_html=True,
)

try:
    h = api.health()
    api_ok = h.get("status") == "ok"
except Exception:
    h = {}
    api_ok = False

chroma_ok = neo4j_ok = openrouter_ok = False
try:
    r = api.ready()
    chroma_ok     = bool(r.get("chroma",      False))
    neo4j_ok      = bool(r.get("neo4j",       False))
    openrouter_ok = bool(r.get("openrouter",  False))
except Exception:
    pass

services = [
    ("FastAPI",     api_ok,        "⚡"),
    ("ChromaDB",    chroma_ok,     "🗄️"),
    ("Neo4j",       neo4j_ok,      "🕸️"),
    ("OpenRouter",  openrouter_ok, "🤖"),
]

cols = st.columns(4)
for col, (name, ok, icon) in zip(cols, services):
    dot   = "🟢" if ok else "🔴"
    label = "Online" if ok else "Offline"
    bg    = "#F0FDF4" if ok else "#FFF1F2"
    border = "#86EFAC" if ok else "#FDA4AF"
    col.markdown(
        f'<div style="background:{bg};border:1px solid {border};border-radius:8px;'
        f'padding:16px;text-align:center">'
        f'<div style="font-size:11px;text-transform:uppercase;letter-spacing:1px;'
        f'color:{PALETTE["text_muted"]};margin-bottom:8px">{icon} {name}</div>'
        f'<div style="font-size:26px;line-height:1;margin-bottom:6px">{dot}</div>'
        f'<div style="font-size:13px;font-weight:600;color:{PALETTE["text"]}">{label}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

if api_ok:
    st.caption(f"API version: `{h.get('version', '?')}` · uptime nominal")

st.divider()

# ── Graph stats ────────────────────────────────────────────────────────────────
st.markdown('<p class="section-title">Knowledge Graph Stats</p>', unsafe_allow_html=True)

gs = api.get_graph_stats()

g1, g2, g3, g4 = st.columns(4)
for col, label, val, icon in [
    (g1, "Users",         gs.get("users",         0), "👤"),
    (g2, "Memory Nodes",  gs.get("memories",       0), "💭"),
    (g3, "Entities",      gs.get("entities",       0), "🏷️"),
    (g4, "Relationships", gs.get("relationships",  0), "🔗"),
]:
    col.markdown(
        f'<div class="stat-pill" style="text-align:center">'
        f'<div style="font-size:20px;margin-bottom:4px">{icon}</div>'
        f'<div class="stat-pill-value">{val}</div>'
        f'<div class="stat-pill-label">{label}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

st.divider()

# ── Connection form ────────────────────────────────────────────────────────────
st.markdown('<p class="section-title">Connection</p>', unsafe_allow_html=True)
with st.form("connection_form"):
    new_url = st.text_input(
        "API base URL",
        value=st.session_state.get("api_base_url", "http://localhost:8000"),
    )
    key_enabled = st.toggle(
        "Enable API key auth",
        value=st.session_state.get("api_key_enabled", False),
    )
    new_key = st.text_input(
        "API key",
        value=st.session_state.get("api_key", ""),
        type="password",
        disabled=not key_enabled,
    )
    if st.form_submit_button("Save", type="primary"):
        st.session_state.api_base_url    = new_url
        st.session_state.api_key_enabled = key_enabled
        st.session_state.api_key         = new_key
        st.success("Settings saved.")

st.divider()

# ── Debug: Memory Context Inspector ───────────────────────────────────────────
st.markdown('<p class="section-title">Memory Context Inspector</p>', unsafe_allow_html=True)
st.caption("See exactly what memory context the agent would receive for any query.")

with st.form("debug_form"):
    d_user  = st.text_input("User ID",  value=user_id)
    d_agent = st.text_input("Agent ID", value=agent_id)
    d_query = st.text_input("Query", placeholder="What are this user's preferences?")
    d_top_k = st.slider("Top K", 1, 20, 8)
    if st.form_submit_button("Fetch context"):
        if d_query:
            with st.spinner("Fetching…"):
                try:
                    ctx = api.get_context(
                        agent_id=d_agent,
                        query=d_query,
                        user_id=d_user,
                        top_k=d_top_k,
                    )
                    context_text = ctx.get("context", "")
                    if context_text:
                        st.text_area("Context", value=context_text, height=250)
                    else:
                        st.info("No memories found for this query.")
                except Exception as e:
                    st.error(f"Failed: {e}")

st.divider()

# ── API Reference ──────────────────────────────────────────────────────────────
st.markdown('<p class="section-title">API Reference</p>', unsafe_allow_html=True)
base = st.session_state.get("api_base_url", "http://localhost:8000")
c1, c2 = st.columns(2)
c1.markdown(f"[📖 Swagger UI]({base}/docs)")
c2.markdown(f"[📗 ReDoc]({base}/redoc)")

st.divider()

# ── Danger Zone ────────────────────────────────────────────────────────────────
st.markdown(
    '<p class="section-title" style="color:#CF222E">Danger Zone</p>',
    unsafe_allow_html=True,
)
st.markdown(
    f'<div style="background:#FFF1F2;border:1px solid #FDA4AF;border-radius:8px;padding:16px">'
    f'<div style="font-size:14px;font-weight:600;color:#9F1239;margin-bottom:4px">'
    f'Delete User Data</div>'
    f'<div style="font-size:13px;color:#BE123C">'
    f'Permanently removes <strong>all memories</strong> from ChromaDB and '
    f'<strong>all graph nodes</strong> (User + MemoryRef) from Neo4j for the '
    f'selected user. This cannot be undone.</div>'
    f'</div>',
    unsafe_allow_html=True,
)
st.markdown("<br>", unsafe_allow_html=True)

known_users = api.list_users()
del_options = known_users if known_users else [user_id]
del_user_choice = st.selectbox(
    "Select user to delete",
    options=del_options,
    key="danger_user_select",
)

if st.button("🗑️ Delete this user", type="secondary", key="danger_delete_btn"):
    st.session_state["confirm_delete_user"] = del_user_choice

if st.session_state.get("confirm_delete_user"):
    target = st.session_state["confirm_delete_user"]
    st.warning(
        f"⚠️ You are about to permanently delete **all data for `{target}`** "
        f"from both ChromaDB and Neo4j. This cannot be undone."
    )
    yes_col, no_col = st.columns(2)
    if yes_col.button("Yes, delete permanently", type="primary", key="danger_confirm_yes"):
        with st.spinner(f"Deleting all data for {target}…"):
            try:
                result = api.delete_user(target)
                st.success(
                    f"Deleted user `{target}` — "
                    f"{result.get('chroma_deleted', 0)} memories from ChromaDB, "
                    f"{result.get('graph_deleted', 0)} nodes from Neo4j."
                )
                st.session_state.pop("confirm_delete_user", None)
                # If we just deleted the active user, reset to a safe default
                if st.session_state.get("user_id") == target:
                    st.session_state.user_id = "user-1"
                st.rerun()
            except Exception as e:
                st.error(f"Delete failed: {e}")
    if no_col.button("Cancel", key="danger_confirm_no"):
        st.session_state.pop("confirm_delete_user", None)
        st.rerun()
