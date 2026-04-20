"""Shared sidebar renderer for all Remembrane pages.

Call render_sidebar(page_subtitle) inside a `with st.sidebar:` block at the
top of every page.  Returns (user_id, agent_id) so the page can scope its
API calls without duplicating the widget code.
"""
from __future__ import annotations

import streamlit as st
import api
from theme import PALETTE


def _logo() -> None:
    st.markdown(
        '<div class="sidebar-logo">'
        '<span style="font-size:22px">🧠</span>'
        '<span class="sidebar-logo-text">Remem<span>brane</span></span>'
        '</div>',
        unsafe_allow_html=True,
    )


def _backend_status() -> None:
    """Show per-service status pills (API / ChromaDB / Neo4j)."""
    import theme as _theme
    try:
        api.health()
        api_ok = True
    except Exception:
        api_ok = False

    chroma_ok = neo4j_ok = False
    try:
        r = api.ready()
        chroma_ok = bool(r.get("chroma", False))
        neo4j_ok  = bool(r.get("neo4j",  False))
    except Exception:
        pass

    pills = (
        _theme.service_pill("API",     api_ok,    "⚡") + "&nbsp;" +
        _theme.service_pill("Chroma",  chroma_ok, "🗄️") + "&nbsp;" +
        _theme.service_pill("Neo4j",   neo4j_ok,  "🕸️")
    )
    st.markdown(
        f'<div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px">'
        f'{pills}</div>',
        unsafe_allow_html=True,
    )


def _user_selector() -> tuple[str, str]:
    """
    Show a selectbox of known user IDs fetched from Neo4j (via /v1/users).
    Falls back to a free-text input when the backend is unreachable or has
    no users yet.  Returns (user_id, agent_id).
    """
    st.session_state.setdefault("user_id", "user-1")
    st.session_state.setdefault("agent_id", "assistant")

    # ── User selector ──────────────────────────────────────────────────────────
    try:
        known = api.list_users()
    except Exception:
        known = []

    MANUAL = "✏️  Enter manually…"

    if known:
        options = known + [MANUAL]
        current = st.session_state.user_id
        # If the stored user_id is not a known Neo4j user, keep "Enter manually" selected
        if current in known:
            default_idx = options.index(current)
        else:
            default_idx = options.index(MANUAL)

        chosen = st.selectbox(
            "User ID",
            options=options,
            index=default_idx,
            key="user_selector",
        )
        if chosen == MANUAL:
            # Pre-fill with current value when it's a custom (non-Neo4j) ID
            prefill = current if current not in known else ""
            new_uid = st.text_input(
                "Custom user ID",
                value=prefill,
                key="user_id_manual",
            )
        else:
            new_uid = chosen
    else:
        new_uid = st.text_input(
            "User ID",
            value=st.session_state.user_id,
            key="user_id_text",
        )

    new_aid = st.text_input(
        "Agent ID",
        value=st.session_state.agent_id,
        key="agent_id_input",
    )

    # Detect identity changes and clear stale filter state
    if new_uid != st.session_state.user_id or new_aid != st.session_state.agent_id:
        st.session_state.user_id = new_uid
        st.session_state.agent_id = new_aid
        for key in ("mem_text_filter", "mem_type_filter"):
            st.session_state.pop(key, None)
        st.rerun()

    return st.session_state.user_id, st.session_state.agent_id


def render_sidebar(page_subtitle: str = "") -> tuple[str, str]:
    """
    Render the shared sidebar chrome (logo, status, identity).

    Usage:
        with st.sidebar:
            user_id, agent_id = render_sidebar("Memory Browser")
            # … page-specific sidebar widgets below …

    Returns (user_id, agent_id).
    """
    _logo()
    if page_subtitle:
        st.markdown(
            f'<p style="font-size:12px;color:{PALETTE["text_muted"]};'
            f'margin:-6px 0 8px;padding-left:30px">{page_subtitle}</p>',
            unsafe_allow_html=True,
        )
    _backend_status()
    st.divider()
    st.markdown(
        f'<p class="section-title" style="color:{PALETTE["text_muted"]}">Identity</p>',
        unsafe_allow_html=True,
    )
    return _user_selector()
