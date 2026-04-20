"""Chat page — light theme with memory chip and per-service status."""
from __future__ import annotations

import re
import sys
import uuid
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import api
import theme
import sidebar

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Remembrane — Chat",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)
theme.inject_css()

# ── Session state defaults ─────────────────────────────────────────────────────
if "api_base_url" not in st.session_state:
    st.session_state.api_base_url = "http://localhost:8000"
if "api_key_enabled" not in st.session_state:
    st.session_state.api_key_enabled = False
if "api_key" not in st.session_state:
    st.session_state.api_key = ""
if "user_id" not in st.session_state:
    st.session_state.user_id = "user-1"
if "agent_id" not in st.session_state:
    st.session_state.agent_id = "assistant"
if "run_id" not in st.session_state:
    st.session_state.run_id = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []
if "system_prompt" not in st.session_state:
    st.session_state.system_prompt = ""
if "streaming" not in st.session_state:
    st.session_state.streaming = True


def _count_memories(context_text: str) -> int:
    """Count numbered memory entries in a synthesized context string."""
    return len(re.findall(r"^\d+\.", context_text, re.MULTILINE))


def _pre_fetch_memory_count(agent_id: str, query: str, user_id: str, run_id: str) -> int:
    """Call get_context to count how many memories the agent will recall."""
    try:
        result = api.get_context(
            agent_id=agent_id,
            query=query,
            user_id=user_id,
            run_id=run_id,
        )
        return _count_memories(result.get("context", ""))
    except Exception:
        return 0


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    user_id, agent_id = sidebar.render_sidebar("Chat")

    st.divider()
    st.markdown('<p class="section-title">Session</p>', unsafe_allow_html=True)
    col1, col2 = st.columns([3, 1])
    col1.text_input(
        "Run ID",
        value=st.session_state.run_id[:12] + "…",
        disabled=True,
        label_visibility="collapsed",
    )
    if col2.button("↺", help="New session"):
        st.session_state.run_id = str(uuid.uuid4())
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.markdown('<p class="section-title">Agent</p>', unsafe_allow_html=True)
    st.session_state.streaming = st.toggle("Stream response", value=st.session_state.streaming)
    with st.expander("System prompt"):
        st.session_state.system_prompt = st.text_area(
            "",
            value=st.session_state.system_prompt,
            height=100,
            label_visibility="collapsed",
            placeholder="Leave blank for default…",
        )

    st.divider()
    st.markdown('<p class="section-title">Connection</p>', unsafe_allow_html=True)
    st.session_state.api_base_url = st.text_input(
        "API URL", value=st.session_state.api_base_url, label_visibility="collapsed"
    )

    st.divider()
    if st.button("🗑️ Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ── Page header ────────────────────────────────────────────────────────────────
st.markdown('<h1 class="page-title">Chat</h1>', unsafe_allow_html=True)
st.markdown(
    f'<p class="page-subtitle">User <code>{user_id}</code> · Agent <code>{agent_id}</code>'
    f' · Session <code>{st.session_state.run_id[:8]}…</code></p>',
    unsafe_allow_html=True,
)

# ── Render chat history ────────────────────────────────────────────────────────
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        # Re-render memory chip for assistant messages
        if msg["role"] == "assistant":
            chip = theme.memory_chip(msg.get("memories_used", 0))
            if chip:
                st.markdown(chip, unsafe_allow_html=True)

# ── Chat input ─────────────────────────────────────────────────────────────────
if prompt := st.chat_input("Message the agent…"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Pre-fetch memory count (same vector search the agent runs internally)
    memories_count = _pre_fetch_memory_count(
        agent_id=agent_id,
        query=prompt,
        user_id=user_id,
        run_id=st.session_state.run_id,
    )

    system_prompt = st.session_state.system_prompt.strip() or None
    prior_history = st.session_state.messages[:-1]
    response_text = ""

    with st.chat_message("assistant"):
        if st.session_state.streaming:
            try:
                chunks = api.stream_chat(
                    agent_id=agent_id,
                    message=prompt,
                    user_id=user_id,
                    run_id=st.session_state.run_id,
                    system_prompt=system_prompt,
                    conversation_history=prior_history,
                )
                response_text = st.write_stream(chunks)
            except Exception as e:
                st.error(f"Stream error: {e}")
        else:
            with st.spinner("Thinking…"):
                try:
                    result = api.chat(
                        agent_id=agent_id,
                        message=prompt,
                        user_id=user_id,
                        run_id=st.session_state.run_id,
                        system_prompt=system_prompt,
                        conversation_history=prior_history,
                    )
                    response_text = result["response"]
                    st.markdown(response_text)
                except Exception as e:
                    st.error(f"Error: {e}")

        # Memory chip — shown inside the assistant bubble
        if response_text:
            chip = theme.memory_chip(memories_count)
            if chip:
                st.markdown(chip, unsafe_allow_html=True)

    if response_text:
        st.session_state.messages.append({
            "role": "assistant",
            "content": response_text,
            "memories_used": memories_count,
        })

# ── Memory context peek (collapsed expander at bottom) ─────────────────────────
with st.expander("🔍 Memory context for last message", expanded=False):
    if st.session_state.messages:
        last_user = next(
            (m["content"] for m in reversed(st.session_state.messages) if m["role"] == "user"),
            None,
        )
        if last_user:
            try:
                ctx = api.get_context(
                    agent_id=agent_id,
                    query=last_user,
                    user_id=user_id,
                    run_id=st.session_state.run_id,
                )
                context_text = ctx.get("context", "")
                if context_text:
                    st.markdown(context_text)
                else:
                    st.caption("No memories retrieved for this query.")
            except Exception as e:
                st.warning(f"Could not fetch context: {e}")
    else:
        st.caption("Send a message first.")
