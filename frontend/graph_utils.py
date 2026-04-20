"""Utilities for mapping Neo4j graph data → streamlit-agraph nodes/edges."""
from __future__ import annotations

from typing import Optional

from streamlit_agraph import Node, Edge, Config

# ── Node styling by type ───────────────────────────────────────────────────────

_USER_COLOR     = "#0969DA"   # primary blue (readable on light canvas)
_MEMORY_COLOR   = "#EFF2F5"   # light card background
_MEMORY_BORDER  = "#8CA0B3"   # muted slate border
_ENTITY_COLORS: dict[str, str] = {
    "PERSON":     "#6E40C9",  # deep purple
    "TOPIC":      "#1A7F37",  # forest green
    "PREFERENCE": "#9A3FCF",  # violet
    "EVENT":      "#9A6700",  # amber-brown
    "PLACE":      "#C4391A",  # brick red
    "TOOL":       "#0E7490",  # teal
    "SKILL":      "#0969DA",  # blue
    "UNKNOWN":    "#636C76",  # gray
    "":           "#636C76",
}

_REL_COLORS: dict[str, str] = {
    "HAS_MEMORY":  "#8CA0B3",  # soft slate
    "MENTIONS":    "#A0ADB8",  # lighter slate
    "RELATED_TO":  "#0969DA",  # primary blue
    "CONTRADICTS": "#CF222E",  # red
}


def _entity_color(entity_type: str) -> str:
    return _ENTITY_COLORS.get((entity_type or "").upper(), _ENTITY_COLORS[""])


def build_agraph(
    graph_data: dict,
    selected_node_id: Optional[str] = None,
    height: int = 580,
) -> tuple[list[Node], list[Edge], Config]:
    """
    Convert the /v1/graph JSON response into streamlit-agraph Node/Edge lists
    and a Config object ready to pass directly to agraph().

    Args:
        graph_data:       Dict from api.get_graph() — keys: nodes, edges, stats
        selected_node_id: Highlight this node (shows a ring around it)
        height:           Canvas height in pixels

    Returns:
        (nodes, edges, config)
    """
    raw_nodes: list[dict] = graph_data.get("nodes", [])
    raw_edges: list[dict] = graph_data.get("edges", [])

    nodes: list[Node] = []
    edges: list[Edge] = []

    for n in raw_nodes:
        ntype = n.get("node_type", "")
        nid   = n["id"]
        label = n.get("label", nid)
        is_selected = (nid == selected_node_id)

        if ntype == "User":
            nodes.append(Node(
                id=nid,
                label=label,
                size=32,
                color=_USER_COLOR,
                font={"color": "#FFFFFF", "size": 13, "bold": True},
                borderWidth=3 if is_selected else 2,
                borderWidthSelected=4,
            ))

        elif ntype == "Memory":
            content = n.get("content", "")
            # Use content snippet as label so nodes are human-readable
            if content:
                visible = content[:30] + "…" if len(content) > 30 else content
            else:
                visible = n.get("label", nid[:8])
            nodes.append(Node(
                id=nid,
                label=visible,
                title=content or visible,   # full content on hover
                size=18,
                color={"background": _MEMORY_COLOR, "border": _MEMORY_BORDER,
                       "highlight": {"background": "#D0D7DE", "border": _USER_COLOR}},
                shape="box",
                font={"color": "#1F2328", "size": 11},
                borderWidth=3 if is_selected else 1,
            ))

        else:
            # Entity node — colour by entity_type
            etype = (n.get("entity_type") or "").upper()
            color = _entity_color(etype)
            nodes.append(Node(
                id=nid,
                label=label,
                title=f"[{etype or 'ENTITY'}] {label}",
                size=22,
                color={"background": color, "border": color,
                       "highlight": {"background": color, "border": "#1F2328"}},
                font={"color": "#FFFFFF", "size": 12},
                borderWidth=3 if is_selected else 1,
            ))

    for e in raw_edges:
        rel  = e.get("rel_type", "")
        strength = float(e.get("strength") or 1.0)
        color = _REL_COLORS.get(rel, "#8CA0B3")

        width = 1.0
        dashes = False
        if rel == "RELATED_TO":
            width = 1.0 + strength * 2.5   # 1–3.5 px
        elif rel == "MENTIONS":
            dashes = True
            width = 0.8
        elif rel == "CONTRADICTS":
            dashes = True
            width = 2.0
        elif rel == "HAS_MEMORY":
            width = 0.6

        edges.append(Edge(
            source=e["source"],
            target=e["target"],
            label=rel if rel not in ("HAS_MEMORY", "MENTIONS") else "",
            color=color,
            width=width,
            dashes=dashes,
            arrows="to",
            smooth={"type": "curvedCW", "roundness": 0.2},
        ))

    config = Config(
        width="100%",
        height=height,
        directed=True,
        hierarchical=False,
        nodeHighlightBehavior=True,
        highlightColor="#0969DA",
        collapsible=False,
        node={"labelProperty": "label"},
        link={"labelProperty": "label", "renderLabel": True},
        physics={
            "enabled": True,
            "barnesHut": {
                "gravitationalConstant": -3000,
                "centralGravity": 0.3,
                "springLength": 120,
                "springConstant": 0.04,
                "damping": 0.09,
            },
            "stabilization": {"iterations": 150},
        },
        backgroundColor="#F6F8FA",
    )

    return nodes, edges, config


def node_info(node_id: str, graph_data: dict) -> Optional[dict]:
    """Return the raw node dict for a given id, or None."""
    for n in graph_data.get("nodes", []):
        if n["id"] == node_id:
            return n
    return None
