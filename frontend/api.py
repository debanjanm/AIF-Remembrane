"""Thin wrapper around the AIF-Remembrane REST API for use in Streamlit pages."""
from __future__ import annotations

from typing import Any, Iterator, Optional

import requests
import streamlit as st


def _base() -> str:
    return st.session_state.get("api_base_url", "http://localhost:8000")


def _headers() -> dict:
    h = {"Content-Type": "application/json"}
    if st.session_state.get("api_key_enabled") and st.session_state.get("api_key"):
        h["X-API-Key"] = st.session_state["api_key"]
    return h


def _get(path: str, params: Optional[dict] = None) -> Any:
    r = requests.get(f"{_base()}{path}", params=params, headers=_headers(), timeout=30)
    r.raise_for_status()
    return r.json()


def _post(path: str, body: dict) -> Any:
    r = requests.post(f"{_base()}{path}", json=body, headers=_headers(), timeout=60)
    r.raise_for_status()
    return r.json()


def _delete(path: str, params: Optional[dict] = None) -> Any:
    r = requests.delete(f"{_base()}{path}", params=params, headers=_headers(), timeout=30)
    if r.status_code == 204:
        return {}
    r.raise_for_status()
    return r.json()


# ── Health ─────────────────────────────────────────────────────────────────────

def health() -> dict:
    return _get("/health")


def ready() -> dict:
    return _get("/ready")


# ── Chat ───────────────────────────────────────────────────────────────────────

def chat(
    agent_id: str,
    message: str,
    user_id: str,
    run_id: Optional[str] = None,
    system_prompt: Optional[str] = None,
    conversation_history: Optional[list] = None,
) -> dict:
    return _post(
        f"/v1/agents/{agent_id}/chat",
        {
            "message": message,
            "user_id": user_id,
            "run_id": run_id,
            "stream": False,
            "system_prompt": system_prompt or None,
            "conversation_history": conversation_history or [],
        },
    )


def stream_chat(
    agent_id: str,
    message: str,
    user_id: str,
    run_id: Optional[str] = None,
    system_prompt: Optional[str] = None,
    conversation_history: Optional[list] = None,
) -> Iterator[str]:
    """Yields text chunks from the SSE stream.

    If the server sends an error event (JSON with 'error' key), raises
    RuntimeError so the Streamlit UI can display it cleanly.
    """
    import json as _json

    payload = {
        "message": message,
        "user_id": user_id,
        "run_id": run_id,
        "stream": True,
        "system_prompt": system_prompt or None,
        "conversation_history": conversation_history or [],
    }
    with requests.post(
        f"{_base()}/v1/agents/{agent_id}/chat",
        json=payload,
        headers=_headers(),
        stream=True,
        timeout=120,
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            text = line.decode("utf-8") if isinstance(line, bytes) else line
            if not text.startswith("data:"):
                continue
            # SSE format: "data: <content>" — skip exactly 6 chars ("data: ")
            # so that leading spaces that are part of the token text are preserved.
            # Using text[5:].strip() would eat those spaces and smash words together.
            after_prefix = text[5:]  # remove "data:"
            chunk = after_prefix[1:] if after_prefix.startswith(" ") else after_prefix
            if chunk == "[DONE]":
                break
            if not chunk:
                continue
            # Check for server-side error events
            try:
                parsed = _json.loads(chunk)
                if isinstance(parsed, dict) and "error" in parsed:
                    raise RuntimeError(parsed["error"])
            except (ValueError, KeyError):
                pass  # not JSON — it's a normal text chunk
            yield chunk


def get_context(
    agent_id: str,
    query: str,
    user_id: str,
    run_id: Optional[str] = None,
    top_k: int = 8,
) -> dict:
    return _post(
        f"/v1/agents/{agent_id}/context",
        {"query": query, "user_id": user_id, "run_id": run_id, "top_k": top_k},
    )


# ── Memories ───────────────────────────────────────────────────────────────────

def list_memories(
    user_id: str,
    agent_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> list[dict]:
    params: dict = {"user_id": user_id}
    if agent_id:
        params["agent_id"] = agent_id
    if run_id:
        params["run_id"] = run_id
    return _get("/v1/memories", params=params)


def search_memories(
    query: str,
    user_id: str,
    agent_id: Optional[str] = None,
    run_id: Optional[str] = None,
    top_k: int = 10,
) -> list[dict]:
    return _post(
        "/v1/memories/search",
        {
            "query": query,
            "user_id": user_id,
            "agent_id": agent_id,
            "run_id": run_id,
            "top_k": top_k,
        },
    )


def delete_memory(memory_id: str) -> None:
    _delete(f"/v1/memories/{memory_id}")


def delete_all_memories(
    user_id: str,
    agent_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> dict:
    params: dict = {"user_id": user_id}
    if agent_id:
        params["agent_id"] = agent_id
    if run_id:
        params["run_id"] = run_id
    return _delete("/v1/memories", params=params)


def list_users() -> list[str]:
    """Return all known user IDs from Neo4j via the graph router."""
    try:
        return _get("/v1/users")
    except Exception:
        return []


def delete_user(user_id: str) -> dict:
    """Permanently delete all memories and graph data for a user."""
    return _delete(f"/v1/users/{user_id}")


def get_graph(user_id: str, agent_id: Optional[str] = None) -> dict:
    """Fetch the entity-relationship graph for a user."""
    params: dict = {"user_id": user_id}
    if agent_id:
        params["agent_id"] = agent_id
    return _get("/v1/graph", params=params)


def get_graph_stats() -> dict:
    """Return global Neo4j node/relationship counts."""
    try:
        return _get("/v1/graph/stats")
    except Exception:
        return {"entities": 0, "memories": 0, "relationships": 0, "users": 0}
