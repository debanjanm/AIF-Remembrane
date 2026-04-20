"""Shared theme CSS for all Remembrane Streamlit pages.

Import and call inject_css() at the top of every page, immediately after
st.set_page_config(). All class names referenced here (.badge, .mem-card,
.stat-pill, etc.) can be used freely in st.markdown(..., unsafe_allow_html=True)
blocks throughout the app.
"""
from __future__ import annotations

import streamlit as st

# ── Colour palette (clean light theme) ────────────────────────────────────────
PALETTE = {
    "bg":            "#F6F8FA",   # page background — light gray
    "surface":       "#FFFFFF",   # card / panel background
    "surface2":      "#EAEEF2",   # inputs, hover, subtle fills
    "border":        "#D0D7DE",   # borders and dividers
    "accent":        "#0969DA",   # primary blue (readable on white)
    "accent_dim":    "#0550AE",   # darker blue for pressed/active
    "green":         "#1A7F37",
    "red":           "#CF222E",
    "amber":         "#9A6700",
    "purple":        "#6E40C9",
    "teal":          "#0E7490",
    "text":          "#1F2328",   # near-black body text
    "text_muted":    "#636C76",   # secondary text
    "text_subtle":   "#9198A1",   # placeholder / disabled
}

# Memory-type → badge colour (kept saturated — white text on coloured pill)
TYPE_COLORS: dict[str, str] = {
    "user":    "#0969DA",   # blue
    "agent":   "#6E40C9",   # purple
    "run":     "#9A6700",   # amber (session-only)
}

def type_badge(memory_type: str) -> str:
    """Return an HTML badge span for a memory type."""
    color = TYPE_COLORS.get(memory_type, "#636C76")
    label = memory_type.upper()
    return (
        f'<span style="background:{color};color:#fff;border-radius:4px;'
        f'padding:2px 8px;font-size:11px;font-weight:600;letter-spacing:.5px">'
        f'{label}</span>'
    )

def confidence_bar(conf: float) -> str:
    """Return an HTML mini progress bar for a confidence value 0-1."""
    pct = int(conf * 100)
    color = PALETTE["green"] if pct >= 80 else PALETTE["amber"] if pct >= 50 else PALETTE["red"]
    return (
        f'<div style="display:flex;align-items:center;gap:6px">'
        f'<div style="flex:1;height:4px;background:{PALETTE["border"]};border-radius:2px">'
        f'<div style="width:{pct}%;height:4px;background:{color};border-radius:2px"></div>'
        f'</div>'
        f'<span style="font-size:11px;color:{PALETTE["text_muted"]};min-width:32px">{pct}%</span>'
        f'</div>'
    )

def status_dot(ok: bool, label: str) -> str:
    """Return an HTML status pill (green/red dot + label)."""
    color = PALETTE["green"] if ok else PALETTE["red"]
    symbol = "●"
    return (
        f'<span style="display:inline-flex;align-items:center;gap:5px;'
        f'background:{PALETTE["surface2"]};border:1px solid {PALETTE["border"]};'
        f'border-radius:20px;padding:3px 10px;font-size:12px;color:{PALETTE["text"]}">'
        f'<span style="color:{color};font-size:10px">{symbol}</span>{label}'
        f'</span>'
    )


def memory_chip(count: int) -> str:
    """Return an HTML chip showing how many memories were recalled."""
    if count == 0:
        return ""
    label = f"1 memory recalled" if count == 1 else f"{count} memories recalled"
    return (
        f'<div style="margin-top:8px">'
        f'<span class="mem-chip">🧠 {label}</span>'
        f'</div>'
    )


def service_pill(name: str, ok: bool, icon: str = "") -> str:
    """Return a compact service status pill for the sidebar."""
    dot_color = PALETTE["green"] if ok else PALETTE["red"]
    bg = "#F0FDF4" if ok else "#FFF1F2"
    border = "#86EFAC" if ok else "#FDA4AF"
    text_color = "#15803D" if ok else "#BE123C"
    return (
        f'<span style="display:inline-flex;align-items:center;gap:5px;'
        f'background:{bg};border:1px solid {border};border-radius:20px;'
        f'padding:3px 10px;font-size:12px;color:{text_color};font-weight:500">'
        f'<span style="color:{dot_color};font-size:9px">●</span>'
        f'{icon + " " if icon else ""}{name}'
        f'</span>'
    )


_CSS = """
<style>
/* ── Root & layout ────────────────────────────────────────────── */
[data-testid="stAppViewContainer"],
[data-testid="stApp"] {{
    background-color: {bg};
    color: {text};
}}
[data-testid="stHeader"] {{
    background-color: {bg};
    border-bottom: 1px solid {border};
}}
[data-testid="stSidebar"] {{
    background-color: {surface};
    border-right: 1px solid {border};
}}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{
    color: {text_muted};
    font-size: 13px;
}}
section[data-testid="stSidebar"] > div {{
    padding-top: 1.2rem;
}}

/* ── Hide hamburger + footer ──────────────────────────────────── */
#MainMenu, footer, [data-testid="stToolbar"] {{
    visibility: hidden;
}}

/* ── Typography ───────────────────────────────────────────────── */
h1, h2, h3 {{
    color: {text} !important;
    font-weight: 600 !important;
}}
.page-title {{
    font-size: 22px;
    font-weight: 700;
    color: {text};
    padding: 4px 0 4px 12px;
    border-left: 3px solid {accent};
    margin-bottom: 0;
    line-height: 1.3;
}}
.page-subtitle {{
    font-size: 13px;
    color: {text_muted};
    margin-top: 4px;
    padding-left: 15px;
}}
.section-title {{
    font-size: 14px;
    font-weight: 600;
    color: {text_muted};
    text-transform: uppercase;
    letter-spacing: 1px;
    margin: 4px 0 8px;
}}

/* ── Sidebar logo ─────────────────────────────────────────────── */
.sidebar-logo {{
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 0 12px;
}}
.sidebar-logo-text {{
    font-size: 17px;
    font-weight: 700;
    color: {text};
    letter-spacing: -.3px;
}}
.sidebar-logo-text span {{
    color: {accent};
}}

/* ── Memory cards ─────────────────────────────────────────────── */
.mem-card {{
    background: {surface};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 14px 16px;
    margin-bottom: 8px;
    transition: border-color .15s;
}}
.mem-card:hover {{
    border-color: {accent_dim};
}}
.mem-card-content {{
    font-size: 14px;
    color: {text};
    font-weight: 500;
    margin-bottom: 8px;
    line-height: 1.5;
}}
.mem-card-meta {{
    font-size: 12px;
    color: {text_muted};
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
}}

/* ── Stat pills ───────────────────────────────────────────────── */
.stat-row {{
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 16px;
}}
.stat-pill {{
    background: {surface};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 10px 18px;
    text-align: center;
    min-width: 110px;
}}
.stat-pill-value {{
    font-size: 24px;
    font-weight: 700;
    color: {accent};
    line-height: 1.2;
}}
.stat-pill-label {{
    font-size: 11px;
    color: {text_muted};
    text-transform: uppercase;
    letter-spacing: .7px;
    margin-top: 2px;
}}

/* ── Service status cards ─────────────────────────────────────── */
.status-card {{
    background: {surface};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 16px;
    text-align: center;
}}
.status-card-name {{
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 1px;
    color: {text_muted};
    margin-bottom: 8px;
}}
.status-card-indicator {{
    font-size: 28px;
    line-height: 1;
    margin-bottom: 6px;
}}
.status-card-label {{
    font-size: 13px;
    font-weight: 600;
    color: {text};
}}

/* ── Inputs & widgets ─────────────────────────────────────────── */
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea,
[data-testid="stSelectbox"] div[data-baseweb="select"] {{
    background-color: {surface2} !important;
    border-color: {border} !important;
    color: {text} !important;
}}
[data-testid="stTextInput"] input:focus,
[data-testid="stTextArea"] textarea:focus {{
    border-color: {accent} !important;
    box-shadow: 0 0 0 1px {accent} !important;
}}

/* ── Buttons ──────────────────────────────────────────────────── */
[data-testid="baseButton-primary"] {{
    background-color: {accent_dim} !important;
    border-color: {accent_dim} !important;
    color: #fff !important;
}}
[data-testid="baseButton-secondary"] {{
    background-color: transparent !important;
    border-color: {border} !important;
    color: {text} !important;
}}
[data-testid="baseButton-secondary"]:hover {{
    border-color: {accent} !important;
    color: {accent} !important;
}}

/* ── Chat bubbles ─────────────────────────────────────────────── */
[data-testid="stChatMessage"] {{
    background: {surface} !important;
    border: 1px solid {border} !important;
    border-radius: 10px !important;
    padding: 12px 16px !important;
    margin-bottom: 8px !important;
}}

/* ── Memory chip ──────────────────────────────────────────────── */
.mem-chip {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 20px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 500;
    color: #1D4ED8;
}}

/* ── Dataframe ────────────────────────────────────────────────── */
[data-testid="stDataFrame"] {{
    background: {surface};
    border: 1px solid {border};
    border-radius: 8px;
}}
.col_heading {{
    background-color: {surface2} !important;
    color: {text_muted} !important;
    font-size: 12px !important;
    text-transform: uppercase;
    letter-spacing: .7px;
}}

/* ── Tabs ─────────────────────────────────────────────────────── */
[data-testid="stTabs"] [role="tab"] {{
    color: {text_muted};
    font-size: 13px;
    font-weight: 500;
}}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
    color: {accent};
    border-bottom-color: {accent};
}}

/* ── Expander ─────────────────────────────────────────────────── */
[data-testid="stExpander"] {{
    background: {surface};
    border: 1px solid {border} !important;
    border-radius: 8px !important;
}}

/* ── Metrics ─────────────────────────────────────────────────── */
[data-testid="stMetric"] {{
    background: {surface};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 12px 16px !important;
}}
[data-testid="stMetricValue"] {{
    color: {accent} !important;
    font-size: 22px !important;
}}
[data-testid="stMetricLabel"] {{
    color: {text_muted} !important;
    font-size: 12px !important;
    text-transform: uppercase;
    letter-spacing: .7px;
}}

/* ── Dividers ─────────────────────────────────────────────────── */
hr {{
    border-color: {border} !important;
    margin: 12px 0 !important;
}}

/* ── Scrollbars ───────────────────────────────────────────────── */
::-webkit-scrollbar {{ width: 6px; height: 6px; }}
::-webkit-scrollbar-track {{ background: {bg}; }}
::-webkit-scrollbar-thumb {{ background: {border}; border-radius: 3px; }}
::-webkit-scrollbar-thumb:hover {{ background: {text_subtle}; }}

/* ── Toast / alerts ───────────────────────────────────────────── */
[data-testid="stAlert"] {{
    border-radius: 8px !important;
    border-left-width: 3px !important;
}}
</style>
""".format(**PALETTE)


def inject_css() -> None:
    """Inject the dark theme CSS. Call once at the top of every page."""
    st.markdown(_CSS, unsafe_allow_html=True)
