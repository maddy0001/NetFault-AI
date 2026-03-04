"""
main.py

NetFaultAI — Single Entry Point
================================
Run with:
    streamlit run main.py

Phase 2 Changes:
    - incident_ledger replaces binary fault_active as the source of truth
    - _ledger_append() helper tags every verdict with UUID + timestamp
    - fault_active / verdict / active_scenario kept for page backward-compat
      (always mirror the MOST RECENT ledger entry so pages 1–4 need no changes)
    - Sidebar shows live incident count + per-incident summary strip
    - "Clear All Incidents" wipes ledger and resets compat keys
    - active_incident_id lets page 3 drill into a specific incident
"""

import streamlit as st
import sys
import os
import uuid
from datetime import datetime

# ── Path setup ────────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ── Page config (MUST be first Streamlit call) ────────────────────────────────
st.set_page_config(
    page_title     = "NetFault — TANFINET NOC",
    page_icon      = "⚡",
    layout         = "wide",
    initial_sidebar_state = "expanded",
)

# ── Global CSS — Inter font system + enterprise palette ──────────────────────
st.markdown("""
<style>
/* ═══════════════════════════════════════════════════════════════════════
   NETFAULTAI — ENTERPRISE GLOBAL DESIGN SYSTEM v3.0
   Typography:  Inter (all UI text)  |  Roboto Mono (data / logs / IPs)
   Palette:     #060A14 bg  |  #D1D9E6 text  |  #f85149 alarm  |  #1f6feb accent
   Phase 2:     Multi-fault ledger support + incident severity matrix
   ═══════════════════════════════════════════════════════════════════════ */

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Roboto+Mono:wght@300;400;500;600&display=swap');

/* ── Root variables ── */
:root {
    --bg-base:      #060A14 !important;
    --bg-surface:   #0D1117 !important;
    --bg-elevated:  #161B22 !important;
    --bg-border:    #21262D !important;
    --text-primary: #D1D9E6 !important;
    --text-muted:   #8B949E !important;
    --text-dim:     #484F58 !important;
    --alarm:        #f85149 !important;
    --accent:       #1f6feb !important;
    --accent-glow:  rgba(31,111,235,0.25) !important;
    --ok:           #3fb950 !important;
    --warn:         #d29922 !important;
    --mono:         'Roboto Mono', 'Courier New', monospace !important;
    --sans:         'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
}

/* ── Base reset ── */
*, *::before, *::after { box-sizing: border-box !important; }
html, body {
    font-family: var(--sans) !important;
    background: var(--bg-base) !important;
    color: var(--text-primary) !important;
    font-size: 14px !important;
    line-height: 1.6 !important;
    -webkit-font-smoothing: antialiased !important;
}

/* ── Force Inter on ALL Streamlit chrome ── */
[class*="css"],
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
[data-testid="stVerticalBlock"],
.main, .block-container,
.element-container,
.stMarkdown, .stText, .stCaption,
.stSelectbox, .stMultiSelect, .stTextInput,
.stTextArea, .stNumberInput, .stSlider,
.stCheckbox, .stRadio, .stFileUploader,
.stDataFrame, .stTable, .stExpander,
.stTabs, .stTab, .stMetric,
p, span, label, div, li, a, td, th {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    color: #D1D9E6 !important;
}

/* ── Background enforcement ── */
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
.main, .block-container, section.main {
    background: #060A14 !important;
}

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: #0D1117 !important;
    border-right: 1px solid #21262D !important;
}
[data-testid="stSidebar"] *,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] div {
    font-family: 'Inter', sans-serif !important;
    color: #8B949E !important;
}
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] strong,
[data-testid="stSidebar"] b {
    font-family: 'Inter', sans-serif !important;
    font-weight: 600 !important;
    color: #D1D9E6 !important;
}

/* ── Headings — Inter semibold ── */
h1, h2, h3, h4, h5, h6 {
    font-family: 'Inter', sans-serif !important;
    font-weight: 700 !important;
    letter-spacing: -0.025em !important;
    color: #D1D9E6 !important;
    line-height: 1.25 !important;
}
h1 { font-size: 1.875rem !important; }
h2 { font-size: 1.5rem !important; }
h3 { font-size: 1.25rem !important; }
h4 { font-size: 1.1rem !important; }

/* ── Monospace enforcement for data types ── */
code, pre, kbd, samp,
.mono, .monospace,
[data-testid="stCode"],
.stCodeBlock code {
    font-family: 'Roboto Mono', 'Courier New', monospace !important;
    font-size: 0.82rem !important;
    background: #0D1117 !important;
    color: #D1D9E6 !important;
}

/* ── Metric cards ── */
[data-testid="metric-container"] {
    background: #0D1117 !important;
    border: 1px solid #21262D !important;
    border-radius: 10px !important;
    padding: 14px 16px !important;
    font-family: 'Inter', sans-serif !important;
}
[data-testid="metric-container"] label,
[data-testid="metric-container"] [data-testid="stMetricLabel"] {
    color: #8B949E !important;
    font-size: 0.72rem !important;
    font-weight: 500 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.06em !important;
    font-family: 'Inter', sans-serif !important;
}
[data-testid="metric-container"] [data-testid="stMetricValue"] {
    color: #D1D9E6 !important;
    font-family: 'Roboto Mono', monospace !important;
    font-size: 1.5rem !important;
    font-weight: 600 !important;
}
[data-testid="metric-container"] [data-testid="stMetricDelta"] {
    font-family: 'Roboto Mono', monospace !important;
    font-size: 0.75rem !important;
}

/* ── Buttons ── */
.stButton > button {
    font-family: 'Inter', sans-serif !important;
    font-weight: 500 !important;
    font-size: 0.82rem !important;
    border-radius: 6px !important;
    transition: all 0.15s ease !important;
    border: 1px solid #30363D !important;
    background: #161B22 !important;
    color: #D1D9E6 !important;
}
.stButton > button:hover {
    border-color: #1f6feb !important;
    background: rgba(31,111,235,0.1) !important;
    color: #58A6FF !important;
}
.stButton > button[kind="primary"] {
    background: #1f6feb !important;
    border-color: #1f6feb !important;
    color: #ffffff !important;
    font-weight: 600 !important;
}
.stButton > button[kind="primary"]:hover {
    background: #388bfd !important;
    border-color: #388bfd !important;
}

/* ── Inputs ── */
.stTextInput > div > div > input,
.stTextArea > div > div > textarea,
.stNumberInput > div > div > input {
    font-family: 'Inter', sans-serif !important;
    background: #0D1117 !important;
    border: 1px solid #30363D !important;
    border-radius: 6px !important;
    color: #D1D9E6 !important;
    font-size: 0.85rem !important;
}
.stTextInput > div > div > input:focus,
.stTextArea > div > div > textarea:focus {
    border-color: #1f6feb !important;
    box-shadow: 0 0 0 3px rgba(31,111,235,0.2) !important;
}

/* ── Select boxes ── */
.stSelectbox > div > div,
.stMultiSelect > div > div {
    background: #0D1117 !important;
    border: 1px solid #30363D !important;
    border-radius: 6px !important;
    font-family: 'Inter', sans-serif !important;
    color: #D1D9E6 !important;
}

/* ── Dataframe / tables ── */
[data-testid="stDataFrame"],
.stDataFrame, .stTable {
    font-family: 'Roboto Mono', monospace !important;
    font-size: 0.78rem !important;
}

/* ── File uploader ── */
[data-testid="stFileUploader"] {
    background: #0D1117 !important;
    border: 1px dashed #30363D !important;
    border-radius: 8px !important;
}
[data-testid="stFileUploader"] * {
    font-family: 'Inter', sans-serif !important;
    color: #8B949E !important;
}

/* ── Expander ── */
[data-testid="stExpander"] {
    background: #0D1117 !important;
    border: 1px solid #21262D !important;
    border-radius: 8px !important;
}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary * {
    font-family: 'Inter', sans-serif !important;
    color: #8B949E !important;
    font-weight: 500 !important;
}

/* ── Tabs ── */
[data-testid="stTabs"] button,
.stTabs button {
    font-family: 'Inter', sans-serif !important;
    font-weight: 500 !important;
    color: #8B949E !important;
    border-bottom: 2px solid transparent !important;
}
[data-testid="stTabs"] button[aria-selected="true"],
.stTabs button[aria-selected="true"] {
    color: #D1D9E6 !important;
    border-bottom-color: #1f6feb !important;
}

/* ── Alerts ── */
[data-testid="stAlert"],
.stAlert, .stInfo, .stWarning, .stError, .stSuccess {
    font-family: 'Inter', sans-serif !important;
    border-radius: 6px !important;
    font-size: 0.85rem !important;
}

/* ── Enterprise badge system ── */
.badge-critical {
    background: rgba(248,81,73,0.15) !important;
    color: #f85149 !important;
    border: 1px solid rgba(248,81,73,0.4) !important;
    padding: 3px 10px !important;
    border-radius: 4px !important;
    font-size: 0.72rem !important;
    font-weight: 600 !important;
    font-family: 'Inter', sans-serif !important;
    letter-spacing: 0.04em !important;
    text-transform: uppercase !important;
}
.badge-high {
    background: rgba(210,153,34,0.15) !important;
    color: #d29922 !important;
    border: 1px solid rgba(210,153,34,0.4) !important;
    padding: 3px 10px !important;
    border-radius: 4px !important;
    font-size: 0.72rem !important;
    font-weight: 600 !important;
    font-family: 'Inter', sans-serif !important;
    letter-spacing: 0.04em !important;
    text-transform: uppercase !important;
}
.badge-ok {
    background: rgba(63,185,80,0.15) !important;
    color: #3fb950 !important;
    border: 1px solid rgba(63,185,80,0.4) !important;
    padding: 3px 10px !important;
    border-radius: 4px !important;
    font-size: 0.72rem !important;
    font-weight: 600 !important;
    font-family: 'Inter', sans-serif !important;
    letter-spacing: 0.04em !important;
    text-transform: uppercase !important;
}

/* ── Phase 2 — Incident ledger sidebar strip ── */
.ledger-strip {
    background: #0D1117 !important;
    border: 1px solid #21262D !important;
    border-left: 3px solid #f85149 !important;
    border-radius: 0 6px 6px 0 !important;
    padding: 6px 10px !important;
    margin-bottom: 5px !important;
    font-family: 'Roboto Mono', monospace !important;
    font-size: 0.7rem !important;
}
.ledger-strip .inc-id {
    color: #f85149 !important;
    font-weight: 600 !important;
}
.ledger-strip .inc-node {
    color: #58A6FF !important;
}
.ledger-strip .inc-type {
    color: #d29922 !important;
}
.ledger-strip .inc-time {
    color: #484F58 !important;
}

/* ── Incident count pill ── */
.incident-pill {
    display: inline-block !important;
    background: rgba(248,81,73,0.2) !important;
    color: #f85149 !important;
    border: 1px solid rgba(248,81,73,0.5) !important;
    border-radius: 12px !important;
    padding: 2px 10px !important;
    font-size: 0.75rem !important;
    font-weight: 700 !important;
    font-family: 'Roboto Mono', monospace !important;
    letter-spacing: 0.04em !important;
    animation: pill-pulse 2s ease-in-out infinite !important;
}
@keyframes pill-pulse {
    0%,100% { box-shadow: 0 0 0 0 rgba(248,81,73,0.0); }
    50%      { box-shadow: 0 0 0 4px rgba(248,81,73,0.15); }
}

/* ── Scrollbars ── */
::-webkit-scrollbar { width: 4px; height: 4px; }
::-webkit-scrollbar-track { background: #060A14 !important; }
::-webkit-scrollbar-thumb { background: #30363D !important; border-radius: 2px; }
::-webkit-scrollbar-thumb:hover { background: #484F58 !important; }

/* ── Caption ── */
.stCaption, [data-testid="stCaptionContainer"] {
    font-family: 'Inter', sans-serif !important;
    color: #484F58 !important;
    font-size: 0.72rem !important;
}

/* ── Dividers ── */
hr {
    border: none !important;
    border-top: 1px solid #21262D !important;
    margin: 16px 0 !important;
}

/* ── Spinner ── */
[data-testid="stSpinner"] * { color: #1f6feb !important; }

/* ── Toast ── */
[data-testid="stToast"] {
    background: #161B22 !important;
    border: 1px solid #30363D !important;
    font-family: 'Inter', sans-serif !important;
}

/* ── Progress bar ── */
[data-testid="stProgressBar"] > div { background: #1f6feb !important; }

/* ── Hide Streamlit chrome ── */
#MainMenu { visibility: hidden !important; }
footer    { visibility: hidden !important; }
header    { visibility: hidden !important; }
[data-testid="stToolbar"] { display: none !important; }


/* ── Transparent background fix for inline elements ── */
p, span, label, li, td, th, a,
.stMarkdown p, .stMarkdown span,
.element-container span, .element-container p {
    background: transparent !important;
    background-color: transparent !important;
}

/* ── Button color fix — prevents alarm-red bleed on primary buttons ── */
.stButton > button {
    font-family: 'Inter', sans-serif !important;
    font-weight: 500 !important;
    font-size: 0.82rem !important;
    border-radius: 6px !important;
    border: 1px solid #30363D !important;
    background: #161B22 !important;
    color: #D1D9E6 !important;
    transition: all 0.15s ease !important;
}
.stButton > button:hover {
    border-color: #1f6feb !important;
    background: rgba(31,111,235,0.1) !important;
    color: #58A6FF !important;
}
.stButton > button[kind="primary"],
.stButton > button[data-testid="baseButton-primary"] {
    background: #1f6feb !important;
    border-color: #1f6feb !important;
    color: #ffffff !important;
    font-weight: 600 !important;
}
.stButton > button[kind="primary"]:hover,
.stButton > button[data-testid="baseButton-primary"]:hover {
    background: #388bfd !important;
    border-color: #388bfd !important;
    color: #ffffff !important;
}
/* File uploader button */
[data-testid="stFileUploaderDropzone"] button,
[data-testid="stBaseButton-secondary"] {
    background: #161B22 !important;
    border: 1px solid #30363D !important;
    color: #D1D9E6 !important;
}
/* Expander */
[data-testid="stExpander"] summary {
    background: #0D1117 !important;
    color: #D1D9E6 !important;
}

</style>
""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
# INCIDENT LEDGER HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

# Maximum incidents to keep in memory (rolling window)
_LEDGER_MAX = 20

# Per-incident severity colour palette (cycles if >5 simultaneous)
_INCIDENT_COLOURS = ["#f85149", "#f97316", "#d29922", "#a78bfa", "#38bdf8"]


def _ledger_append(verdict: dict) -> dict:
    """
    Tag a raw fusion verdict with a unique incident ID + wall-clock timestamp,
    set its status to OPEN, and push it onto the incident_ledger.

    Also syncs the three backward-compat session state keys so pages 1–4
    that read st.session_state.verdict / fault_active / active_scenario
    continue to work without modification.

    Returns the enriched incident dict.
    """
    inc_id    = str(uuid.uuid4())[:8].upper()
    created   = datetime.now()

    incident = {
        **verdict,                                   # full fusion verdict
        "incident_id":   inc_id,
        "created_at":    created.isoformat(),
        "created_ts":    created,                    # datetime obj for math
        "status":        "OPEN",
        "colour":        _INCIDENT_COLOURS[
            len(st.session_state.incident_ledger) % len(_INCIDENT_COLOURS)
        ],
    }

    # Append + trim
    st.session_state.incident_ledger.append(incident)
    if len(st.session_state.incident_ledger) > _LEDGER_MAX:
        st.session_state.incident_ledger = st.session_state.incident_ledger[-_LEDGER_MAX:]

    # ── Backward-compat mirror ────────────────────────────────────────────
    st.session_state.verdict          = incident          # most recent
    st.session_state.fault_active     = True
    st.session_state.active_scenario  = incident.get("fault_type", "Unknown")

    return incident


def _ledger_close(incident_id: str):
    """Mark a specific incident as RESOLVED in the ledger."""
    for inc in st.session_state.incident_ledger:
        if inc["incident_id"] == incident_id:
            inc["status"] = "RESOLVED"
            break


def _ledger_clear():
    """Wipe the entire ledger and reset all compat keys."""
    st.session_state.incident_ledger    = []
    st.session_state.fault_active       = False
    st.session_state.active_scenario    = None
    st.session_state.verdict            = None
    st.session_state.active_incident_id = None
    st.session_state.current_metrics    = dict(st.session_state.base_metrics or {})
    st.session_state.log_stream         = []


def ledger_open_incidents() -> list:
    """Return only OPEN incidents from the ledger, newest first."""
    return [i for i in reversed(st.session_state.incident_ledger)
            if i.get("status") == "OPEN"]


# ═══════════════════════════════════════════════════════════════════════════════
# TOPOLOGY + ENGINE CACHE
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_resource(show_spinner="Loading BharatNet topology…")
def load_topology():
    """Build + cache the 106-node Puducherry graph. Called once per session."""
    try:
        from graph.topology_builder import build_bharatnet_topology, get_node_metrics
        G = build_bharatnet_topology(data_dir="data")
        metrics = get_node_metrics(G)
        return G, metrics
    except Exception as e:
        st.error(f"Topology load error: {e}")
        import networkx as nx
        G = nx.DiGraph()
        nodes = [
            ("SHQ-PUDUCHERRY",  "shq", 11.670, 79.758),
            ("DHQ-KARAIKAL",    "dhq", 10.913, 79.848),
            ("DHQ-PONDICHERRY", "dhq", 11.923, 79.728),
            ("BHQ-KARAIKAL",    "bhq", 10.913, 79.848),
            ("BHQ-ARIANKUPPAM", "bhq", 11.862, 79.792),
            ("BHQ-VILLIANUR-1", "bhq", 11.993, 79.640),
            ("BHQ-VILLIANUR-2", "bhq", 11.912, 79.753),
        ]
        for name, t, lat, lon in nodes:
            G.add_node(name, type=t, latitude=lat, longitude=lon,
                       has_redundancy=False, customers=0, gp_name=name)
        edges = [
            ("SHQ-PUDUCHERRY", "DHQ-KARAIKAL"),
            ("SHQ-PUDUCHERRY", "DHQ-PONDICHERRY"),
            ("DHQ-KARAIKAL",   "BHQ-KARAIKAL"),
            ("DHQ-PONDICHERRY","BHQ-ARIANKUPPAM"),
            ("DHQ-PONDICHERRY","BHQ-VILLIANUR-1"),
            ("DHQ-PONDICHERRY","BHQ-VILLIANUR-2"),
        ]
        for u, v in edges:
            G.add_edge(u, v, link_type="fiber", bandwidth_gbps=1)
        metrics = {n: {"cpu":20,"memory":30,"bandwidth_util":20,
                        "packet_loss":0,"latency_ms":2} for n in G.nodes()}
        return G, metrics


@st.cache_resource(show_spinner="Initialising AI engines…")
def load_engines():
    """Initialise all AI engines once. Cached across page navigations."""
    from engines.fusion       import FusionEngine
    from engines.blast_radius import BlastRadiusEngine
    try:
        from engines.gis_map import generate_network_map
        _gis_available = True
    except ImportError:
        _gis_available = False

    G, _ = load_topology()
    fusion = FusionEngine(model_dir="models/distilbert_finetuned")
    blast  = BlastRadiusEngine(G)
    return {
        "fusion":        fusion,
        "blast":         blast,
        "gis_available": _gis_available,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# SESSION STATE BOOTSTRAP  (Phase 2 schema)
# ═══════════════════════════════════════════════════════════════════════════════

def init_session_state():
    """
    Set default values for all session state keys.

    Phase 2 additions:
        incident_ledger     — list of UUID-tagged verdict dicts (multi-fault)
        active_incident_id  — which incident page 3 has selected for drill-down

    Backward-compat keys retained:
        verdict, fault_active, active_scenario, current_metrics
        (always mirror the most recent ledger entry via _ledger_append)
    """
    defaults = {
        # ── Phase 2: Multi-fault ledger ────────────────────────────────────
        "incident_ledger":    [],     # list[dict] — all active/resolved incidents
        "active_incident_id": None,   # str | None — page-3 drill-down selection

        # ── Backward-compat single-fault keys ─────────────────────────────
        "active_scenario":    None,   # mirrors most-recent incident fault_type
        "verdict":            None,   # mirrors most-recent incident full dict
        "fault_active":       False,  # True whenever ledger has ≥1 OPEN incident

        # ── Live metrics — overwritten on each injection ───────────────────
        "current_metrics":    None,

        # ── Topology ──────────────────────────────────────────────────────
        "G":                  None,
        "base_metrics":       None,

        # ── Telemetry log stream ───────────────────────────────────────────
        "log_stream":         [],
        "max_log_lines":      40,

        # ── Ticket history ─────────────────────────────────────────────────
        "ticket_history":     [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# ── Bootstrap ─────────────────────────────────────────────────────────────────

init_session_state()

if st.session_state.G is None:
    G, base_metrics = load_topology()
    st.session_state.G            = G
    st.session_state.base_metrics = base_metrics
    st.session_state.current_metrics = dict(base_metrics)


# ═══════════════════════════════════════════════════════════════════════════════
# SIDEBAR  (Phase 2 — live incident ledger)
# ═══════════════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.markdown("## ⚡ NetFault")
    st.markdown("**TANFINET NOC Platform**")
    st.markdown("---")

    G          = st.session_state.G
    node_count = G.number_of_nodes() if G else 0
    edge_count = G.number_of_edges() if G else 0

    # ── Live incident count badge ─────────────────────────────────────────
    open_incidents = ledger_open_incidents()
    n_open         = len(open_incidents)

    if n_open == 0:
        st.markdown(
            '<span class="badge-ok">🟢 NETWORK NORMAL</span>',
            unsafe_allow_html=True,
        )
    elif n_open == 1:
        st.markdown(
            '<span class="badge-critical">🔴 1 ACTIVE INCIDENT</span>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<span class="incident-pill">⚡ {n_open} CONCURRENT FAULTS</span>',
            unsafe_allow_html=True,
        )

    # ── Incident ledger strip — last 5 open incidents ─────────────────────
    if open_incidents:
        st.markdown("")
        for inc in open_incidents[:5]:
            ts   = inc.get("created_ts")
            tstr = ts.strftime("%H:%M:%S") if ts else "—"
            node = inc.get("fault_node", "?")
            ftype = inc.get("fault_type", "?")
            iid  = inc.get("incident_id", "?")
            st.markdown(
                f'<div class="ledger-strip">'
                f'<span class="inc-id">#{iid}</span> '
                f'<span class="inc-time">[{tstr}]</span><br>'
                f'<span class="inc-node">{node}</span> — '
                f'<span class="inc-type">{ftype}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        if n_open > 5:
            st.caption(f"+ {n_open - 5} more incidents…")

    st.markdown("---")
    st.markdown("#### Network Stats")
    st.markdown(f"🗺  **Nodes:** {node_count}")
    st.markdown(f"🔗 **Links:** {edge_count}")

    if G:
        for t, label in [("shq","SHQ"),("dhq","DHQ"),("bhq","BHQ (OLT)"),("gp","GPs")]:
            count = sum(1 for n in G.nodes() if G.nodes[n].get("type") == t)
            st.markdown(f"   └ {label}: **{count}**")

    st.markdown("---")
    st.markdown("#### Navigation")
    st.page_link("pages/1_AI_Analysis.py",      label="🧠 AI Analysis",      icon="🧠")
    st.page_link("pages/2_NOC_Operations.py",   label="🖥  NOC Operations",   icon="🖥")
    st.page_link("pages/3_Complaint_Portal.py", label="📞 Complaint Portal",  icon="📞")
    st.page_link("pages/4_Live_Feed.py",        label="📡 Live Feed",         icon="📡")
    # Pages 5 & 6 — guarded so a missing file never crashes the sidebar
    try:
        st.page_link("pages/5_Executive_SLA.py",  label="📊 Executive SLA",   icon="📊")
    except Exception:
        st.markdown("📊 Executive SLA *(add 5_Executive_SLA.py)*")
    try:
        st.page_link("pages/6_Field_Engineer.py", label="🔧 Field Engineer",  icon="🔧")
    except Exception:
        st.markdown("🔧 Field Engineer *(add 6_Field_Engineer.py)*")

    st.markdown("---")
    st.markdown("#### Incident Controls")

    # ── Clear All Incidents button ─────────────────────────────────────────
    if st.button("🔄 Clear All Incidents", use_container_width=True):
        _ledger_clear()
        st.rerun()

    # ── Resolve most recent ────────────────────────────────────────────────
    if open_incidents:
        if st.button("✅ Resolve Latest", use_container_width=True):
            latest = open_incidents[0]
            _ledger_close(latest["incident_id"])
            # Sync compat keys to next open incident (if any)
            remaining = [i for i in open_incidents if i["incident_id"] != latest["incident_id"]]
            if remaining:
                st.session_state.verdict      = remaining[0]
                st.session_state.fault_active = True
            else:
                st.session_state.verdict      = None
                st.session_state.fault_active = False
            st.rerun()

    st.markdown("---")
    st.caption("Puducherry Phase-I BharatNet")
    st.caption("NetFaultAI v3.0 — Phase 2 Multi-Fault")


# ═══════════════════════════════════════════════════════════════════════════════
# LANDING PAGE
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown("# ⚡ NetFault")
st.markdown("### Concurrent Multi-Fault Event Multiplexer — TANFINET")
st.markdown("---")

# ── Summary metrics row ───────────────────────────────────────────────────────
col1, col2, col3, col4, col5 = st.columns(5)

G = st.session_state.G or {}

with col1:
    gp_count = sum(1 for n in (G.nodes() if G else [])
                   if G.nodes[n].get("type") == "gp")
    st.metric("GP Nodes (Villages)", gp_count)

with col2:
    bhq_count = sum(1 for n in (G.nodes() if G else [])
                    if G.nodes[n].get("type") == "bhq")
    st.metric("OLT Sites (BHQs)", bhq_count)

with col3:
    n_open = len(ledger_open_incidents())
    st.metric("Active Incidents", n_open,
              delta="⚠ MULTI-FAULT" if n_open > 1 else ("FAULT" if n_open == 1 else None))

with col4:
    total_ledger = len(st.session_state.incident_ledger)
    st.metric("Total Logged", total_ledger)

with col5:
    engine_status = "Ready" if st.session_state.G else "Loading..."
    st.metric("AI Engine", engine_status)

st.markdown("---")

# ── Active incident summary table (Phase 2) ───────────────────────────────────
open_incs = ledger_open_incidents()
if open_incs:
    st.markdown("#### 🔴 Active Incident Ledger")

    # Build summary table data
    rows = []
    for inc in open_incs:
        ts  = inc.get("created_ts")
        age = ""
        if ts:
            delta = (datetime.now() - ts).total_seconds()
            if delta < 60:
                age = f"{int(delta)}s ago"
            else:
                age = f"{int(delta//60)}m {int(delta%60)}s ago"
        rows.append({
            "Incident":    inc.get("incident_id", "?"),
            "Fault Type":  inc.get("fault_type", "?"),
            "Node":        inc.get("fault_node", "?"),
            "OSI Layer":   f"L{inc.get('osi_layer', '?')} {inc.get('osi_name', '')}",
            "GPs Offline": inc.get("blast_radius", {}).get("total_gps_affected", 0),
            "Confidence":  f"{inc.get('unified_confidence', 0):.0%}",
            "Age":         age,
            "Status":      inc.get("status", "OPEN"),
        })

    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Incident":    st.column_config.TextColumn("ID",          width="small"),
            "Fault Type":  st.column_config.TextColumn("Fault",       width="medium"),
            "Node":        st.column_config.TextColumn("Node",        width="medium"),
            "OSI Layer":   st.column_config.TextColumn("OSI",         width="medium"),
            "GPs Offline": st.column_config.NumberColumn("GPs ↓",     width="small"),
            "Confidence":  st.column_config.TextColumn("Conf",        width="small"),
            "Age":         st.column_config.TextColumn("Age",         width="small"),
            "Status":      st.column_config.TextColumn("Status",      width="small"),
        },
    )
    st.markdown("---")

# ── Page cards ────────────────────────────────────────────────────────────────
col_left, col_right = st.columns(2)

with col_left:
    st.markdown("""
    #### 🧠 AI Analysis Dashboard
    Detect, diagnose, and localise faults in real time.
    - Inject one of 6 fault scenarios
    - See NLP + Anomaly detection results
    - Multi-fault topology clustering (>10 offline GPs → collapsed node)
    - Blast radius impact table with village names
    """)
    st.page_link("pages/1_AI_Analysis.py", label="→ Open AI Analysis", use_container_width=True)

with col_right:
    st.markdown("""
    #### 🖥 NOC Operations Dashboard
    Single pane of glass for operations teams.
    - Live GIS map with **multiple** simultaneous blast radius polygons
    - OSI 7-layer stack (flashes red on fault layer)
    - Auto-generated ticket (field dispatch or NOC remote)
    - Live scrolling telemetry log
    """)
    st.page_link("pages/2_NOC_Operations.py", label="→ Open NOC Operations", use_container_width=True)

st.markdown("")
col_left2, col_right2 = st.columns(2)

with col_left2:
    st.markdown("""
    #### 📞 Customer Complaint Portal
    NOC helpdesk — correlate caller with active faults.
    - **Active Incident Matrix** — select incident to filter customers
    - Look up subscriber by mobile / account ID / IP
    - Digital Twin router LED status widget
    - View all customers in selected incident's blast radius
    """)
    st.page_link("pages/3_Complaint_Portal.py", label="→ Open Complaint Portal", use_container_width=True)

with col_right2:
    st.markdown("""
    #### 📡 Live Feed Control Panel
    Real-time SNMP data ingestion — 4 modes.
    - **Threat Ticker** — chronological AI verdict stream
    - Mode A: Upload any SNMP CSV (7 formats auto-detected)
    - Mode C: Direct SNMP polling to OLT IPs
    - Mode D: UDP syslog receiver + AI X-Ray split view
    """)
    st.page_link("pages/4_Live_Feed.py", label="→ Open Live Feed", use_container_width=True)

st.markdown("---")
st.markdown("""
#### System Architecture — Phase 2 Multi-Fault
```
distilBERT (NLP) ──┐
                   ├─→ Fusion Engine ──→ OSI Mapper ──→ Ticket Router
Isolation Forest ──┘         │
                              └──→ Blast Radius (Geo) ──→ GIS Map
                                           │
                              Incident Ledger (UUID-tagged, concurrent)
                              ├─ Incident #A  → Polygon A (red)
                              ├─ Incident #B  → Polygon B (orange)
                              └─ Incident #C  → Polygon C (yellow)
```
**Data:** Real Puducherry Phase-I BBNL coordinates |
**Topology:** BharatNet 4-tier: SHQ → DHQ → BHQ(OLT) → GP(Village) |
**Faults:** 6 types across OSI Layers 1–3 | **Concurrent:** up to 20 simultaneous
""")