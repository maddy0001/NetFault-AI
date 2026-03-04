"""
pages/3_Complaint_Portal.py

Dashboard 3 — Customer Complaint Portal
=========================================
NOC helpdesk page: look up a caller by mobile/account/IP,
run live diagnosis on their GP node, show exact fault + ETA.

Layout:
    TOP:       Search bar (mobile / account / IP / name)
    LEFT 40%:  Customer card + network path (GP → BHQ → DHQ → SHQ)
    RIGHT 60%: Live diagnosis result + blast radius impact
    BOTTOM:    All customers affected by current active fault
"""

import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
import datetime
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Styles ────────────────────────────────────────────────────────────────────
st.markdown("""
<style>

/* ── Enterprise overrides: Inter + Roboto Mono + #060A14 palette ── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Roboto+Mono:wght@300;400;500;600&display=swap');
html, body, [class*="css"], [data-testid="stAppViewContainer"],
[data-testid="stMain"], .main, .block-container,
p, span, label, div, li, td, th, a {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    
    color: #D1D9E6 !important;
}
[data-testid="stAppViewContainer"], [data-testid="stMain"], .main, .block-container {
    background: #060A14 !important;
}
code, pre, kbd, .mono, .monospace,
[class*="mono"], [class*="Mono"],
[class*="terminal"], [class*="log"] {
    font-family: 'Roboto Mono', 'Courier New', monospace !important;
}
h1, h2, h3, h4, h5, h6 {
    font-family: 'Inter', sans-serif !important;
    font-weight: 700 !important;
    color: #D1D9E6 !important;
    letter-spacing: -0.025em !important;
}


/* ── Search bar ── */
.search-wrapper {
    background: linear-gradient(135deg, #0D1829 0%, #101E35 100%);
    border: 1px solid #1B3058;
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 20px;
}

/* ── Customer card ── */
.customer-card {
    background: linear-gradient(160deg, #0A1525 0%, #0D1C33 100%);
    border: 1px solid #1B3058;
    border-radius: 14px;
    padding: 20px;
    position: relative;
    overflow: hidden;
}
.customer-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, #2563EB, #7C3AED);
}
.customer-name {
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 1.4rem;
    font-weight: 700;
    color: #EEF2FF;
    margin-bottom: 4px;
}
.customer-id {
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.78rem;
    color: #4B6A9B;
    margin-bottom: 16px;
}
.customer-field {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    padding: 5px 0;
    border-bottom: 1px solid #0F2040;
    font-size: 0.83rem;
}
.field-label { color: #4B6A9B; font-family: 'Inter', -apple-system, sans-serif; }
.field-value { color: #93BBEE; font-family: 'Roboto Mono', 'Courier New', monospace; font-size: 0.78rem; }
.field-value-ok  { color: #34D399; font-weight: 600; }
.field-value-err { color: #F87171; font-weight: 600; }

/* ── Network path ── */
.path-box {
    background: #050C1A;
    border: 1px solid #0F2040;
    border-radius: 10px;
    padding: 14px 16px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.78rem;
    margin-top: 14px;
}
.path-node {
    display: inline-block;
    padding: 4px 10px;
    border-radius: 5px;
    font-size: 0.72rem;
    font-weight: 600;
    margin: 2px;
}
.path-gp  { background: #064E3B; color: #6EE7B7; }
.path-bhq { background: #451A03; color: #FCD34D; }
.path-dhq { background: #1E3A8A22; color: #93C5FD; border: 1px solid #1E3A8A; }
.path-shq { background: #3B0764; color: #C4B5FD; }
.path-arrow { color: #1B3058; margin: 0 3px; }

/* ── Verdict card ── */
.verdict-card {
    background: linear-gradient(160deg, #120B24 0%, #1A0F30 100%);
    border: 1px solid #3730A3;
    border-radius: 14px;
    padding: 22px;
    position: relative;
}
.verdict-card.fault {
    background: linear-gradient(160deg, #1A0505 0%, #200A0A 100%);
    border-color: #7F1D1D;
}
.verdict-card.fault::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, #DC2626, #F97316);
    animation: scan-line 2s linear infinite;
}
@keyframes scan-line {
    0%   { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}
.verdict-type {
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 1.5rem;
    font-weight: 800;
    color: #FCA5A5;
    letter-spacing: -0.02em;
}
.verdict-ok {
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 1.2rem;
    font-weight: 700;
    color: #34D399;
}

/* ── NOC Script box ── */
.noc-script {
    background: #020810;
    border: 1px solid #0F2040;
    border-left: 4px solid #2563EB;
    border-radius: 10px;
    padding: 16px 18px;
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 0.88rem;
    color: #93BBEE;
    line-height: 1.9;
    margin-top: 12px;
}
.noc-script b { color: #60A5FA; }

/* ── Impact table row ── */
.impact-row {
    display: flex; gap: 12px; align-items: center;
    padding: 7px 10px; border-bottom: 1px solid #0D1C33;
    font-size: 0.8rem;
}
.impact-row:hover { background: #0A1525; }

/* ── Badges ── */
.badge-active  { background: #064E3B; color: #6EE7B7; padding: 2px 8px; border-radius: 4px; font-size: .72rem; font-weight: 700; }
.badge-fault   { background: #7F1D1D; color: #FCA5A5; padding: 2px 8px; border-radius: 4px; font-size: .72rem; font-weight: 700; animation: blink 1s step-start infinite; }
.badge-inactive{ background: #1F2937; color: #6B7280; padding: 2px 8px; border-radius: 4px; font-size: .72rem; font-weight: 700; }
@keyframes blink { 50% { opacity: 0.4; } }

/* ── Stats cards ── */
.stat-mini {
    background: #0A1525;
    border: 1px solid #1B3058;
    border-radius: 10px;
    padding: 14px;
    text-align: center;
}
.stat-num { font-family: 'Inter', -apple-system, sans-serif; font-size: 1.8rem; font-weight: 700; color: #60A5FA; }
.stat-lbl { font-size: 0.72rem; color: #4B6A9B; margin-top: 2px; }

/* ── Log box ── */
.log-mini {
    background: #020810; color: #4ADE80;
    font-family: 'Roboto Mono', 'Courier New', monospace; font-size: 0.7rem;
    padding: 10px; border-radius: 8px; border: 1px solid #0D1A2E;
    max-height: 130px; overflow-y: auto; white-space: pre-wrap;
}

::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: #060A14; }
::-webkit-scrollbar-thumb { background: #1B3058; border-radius: 2px; }
/* ── Phase 2: Active Incident Matrix ── */
.aim-wrapper {
    background: #060A14;
    border: 1px solid #21262D;
    border-radius: 12px;
    overflow: hidden;
    margin-bottom: 20px;
}
.aim-header {
    background: #0D1117;
    padding: 12px 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 1px solid #21262D;
}
.aim-title {
    font-family: 'Inter', sans-serif;
    font-size: 0.75rem;
    font-weight: 700;
    color: #D1D9E6;
    letter-spacing: 0.08em;
    text-transform: uppercase;
}
.aim-count-badge {
    background: rgba(248,81,73,0.15);
    color: #f85149;
    border: 1px solid rgba(248,81,73,0.35);
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.68rem;
    font-weight: 700;
    font-family: 'Roboto Mono', monospace;
    letter-spacing: 0.04em;
}
.aim-count-ok {
    background: rgba(63,185,80,0.1);
    color: #3fb950;
    border: 1px solid rgba(63,185,80,0.25);
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.68rem;
    font-weight: 700;
    font-family: 'Roboto Mono', monospace;
}
.aim-col-head {
    display: grid;
    grid-template-columns: 70px 90px 130px 1fr 80px 70px 60px;
    gap: 8px;
    padding: 6px 14px;
    background: #0D1117;
    border-bottom: 1px solid #21262D;
    font-family: 'Roboto Mono', monospace;
    font-size: 0.6rem;
    color: #484F58;
    letter-spacing: 0.07em;
    text-transform: uppercase;
}
.aim-row {
    display: grid;
    grid-template-columns: 70px 90px 130px 1fr 80px 70px 60px;
    gap: 8px;
    padding: 9px 14px;
    border-bottom: 1px solid #0D1117;
    align-items: center;
    cursor: pointer;
    transition: background 0.12s;
}
.aim-row:hover { background: #0D1117; }
.aim-row.selected {
    background: linear-gradient(90deg, rgba(31,111,235,0.08) 0%, transparent 100%);
    border-left: 3px solid #1f6feb;
    padding-left: 11px;
}
.aim-id {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.68rem;
    font-weight: 700;
    color: #1f6feb;
}
.aim-time {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.66rem;
    color: #484F58;
}
.aim-node {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.7rem;
    color: #D1D9E6;
    font-weight: 500;
}
.aim-type {
    font-size: 0.72rem;
    color: #8B949E;
    font-family: 'Inter', sans-serif;
}
.aim-conf {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.68rem;
    color: #d29922;
}
.aim-gps {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.65rem;
    color: #484F58;
    text-align: center;
}
.aim-sev-critical {
    background: rgba(248,81,73,0.15);
    color: #f85149;
    border: 1px solid rgba(248,81,73,0.3);
    padding: 2px 7px;
    border-radius: 3px;
    font-size: 0.6rem;
    font-weight: 700;
    font-family: 'Roboto Mono', monospace;
    text-align: center;
}
.aim-sev-high {
    background: rgba(210,153,34,0.15);
    color: #d29922;
    border: 1px solid rgba(210,153,34,0.3);
    padding: 2px 7px;
    border-radius: 3px;
    font-size: 0.6rem;
    font-weight: 700;
    font-family: 'Roboto Mono', monospace;
    text-align: center;
}
.aim-sev-ok {
    background: rgba(63,185,80,0.1);
    color: #3fb950;
    border: 1px solid rgba(63,185,80,0.2);
    padding: 2px 7px;
    border-radius: 3px;
    font-size: 0.6rem;
    font-weight: 700;
    font-family: 'Roboto Mono', monospace;
    text-align: center;
}
.aim-no-faults {
    padding: 32px 16px;
    text-align: center;
    color: #484F58;
    font-family: 'Inter', sans-serif;
    font-size: 0.82rem;
}
.aim-selected-banner {
    background: linear-gradient(90deg, rgba(31,111,235,0.1), transparent);
    border: 1px solid rgba(31,111,235,0.25);
    border-left: 3px solid #1f6feb;
    border-radius: 0 8px 8px 0;
    padding: 10px 14px;
    margin-bottom: 14px;
    font-family: 'Inter', sans-serif;
    font-size: 0.8rem;
}
.aim-filter-label {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.6rem;
    color: #484F58;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-bottom: 6px;
    padding-bottom: 4px;
    border-bottom: 1px solid #21262D;
}
@keyframes aim-pulse {
    0%,100% { opacity: 1; }
    50%      { opacity: 0.4; }
}
.aim-live-dot {
    display: inline-block;
    width: 6px; height: 6px;
    background: #f85149;
    border-radius: 50%;
    margin-right: 5px;
    animation: aim-pulse 1.2s ease-in-out infinite;
    vertical-align: middle;
}

#MainMenu{visibility:hidden;} footer{visibility:hidden;} header{visibility:hidden;}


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


# ── Guards ────────────────────────────────────────────────────────────────────
# Initialize session state variables if missing (Phase 2 ledger-aware)
if 'fault_active' not in st.session_state:
    st.session_state.fault_active = False
if 'verdict' not in st.session_state:
    st.session_state.verdict = None
if 'active_scenario' not in st.session_state:
    st.session_state.active_scenario = None
# Phase 2: multi-fault ledger guards
if 'incident_ledger' not in st.session_state:
    st.session_state.incident_ledger = []
if 'active_incident_id' not in st.session_state:
    st.session_state.active_incident_id = None

if "G" not in st.session_state or st.session_state.G is None:
    st.warning("⏳ Please start from the main page first.")
    st.stop()

G = st.session_state.G

# Plans list used for filter selectbox — defined here so it's available everywhere
try:
    from data.customer_db import PLANS as PLANS_LIST
except ImportError:
    PLANS_LIST = ["FTTH 50Mbps", "FTTH 100Mbps", "FTTH 200Mbps", "FTTH 500Mbps"]


# ── Load/cache engines + database ────────────────────────────────────────────
@st.cache_resource(show_spinner="Loading customer database…")
def load_customer_db():
    from data.customer_db import CustomerDatabase
    return CustomerDatabase("data/customers.csv")


@st.cache_resource(show_spinner=False)
def load_fusion():
    from engines.fusion       import FusionEngine
    from engines.blast_radius import BlastRadiusEngine
    fusion = FusionEngine(model_dir="models/distilbert_finetuned")
    blast  = BlastRadiusEngine(G)
    return fusion, blast


db             = load_customer_db()
fusion, blast  = load_fusion()


# ── Session state for this page ───────────────────────────────────────────────
for k, v in {
    "cp_customer":          None,   # currently looked-up customer dict
    "cp_verdict":           None,   # diagnosis result
    "cp_query":             "",     # last search query
    "cp_log":               [],     # activity log
    "cp_selected_incident": None,   # Phase 2: UUID of incident selected in matrix
}.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ── Phase 2 ledger helpers (local mirrors — no import needed) ─────────────────
def _cp_open_incidents() -> list:
    """Return all OPEN incidents from ledger, newest first."""
    return [i for i in reversed(st.session_state.incident_ledger)
            if i.get("status") == "OPEN"]


def _cp_get_incident(incident_id: str) -> dict | None:
    """Look up a specific incident by ID."""
    for inc in st.session_state.incident_ledger:
        if inc.get("incident_id") == incident_id:
            return inc
    return None


def _cp_log(msg: str):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    st.session_state.cp_log.append(f"[{ts}] {msg}")
    st.session_state.cp_log = st.session_state.cp_log[-30:]


def _get_affected_gps(verdict: dict) -> list:
    """
    Extract the list of affected GP node names (format: 'GP-Ambagarathur')
    from any verdict dict regardless of which page produced it.

    Tries keys in order:
      1. affected_gps       — set by complaint portal / live feed pipeline
      2. affected_gp_names  — set by fusion._build_verdict
      3. affected_villages  — set by blast radius enrichment (need GP- prefix)
    """
    br = verdict.get("blast_radius", {})

    # Key 1: already resolved
    gps = br.get("affected_gps", [])
    if gps:
        return gps

    # Key 2: from fusion _build_verdict (GP-prefixed node names)
    gps = br.get("affected_gp_names", [])
    if gps:
        return gps

    # Key 3: from blast radius calculate() (raw village names → add GP- prefix)
    villages = br.get("affected_villages", [])
    if villages:
        return [f"GP-{v}" for v in villages]

    return []


def _run_diagnosis(customer: dict) -> dict:
    """Pull live metrics for customer's GP+BHQ and run AI pipeline."""
    from graph.topology_builder import get_node_metrics

    gp_node  = customer.get("gp_node", "")
    bhq_node = customer.get("bhq_node", "")

    # Use live metrics if a fault is active, otherwise fresh baseline
    live = st.session_state.get("current_metrics")
    if st.session_state.get("fault_active") and live:
        metrics = dict(live)
    else:
        metrics = get_node_metrics(G)

    # Build a minimal syslog based on node metrics
    bm = metrics.get(bhq_node, {})
    pkt_loss   = bm.get("packet_loss", 0)
    cpu        = bm.get("cpu", 0)
    bw         = bm.get("bandwidth_util", 0)
    latency    = bm.get("latency_ms", 1)

    if pkt_loss > 50:
        syslog = (f"%LINK-3-UPDOWN: {bhq_node} GigabitEthernet0/1, "
                  f"changed state to down. Packet loss: {pkt_loss:.0f}%.")
    elif cpu > 85:
        syslog = (f"%CPU-4-HIGH: {bhq_node} CPU utilization: {cpu:.0f}%. "
                  f"Throughput severely degraded.")
    elif bw > 90:
        syslog = (f"%QOS-3-POLICER_DROP: {bhq_node} Policy-map exceeded. "
                  f"Bandwidth: {bw:.0f}%. Packets dropped: 48200/sec.")
    elif latency > 200:
        syslog = (f"%FIBER-4-DISPERSION: {bhq_node} RTT: {latency:.0f}ms. "
                  f"Micro-bending suspected on downstream GPON port 0/3.")
    else:
        syslog = f"%SYS-5-CONFIG_I: Normal operation at {bhq_node}."

    scenario = {
        "fault_node":       bhq_node,
        "syslog":           syslog,
        "coordinates":      (G.nodes[bhq_node].get("latitude", 0),
                             G.nodes[bhq_node].get("longitude", 0))
                            if bhq_node in G else (0, 0),
        "metrics_override": {},
    }

    verdict = fusion.run(syslog=syslog, metrics=metrics, G=G, scenario=scenario)

    # Geo blast radius
    try:
        br = blast.calculate(bhq_node)
        verdict["blast_radius"]["geographical_radius_km"] = br.get("geographical_radius_km", 0)
        verdict["blast_radius"]["affected_villages"]      = br.get("affected_villages", [])
        verdict["blast_radius"]["alternate_olts"]         = br.get("alternate_olts", [])
    except Exception:
        pass

    # Populate affected_gps so all lookups work
    verdict["blast_radius"]["affected_gps"] = _get_affected_gps(verdict)

    return verdict


# ════════════════════════════════════════════════════════════════════════════════
# PAGE HEADER
# ════════════════════════════════════════════════════════════════════════════════

st.markdown("""
<div style="padding-bottom:14px;border-bottom:1px solid #1B3058;margin-bottom:18px;">
    <h2 style="margin:0;">📞 Customer Complaint Portal</h2>
    <p style="margin:4px 0 0;color:#4B6A9B;font-family:'Inter',sans-serif;font-size:0.88rem;">
        NOC helpdesk — look up any subscriber, run instant AI diagnosis, correlate with active faults
    </p>
</div>
""", unsafe_allow_html=True)

# Stats bar
db_summary = db.get_summary()
sc1, sc2, sc3, sc4 = st.columns(4)
with sc1:
    st.markdown(f'<div class="stat-mini"><div class="stat-num">{db_summary["total"]}</div>'
                f'<div class="stat-lbl">Total Subscribers</div></div>', unsafe_allow_html=True)
with sc2:
    st.markdown(f'<div class="stat-mini"><div class="stat-num">{db_summary["active"]}</div>'
                f'<div class="stat-lbl">Active Lines</div></div>', unsafe_allow_html=True)
with sc3:
    fault_affected = 0
    if st.session_state.get("fault_active") and st.session_state.get("verdict"):
        aff_gps = _get_affected_gps(st.session_state.verdict)
        fault_affected = len(db.get_customers_in_blast_radius(aff_gps))
    fault_color = "#F87171" if fault_affected > 0 else "#34D399"
    st.markdown(f'<div class="stat-mini"><div class="stat-num" style="color:{fault_color}">{fault_affected}</div>'
                f'<div class="stat-lbl">Currently Impacted</div></div>', unsafe_allow_html=True)
with sc4:
    st.markdown(f'<div class="stat-mini"><div class="stat-num">{db_summary["gps_with_subs"]}</div>'
                f'<div class="stat-lbl">Villages Covered</div></div>', unsafe_allow_html=True)

st.markdown("---")


# ════════════════════════════════════════════════════════════════════════════════
# PHASE 2 — ACTIVE INCIDENT MATRIX
# Selectable grid of all OPEN incidents. Clicking one sets cp_selected_incident
# so the blast-radius customer table below auto-filters to that specific outage.
# ════════════════════════════════════════════════════════════════════════════════

def _render_incident_matrix():
    """
    Render the Active Incident Matrix triage widget.
    Returns the currently selected incident dict (or None).
    """
    open_incs = _cp_open_incidents()
    n_open    = len(open_incs)

    badge_html = (
        f'<span class="aim-count-badge"><span class="aim-live-dot"></span>'
        f'{n_open} ACTIVE</span>'
        if n_open > 0
        else '<span class="aim-count-ok">✓ ALL CLEAR</span>'
    )

    st.markdown(
        f'<div class="aim-wrapper">'
        f'  <div class="aim-header">'
        f'    <div class="aim-title">⚡ Active Incident Matrix — Multi-Fault Triage View</div>'
        f'    {badge_html}'
        f'  </div>',
        unsafe_allow_html=True,
    )

    if not open_incs:
        st.markdown(
            '<div class="aim-no-faults">'
            'No active incidents. Inject a scenario from <b>AI Analysis</b> '
            'or <b>Live Feed</b> to populate this matrix.'
            '</div></div>',
            unsafe_allow_html=True,
        )
        return None

    # Column headers
    st.markdown(
        '<div class="aim-col-head">'
        '<div>ID</div><div>Time</div><div>Node</div>'
        '<div>Fault Type</div><div>Confidence</div>'
        '<div>GPs Hit</div><div>Sev</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    # Render each incident row as a Streamlit button (maintains state cleanly)
    selected_id = st.session_state.cp_selected_incident
    any_selected = False

    for inc in open_incs:
        iid    = inc.get("incident_id", "?")
        ts     = inc.get("created_ts")
        tstr   = ts.strftime("%H:%M:%S") if hasattr(ts, "strftime") else str(ts or "—")[:8]
        node   = inc.get("fault_node", "—")
        ftype  = inc.get("fault_type", "—")
        conf   = inc.get("unified_confidence", 0)
        gps    = inc.get("blast_radius", {}).get("total_gps_affected", 0)
        sev    = inc.get("severity", "warning")
        colour = inc.get("colour", "#f85149")
        is_sel = (iid == selected_id)
        if is_sel:
            any_selected = True

        sev_cls  = "aim-sev-critical" if sev in ("critical","high") else \
                   "aim-sev-high"     if sev == "warning" else "aim-sev-ok"
        row_cls  = "aim-row selected" if is_sel else "aim-row"
        node_col = f'color:{colour}'

        st.markdown(
            f'<div class="{row_cls}" style="border-left: 3px solid {colour};">'
            f'<div class="aim-id">#{iid}</div>'
            f'<div class="aim-time">{tstr}</div>'
            f'<div class="aim-node" style="{node_col}">{node}</div>'
            f'<div class="aim-type">{ftype}</div>'
            f'<div class="aim-conf">{conf:.0%}</div>'
            f'<div class="aim-gps">{gps}</div>'
            f'<div class="{sev_cls}">{sev.upper()[:4]}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Streamlit select button (invisible row — uses caption-size button)
        btn_label = f"{'▶ ' if is_sel else ''}Select #{iid}"
        if st.button(btn_label, key=f"aim_sel_{iid}", use_container_width=True,
                     type="primary" if is_sel else "secondary"):
            if is_sel:
                st.session_state.cp_selected_incident = None   # deselect
            else:
                st.session_state.cp_selected_incident = iid
                _cp_log(f"Matrix: selected incident #{iid} — {ftype} @ {node}")
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)

    # If nothing selected yet, auto-select the newest
    if not any_selected and open_incs:
        st.session_state.cp_selected_incident = open_incs[0].get("incident_id")

    return _cp_get_incident(st.session_state.cp_selected_incident)


# Render the matrix and capture the active selection
_selected_incident = _render_incident_matrix()

# Show a context banner when an incident is selected
if _selected_incident:
    _si_node  = _selected_incident.get("fault_node", "—")
    _si_type  = _selected_incident.get("fault_type", "—")
    _si_id    = _selected_incident.get("incident_id", "—")
    _si_col   = _selected_incident.get("colour", "#1f6feb")
    _si_gps   = _selected_incident.get("blast_radius", {}).get("total_gps_affected", 0)
    _si_conf  = _selected_incident.get("unified_confidence", 0)
    st.markdown(
        f'<div class="aim-selected-banner">'
        f'<span style="color:{_si_col};font-weight:700;">▶ Incident #{_si_id}</span>'
        f'&nbsp;—&nbsp;<span style="color:#D1D9E6;">{_si_type}</span>'
        f'&nbsp;at&nbsp;<span style="color:#D1D9E6;font-family:Roboto Mono,monospace;">{_si_node}</span>'
        f'&nbsp;|&nbsp;<span style="color:#8B949E;font-size:0.75rem;">'
        f'Conf: {_si_conf:.0%} · GPs offline: {_si_gps} · '
        f'Customer blast radius filtered below</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

st.markdown("---")


# ════════════════════════════════════════════════════════════════════════════════
# SEARCH ROW
# ════════════════════════════════════════════════════════════════════════════════

st.markdown("""
<div class="search-wrapper">
    <div style="font-family:'Inter',sans-serif;font-weight:600;color:#93BBEE;
                font-size:0.9rem;margin-bottom:10px;">
        🔍 Customer Lookup — Search by Mobile · Account ID · IP Address · Name
    </div>
</div>
""", unsafe_allow_html=True)

srch1, srch2, srch3 = st.columns([5, 1.3, 1.3])

with srch1:
    query = st.text_input(
        "Search",
        value=st.session_state.cp_query,
        placeholder="Enter mobile number, BSNL-PY-00001, IP address, or customer name…",
        label_visibility="collapsed",
        key="cp_search_input",
    )
with srch2:
    search_clicked = st.button("🔍 Look Up", use_container_width=True, type="primary")
with srch3:
    clear_clicked = st.button("✕ Clear", use_container_width=True)

if clear_clicked:
    st.session_state.cp_customer = None
    st.session_state.cp_verdict  = None
    st.session_state.cp_query    = ""
    st.rerun()

if search_clicked and query.strip():
    st.session_state.cp_query = query.strip()
    with st.spinner("Looking up customer…"):
        customer = db.search(query.strip())
    if customer:
        st.session_state.cp_customer = customer
        _cp_log(f"Lookup: '{query}' → {customer['name']} ({customer['customer_id']}) @ {customer['gp_node']}")
    else:
        st.session_state.cp_customer = None
        st.warning(f"No subscriber found for: **{query}**  — try mobile number or account ID")
        _cp_log(f"Lookup failed: '{query}'")

# ─ Also allow demo quick-select ──────────────────────────────────────────────
st.markdown(
    '<div style="font-size:0.75rem;color:#2D4A7A;font-family:Roboto Mono,monospace;'
    'margin-top:4px;margin-bottom:12px;">'
    'Demo: try any 10-digit number · or account like BSNL-PY-00001</div>',
    unsafe_allow_html=True
)

# Demo row — pick any real customer from DB
with st.expander("🎯 Demo — Pick a Sample Customer"):
    demo_cols = st.columns(4)
    # Get one customer per BHQ for demo
    demo_customers = []
    shown_bhqs = set()
    for r in db._records:
        if r["bhq_node"] not in shown_bhqs and r["active"]:
            demo_customers.append(r)
            shown_bhqs.add(r["bhq_node"])
        if len(demo_customers) >= 4:
            break

    for i, dc in enumerate(demo_customers):
        with demo_cols[i % 4]:
            if st.button(
                f"📞 {dc['name'][:18]}\n{dc['mobile']}\n{dc['gp_node'][:18]}",
                key=f"demo_btn_{i}",
                use_container_width=True,
            ):
                st.session_state.cp_customer = dc
                st.session_state.cp_query    = dc["mobile"]
                _cp_log(f"Demo: selected {dc['name']} ({dc['customer_id']})")
                st.rerun()

st.markdown("---")


# ════════════════════════════════════════════════════════════════════════════════
# MAIN ROW — CUSTOMER CARD  |  DIAGNOSIS
# ════════════════════════════════════════════════════════════════════════════════

customer = st.session_state.cp_customer

left_col, right_col = st.columns([4, 6])

# ── LEFT: Customer Card ───────────────────────────────────────────────────────
with left_col:
    if customer is None:
        st.markdown(
            '<div style="text-align:center;padding:60px 20px;color:#1B3058;">'
            '<div style="font-size:3rem;margin-bottom:12px;">📋</div>'
            '<div style="font-family:Inter,sans-serif;font-size:0.9rem;">'
            'Search for a subscriber above<br>to view their network profile'
            '</div></div>',
            unsafe_allow_html=True
        )
    else:
        # Status badge
        is_active = customer.get("active", False)

        # Check if in active blast radius
        in_fault = False
        if st.session_state.get("fault_active") and st.session_state.get("verdict"):
            aff_gps = _get_affected_gps(st.session_state.verdict)
            in_fault = customer.get("gp_node") in aff_gps

        if in_fault:
            status_badge = '<span class="badge-fault">⚡ AFFECTED BY FAULT</span>'
        elif is_active:
            status_badge = '<span class="badge-active">✓ Active</span>'
        else:
            status_badge = '<span class="badge-inactive">● Inactive</span>'

        def field(label, value, cls="field-value"):
            return (f'<div class="customer-field">'
                    f'<span class="field-label">{label}</span>'
                    f'<span class="{cls}">{value}</span>'
                    f'</div>')

        addr = customer.get("address", "—")
        addr_display = (addr[:40] + "…") if len(addr) > 40 else addr

        html = (
            f'<div class="customer-card">'
            f'{status_badge}'
            f'<div class="customer-name" style="margin-top:10px">{customer.get("name","—")}</div>'
            f'<div class="customer-id">{customer.get("customer_id","—")}</div>'
            + field("Mobile",     customer.get("mobile","—"))
            + field("Plan",       customer.get("plan","—"))
            + field("IP",         customer.get("ip_address","—"))
            + field("ONT MAC",    customer.get("ont_mac_address","—"))
            + field("Address",    addr_display)
            + field("Complaints", str(customer.get("complaint_count","0")))
            + f'<div class="path-box">'
            + f'<div style="color:#2D4A7A;font-size:0.68rem;margin-bottom:6px;">NETWORK PATH (Customer → Internet)</div>'
            + f'<span class="path-node path-gp">{customer.get("gp_node","—")}</span>'
            + f'<span class="path-arrow">→</span>'
            + f'<span class="path-node path-bhq">{customer.get("bhq_node","—")}</span>'
            + f'<span class="path-arrow">→</span>'
            + f'<span class="path-node path-dhq">{customer.get("dhq_node","—")}</span>'
            + f'<span class="path-arrow">→</span>'
            + f'<span class="path-node path-shq">{customer.get("shq_node","SHQ-PUDUCHERRY")}</span>'
            + f'</div>'
            + f'</div>'
        )
        st.markdown(html, unsafe_allow_html=True)

        st.markdown("")

        # ── Hardware Digital Twin — D-Link DIR-615 ONT Router ─────────────
        # Determine WAN LED state from diagnosis context
        wan_fault = in_fault or (st.session_state.cp_verdict is not None and
                                  st.session_state.cp_verdict.get("unified_confidence", 0) > 0.6)
        wan_led_class = "led-wan-fault" if wan_fault else "led-wan-ok"
        wan_led_label = "WAN/ISP" if not wan_fault else "WAN/ISP"
        ont_mac = customer.get("ont_mac_address", "AA:BB:CC:DD:EE:FF")
        ont_ip  = customer.get("ip_address", "—")
        ont_gp  = customer.get("gp_node", "—").replace("GP-", "").replace("_", " ")

        st.markdown(f"""
<style>
/* ── Digital Twin: D-Link DIR-615 ── */
.dlink-router {{
    background: linear-gradient(160deg, #1a1f2e 0%, #0d1117 100%);
    border: 1px solid #30363D;
    border-radius: 12px;
    padding: 16px 18px;
    font-family: 'Inter', sans-serif;
    position: relative;
    overflow: hidden;
    margin-top: 8px;
}}
.dlink-router::before {{
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #1f6feb, #7c3aed, #1f6feb);
    background-size: 200% 100%;
    animation: shimmer-bar 3s linear infinite;
}}
@keyframes shimmer-bar {{
    0%   {{ background-position: 200% 0; }}
    100% {{ background-position: -200% 0; }}
}}
.dlink-model {{
    font-family: 'Roboto Mono', monospace;
    font-size: 0.7rem;
    color: #484F58;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin-bottom: 10px;
}}
.dlink-body {{
    background: #161B22;
    border: 1px solid #21262D;
    border-radius: 8px;
    padding: 12px 14px;
    display: flex;
    align-items: center;
    gap: 14px;
}}
.dlink-logo {{
    font-family: 'Roboto Mono', monospace;
    font-size: 1.1rem;
    font-weight: 700;
    color: #1f6feb;
    letter-spacing: -0.03em;
    min-width: 60px;
    line-height: 1;
}}
.dlink-logo span {{
    display: block;
    font-size: 0.55rem;
    color: #484F58;
    font-weight: 400;
    letter-spacing: 0.04em;
    margin-top: 2px;
}}
.led-panel {{
    display: flex;
    gap: 12px;
    flex: 1;
    align-items: center;
    justify-content: center;
}}
.led-item {{
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
}}
.led-dot {{
    width: 10px;
    height: 10px;
    border-radius: 50%;
    position: relative;
}}
.led-power {{
    background: #3fb950;
    box-shadow: 0 0 8px #3fb950, 0 0 14px rgba(63,185,80,0.4);
}}
.led-wlan {{
    background: #3fb950;
    box-shadow: 0 0 8px #3fb950, 0 0 14px rgba(63,185,80,0.4);
    animation: wlan-blink 1.8s ease-in-out infinite;
}}
@keyframes wlan-blink {{
    0%,100% {{ opacity: 1; box-shadow: 0 0 8px #3fb950, 0 0 14px rgba(63,185,80,0.4); }}
    50%     {{ opacity: 0.4; box-shadow: none; }}
}}
.led-wan-ok {{
    background: #3fb950;
    box-shadow: 0 0 8px #3fb950, 0 0 14px rgba(63,185,80,0.4);
}}
.led-wan-fault {{
    background: #f85149;
    box-shadow: 0 0 8px #f85149, 0 0 16px rgba(248,81,73,0.5);
    animation: wan-fault-flash 0.7s step-end infinite;
}}
@keyframes wan-fault-flash {{
    0%,100% {{ opacity: 1; box-shadow: 0 0 10px #f85149, 0 0 20px rgba(248,81,73,0.6); }}
    50%     {{ opacity: 0.15; box-shadow: none; }}
}}
.led-label {{
    font-size: 0.58rem;
    color: #484F58;
    font-family: 'Roboto Mono', monospace;
    letter-spacing: 0.04em;
    text-align: center;
}}
.dlink-meta {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 4px 12px;
    margin-top: 10px;
    padding-top: 8px;
    border-top: 1px solid #21262D;
}}
.dlink-meta-row {{
    display: flex;
    justify-content: space-between;
    font-size: 0.7rem;
    padding: 2px 0;
}}
.dlink-meta-label {{ color: #484F58; }}
.dlink-meta-val   {{ color: #8B949E; font-family: 'Roboto Mono', monospace; font-size: 0.68rem; }}
.twin-status-bar {{
    margin-top: 8px;
    padding: 4px 10px;
    border-radius: 4px;
    font-size: 0.68rem;
    font-family: 'Roboto Mono', monospace;
    text-align: center;
    font-weight: 500;
    letter-spacing: 0.04em;
}}
.twin-status-fault {{
    background: rgba(248,81,73,0.1);
    border: 1px solid rgba(248,81,73,0.3);
    color: #f85149;
}}
.twin-status-ok {{
    background: rgba(63,185,80,0.1);
    border: 1px solid rgba(63,185,80,0.3);
    color: #3fb950;
}}
</style>

<div class="dlink-router">
  <div class="dlink-model">D-Link DIR-615 · ONT Device · Hardware Digital Twin</div>
  <div class="dlink-body">
    <div class="dlink-logo">D-Link<span>DIR-615</span></div>
    <div class="led-panel">
      <div class="led-item">
        <div class="led-dot led-power"></div>
        <div class="led-label">POWER</div>
      </div>
      <div class="led-item">
        <div class="led-dot led-wlan"></div>
        <div class="led-label">WLAN</div>
      </div>
      <div class="led-item">
        <div class="led-dot {wan_led_class}"></div>
        <div class="led-label">{wan_led_label}</div>
      </div>
    </div>
  </div>
  <div class="dlink-meta">
    <div class="dlink-meta-row">
      <span class="dlink-meta-label">MAC</span>
      <span class="dlink-meta-val">{ont_mac}</span>
    </div>
    <div class="dlink-meta-row">
      <span class="dlink-meta-label">IP</span>
      <span class="dlink-meta-val">{ont_ip}</span>
    </div>
    <div class="dlink-meta-row">
      <span class="dlink-meta-label">GP Node</span>
      <span class="dlink-meta-val">{ont_gp[:20]}</span>
    </div>
    <div class="dlink-meta-row">
      <span class="dlink-meta-label">GPON Port</span>
      <span class="dlink-meta-val">0/{hash(ont_mac) % 16}</span>
    </div>
  </div>
  <div class="twin-status-bar {'twin-status-fault' if wan_fault else 'twin-status-ok'}">
    {'⚡ WAN LINK DOWN — No PPPoE/DHCP upstream response' if wan_fault else '✓ ALL INTERFACES NOMINAL'}
  </div>
</div>
""", unsafe_allow_html=True)

        st.markdown("")

        # Diagnosis button
        if st.button("🤖 Run AI Diagnosis", use_container_width=True, type="primary"):
            with st.spinner("Running fault AI pipeline…"):
                verdict = _run_diagnosis(customer)
            st.session_state.cp_verdict = verdict
            _cp_log(f"Diagnosis: {customer['name']} @ {customer['bhq_node']} → "
                    f"{verdict['fault_type']} ({verdict['unified_confidence']:.0%})")
            st.rerun()

        # Check against active fault
        if st.session_state.get("fault_active") and in_fault and st.session_state.verdict:
            act_v = st.session_state.verdict
            st.markdown(
                f'<div style="background:#1A0505;border:1px solid #7F1D1D;border-radius:10px;'
                f'padding:12px;margin-top:10px;font-family:Inter,sans-serif;font-size:0.82rem;">'
                f'<b style="color:#F87171">⚡ Active Fault Detected</b><br>'
                f'<span style="color:#FCA5A5">{act_v["fault_type"]}</span>'
                f' at <b>{act_v["fault_node"]}</b><br>'
                f'<span style="color:#6B7280">Confidence: {act_v["unified_confidence"]:.0%} · '
                f'{act_v["blast_radius"].get("total_gps_affected",0)} GPs affected</span>'
                f'</div>',
                unsafe_allow_html=True
            )


# ── RIGHT: Diagnosis Result ───────────────────────────────────────────────────
with right_col:
    verdict = st.session_state.cp_verdict

    if verdict is None and customer is None:
        st.markdown(
            '<div style="text-align:center;padding:60px 20px;color:#1B3058;">'
            '<div style="font-size:3rem;margin-bottom:12px;">🤖</div>'
            '<div style="font-family:Inter,sans-serif;font-size:0.9rem;">'
            'Diagnosis results appear here after looking up a customer<br>'
            'and clicking <b style="color:#60A5FA">Run AI Diagnosis</b>'
            '</div></div>',
            unsafe_allow_html=True
        )
    elif verdict is None and customer:
        st.info("👈 Click **Run AI Diagnosis** to analyse this customer's connection")
    else:
        fault_type = verdict.get("fault_type", "Unknown")
        conf       = verdict.get("unified_confidence", 0)
        osi_layer  = verdict.get("osi_layer", 1)
        osi_name   = verdict.get("osi_name", "Physical")
        ticket_id  = verdict.get("ticket_id", "—")
        bhq        = verdict.get("fault_node", "—")
        total_gps  = verdict.get("blast_radius", {}).get("total_gps_affected", 0)

        # Is this customer actually impacted?
        customer_gp       = customer.get("gp_node", "") if customer else ""
        affected_gps_list = _get_affected_gps(verdict)
        customer_affected = customer_gp in affected_gps_list

        is_fault_state = conf > 0.60 or total_gps > 0

        card_class = "verdict-card fault" if is_fault_state else "verdict-card"

        if is_fault_state:
            verdict_content = (
                f'<div class="{card_class}">'
                f'<div style="font-size:0.75rem;color:#6B7280;font-family:Roboto Mono,monospace;margin-bottom:8px;">FAULT DETECTED — {conf:.0%} CONFIDENCE</div>'
                f'<div class="verdict-type">⚡ {fault_type}</div>'
                f'<div style="font-size:0.82rem;color:#6B7280;margin:6px 0 14px;font-family:Roboto Mono,monospace;">'
                f'L{osi_layer} {osi_name} · {bhq} · Ticket {ticket_id}</div>'
                f'<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px;">'
                f'<div style="background:#1A0A0A;border:1px solid #7F1D1D;border-radius:8px;padding:10px 14px;text-align:center;flex:1;">'
                f'<div style="font-family:Inter,sans-serif;font-size:1.4rem;font-weight:700;color:#F87171;">{total_gps}</div>'
                f'<div style="font-size:0.7rem;color:#6B7280;">GPs Offline</div></div>'
                f'<div style="background:#1A0A0A;border:1px solid #7F1D1D;border-radius:8px;padding:10px 14px;text-align:center;flex:1;">'
                f'<div style="font-family:Inter,sans-serif;font-size:1.4rem;font-weight:700;color:{"#F87171" if customer_affected else "#34D399"}">'
                f'{"YES" if customer_affected else "NO"}</div>'
                f'<div style="font-size:0.7rem;color:#6B7280;">This Customer Affected</div></div>'
                f'<div style="background:#1A0A0A;border:1px solid #7F1D1D;border-radius:8px;padding:10px 14px;text-align:center;flex:1;">'
                f'<div style="font-family:Inter,sans-serif;font-size:1.4rem;font-weight:700;color:#FCD34D;">{conf:.0%}</div>'
                f'<div style="font-size:0.7rem;color:#6B7280;">AI Confidence</div></div>'
                f'</div></div>'
            )
        else:
            verdict_content = (
                f'<div class="verdict-card">'
                f'<div class="verdict-ok">✓ No Fault Detected</div>'
                f'<div style="color:#4B6A9B;font-size:0.85rem;margin-top:8px;">'
                f'{bhq} metrics are within normal parameters.</div>'
                f'</div>'
            )

        st.markdown(verdict_content, unsafe_allow_html=True)

        # ── NOC Script (what to tell the customer) ────────────────────────────
        if is_fault_state and customer:
            st.markdown("**📢 NOC Agent Script**")
            name     = customer.get("name", "Sir/Madam").split()[0]
            ticket   = verdict.get("ticket", {})
            eta_min  = ticket.get("estimated_eta_minutes", 120)
            eta_hr   = f"{eta_min//60}h {eta_min%60}m" if eta_min >= 60 else f"{eta_min} min"

            if customer_affected:
                script = (
                    f"<b>Tell customer:</b><br>"
                    f'"{name} ji, we can see that the exchange serving your area '
                    f'({customer.get("gp_node","").replace("GP-","").replace("_"," ")}) '
                    f'is currently experiencing a <b>{fault_type.lower()}</b>. '
                    f'{total_gps} villages in your area are affected. '
                    f'Our field team has been dispatched. '
                    f'Expected restoration time is approximately <b>{eta_hr}</b>. '
                    f'Your ticket number is <b>{ticket_id}</b>. '
                    f'We apologise for the inconvenience."'
                )
            else:
                script = (
                    f"<b>Tell customer:</b><br>"
                    f'"{name} ji, we are checking your connection. '
                    f'There is a network issue in a nearby area but your specific GP node '
                    f'({customer.get("gp_node","").replace("GP-","").replace("_"," ")}) '
                    f'appears to be unaffected. '
                    f'Please restart your ONT router and try again. '
                    f'If the issue persists, we will raise a local fault ticket."'
                )
            st.markdown(f'<div class="noc-script">{script}</div>', unsafe_allow_html=True)

        # ── Diagnosis detail ──────────────────────────────────────────────────
        if is_fault_state:
            d1, d2 = st.columns(2)
            with d1:
                st.markdown("**NLP + Anomaly Scores**")
                scores = verdict.get("nlp", {}).get("all_scores", {})
                if scores:
                    fig = go.Figure(go.Bar(
                        x=list(scores.values()),
                        y=list(scores.keys()),
                        orientation="h",
                        marker_color=["#DC2626" if k == fault_type else "#1B3058"
                                       for k in scores.keys()],
                        text=[f"{v:.0%}" for v in scores.values()],
                        textposition="outside",
                        textfont=dict(family="Roboto Mono, monospace", size=9, color="#4B6A9B"),
                    ))
                    fig.update_layout(
                        height=195, margin=dict(l=0, r=40, t=5, b=5),
                        paper_bgcolor="#060A14", plot_bgcolor="#060A14",
                        font=dict(family="Inter, sans-serif", color="#4B6A9B", size=10),
                        xaxis=dict(range=[0, 1.1], showgrid=False, tickformat=".0%", color="#2D4A7A"),
                        yaxis=dict(color="#6B7280", tickfont=dict(family="Inter, sans-serif")),
                    )
                    st.plotly_chart(fig, use_container_width=True)

            with d2:
                st.markdown("**OSI Layer Impact**")
                osi_stack = verdict.get("osi_stack", {})
                for layer_num in range(7, 0, -1):
                    if layer_num not in osi_stack:
                        continue
                    s      = osi_stack[layer_num]
                    status = s["status"]
                    name   = s["name"]
                    if status == "fault":
                        color, icon = "#F87171", "🔴"
                        bg = "background:#1A0505;border-left:3px solid #DC2626;"
                    elif status == "cascade":
                        color, icon = "#FCD34D", "🟠"
                        bg = "background:#1A0E05;border-left:3px solid #D97706;"
                    else:
                        color, icon = "#34D399", "🟢"
                        bg = "background:#05140A;border-left:3px solid #059669;"
                    st.markdown(
                        f'<div style="{bg}padding:3px 8px;margin:2px 0;border-radius:4px;'
                        f'font-size:0.72rem;font-family:Roboto Mono,monospace;">'
                        f'{icon} <b style="color:{color}">L{layer_num}</b> '
                        f'<span style="color:#6B7280">{name}</span>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

            # Villages impacted
            villages = verdict.get("blast_radius", {}).get("affected_villages", [])
            if villages:
                st.markdown(f"**Villages Impacted ({len(villages)} total)**")
                vstr = " · ".join(villages[:10])
                if len(villages) > 10:
                    vstr += f" +{len(villages)-10} more"
                st.markdown(
                    f'<div style="font-family:Roboto Mono,monospace;font-size:0.72rem;'
                    f'color:#2D4A7A;padding:6px 0;">{vstr}</div>',
                    unsafe_allow_html=True
                )


st.markdown("---")


# ════════════════════════════════════════════════════════════════════════════════
# BOTTOM — AFFECTED CUSTOMERS (Phase 2: per-incident filtered view)
# ════════════════════════════════════════════════════════════════════════════════
#
# Logic:
#   1. If an incident is selected in the matrix → show only customers
#      in THAT incident's specific blast radius.
#   2. Fallback to the global st.session_state.verdict blast radius
#      (backward-compat for pages that don't use the ledger yet).
#   3. If no fault is active at all → show the empty state.
# ════════════════════════════════════════════════════════════════════════════════

# Resolve which verdict/incident to use for the customer table
_triage_verdict = None
_triage_source  = "none"

if st.session_state.cp_selected_incident:
    _cand = _cp_get_incident(st.session_state.cp_selected_incident)
    if _cand and _cand.get("status") == "OPEN":
        _triage_verdict = _cand
        _triage_source  = "selected"

if _triage_verdict is None and st.session_state.get("fault_active") and st.session_state.get("verdict"):
    _triage_verdict = st.session_state.verdict
    _triage_source  = "latest"

# ── Section heading with source label ────────────────────────────────────────
open_incs_count = len(_cp_open_incidents())

if _triage_source == "selected" and _selected_incident:
    _heading_extra = (
        f' — Incident <span style="color:#1f6feb;font-family:Roboto Mono,monospace;">'
        f'#{_selected_incident.get("incident_id","?")}</span>'
        f' <span style="font-size:0.75rem;color:#484F58;">'
        f'({_selected_incident.get("fault_type","?")} @ '
        f'{_selected_incident.get("fault_node","?")})</span>'
    )
elif _triage_source == "latest":
    _heading_extra = ' <span style="font-size:0.75rem;color:#484F58;">(latest incident)</span>'
else:
    _heading_extra = ""

st.markdown(
    f'<h4 style="font-family:Inter,sans-serif;font-size:1rem;font-weight:700;'
    f'color:#D1D9E6;margin-bottom:10px;">'
    f'👥 Affected Customers{_heading_extra}</h4>',
    unsafe_allow_html=True,
)

# ── Multi-incident summary strip (when >1 OPEN incident exists) ───────────────
if open_incs_count > 1:
    _all_open = _cp_open_incidents()
    pills_html = ""
    for _oi in _all_open:
        _oi_id  = _oi.get("incident_id", "?")
        _oi_col = _oi.get("colour", "#f85149")
        _oi_gps = _oi.get("blast_radius", {}).get("total_gps_affected", 0)
        _is_sel = (_oi_id == st.session_state.cp_selected_incident)
        _border = f"border:2px solid {_oi_col}" if _is_sel else f"border:1px solid {_oi_col}33"
        _bg     = f"background:rgba(31,111,235,0.08)" if _is_sel else "background:#0D1117"
        pills_html += (
            f'<span style="{_bg};{_border};border-radius:5px;padding:3px 10px;'
            f'font-family:Roboto Mono,monospace;font-size:0.66rem;color:{_oi_col};'
            f'margin-right:6px;cursor:pointer;" '
            f'title="{_oi.get("fault_type","?")} @ {_oi.get("fault_node","?")} | {_oi_gps} GPs">'
            f'#{_oi_id} · {_oi_gps} GPs'
            f'</span>'
        )
    st.markdown(
        f'<div style="margin-bottom:10px;display:flex;flex-wrap:wrap;align-items:center;gap:4px;">'
        f'<span style="font-family:Roboto Mono,monospace;font-size:0.6rem;color:#484F58;'
        f'letter-spacing:0.08em;margin-right:6px;">FILTER BY INCIDENT →</span>'
        f'{pills_html}</div>',
        unsafe_allow_html=True,
    )

if _triage_verdict is None:
    st.markdown(
        '<div style="text-align:center;color:#1B3058;padding:30px;'
        'font-family:Inter,sans-serif;">'
        'No active fault. Inject a scenario from <b>AI Analysis</b> or <b>Live Feed</b> '
        'to see impacted subscribers.</div>',
        unsafe_allow_html=True,
    )
else:
    aff_gps   = _get_affected_gps(_triage_verdict)
    impacted  = db.get_customers_in_blast_radius(aff_gps)
    total_gps = _triage_verdict.get("blast_radius", {}).get("total_gps_affected", len(aff_gps))

    if not impacted:
        st.markdown(
            f'<div style="background:#0A1525;border:1px solid #1B3058;border-radius:10px;'
            f'padding:16px 18px;font-family:Inter,sans-serif;font-size:0.85rem;color:#4B6A9B;">'
            f'⚠ No customers mapped to the affected GPs yet.<br>'
            f'<span style="font-size:0.75rem;color:#2D4A7A;">'
            f'Affected GPs resolved: {len(aff_gps)} &nbsp;|&nbsp; '
            f'Topology GPs affected: {total_gps}'
            f'</span></div>',
            unsafe_allow_html=True,
        )
    else:
        _inc_col = _triage_verdict.get("colour", "#f85149") if "colour" in _triage_verdict else "#f85149"
        _inc_id  = _triage_verdict.get("incident_id", "")
        _id_label = f"Incident #{_inc_id} · " if _inc_id else ""

        # Summary banner
        st.markdown(
            f'<div style="background:#0D0808;border:1px solid #2D1010;border-left:3px solid {_inc_col};'
            f'border-radius:0 10px 10px 0;padding:14px 18px;margin-bottom:14px;'
            f'display:flex;gap:24px;flex-wrap:wrap;">'
            f'<div>'
            f'  <div style="font-size:1.5rem;font-weight:700;color:{_inc_col};'
            f'  font-family:Roboto Mono,monospace;">{len(impacted)}</div>'
            f'  <div style="font-size:0.68rem;color:#484F58;letter-spacing:0.04em;">SUBSCRIBERS</div>'
            f'</div>'
            f'<div>'
            f'  <div style="font-size:1.5rem;font-weight:700;color:#d29922;'
            f'  font-family:Roboto Mono,monospace;">{total_gps}</div>'
            f'  <div style="font-size:0.68rem;color:#484F58;letter-spacing:0.04em;">GPs OFFLINE</div>'
            f'</div>'
            f'<div style="flex:1;display:flex;align-items:center;">'
            f'  <div style="font-size:0.78rem;color:#8B949E;font-family:Inter,sans-serif;">'
            f'  {_id_label}Fault: <b style="color:#f85149">{_triage_verdict["fault_type"]}</b> '
            f'  at <b style="color:#1f6feb;font-family:Roboto Mono,monospace;">'
            f'  {_triage_verdict["fault_node"]}</b>'
            f'  </div>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Filter controls
        fc1, fc2, fc3 = st.columns([3, 2, 2])
        with fc1:
            name_filter = st.text_input(
                "Filter by name/GP", placeholder="e.g. Ambagarathur",
                label_visibility="collapsed",
                key=f"impact_filter_{_triage_verdict.get('incident_id','x')}",
            )
        with fc2:
            plan_filter = st.selectbox(
                "Plan", ["All Plans"] + PLANS_LIST,
                label_visibility="collapsed",
                key=f"plan_filter_{_triage_verdict.get('incident_id','x')}",
            )
        with fc3:
            active_only = st.checkbox(
                "Active only", value=True,
                key=f"active_only_{_triage_verdict.get('incident_id','x')}",
            )

        # Apply filters
        display = impacted
        if name_filter:
            nf = name_filter.lower()
            display = [c for c in display
                       if nf in c.get("name", "").lower()
                       or nf in c.get("gp_node", "").lower()]
        if plan_filter != "All Plans":
            display = [c for c in display if c.get("plan") == plan_filter]
        if active_only:
            display = [c for c in display if c.get("active")]

        # Table header
        st.markdown(
            '<div class="impact-row" style="color:#4B6A9B;font-size:0.68rem;'
            'font-family:Roboto Mono,monospace;border-bottom:1px solid #1B3058;">'
            '<div style="flex:2">Account</div>'
            '<div style="flex:2">Name</div>'
            '<div style="flex:1.5">Mobile</div>'
            '<div style="flex:2">GP Node</div>'
            '<div style="flex:1.5">Plan</div>'
            '<div style="flex:1">Status</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        # Scrollable rows
        badge_fault = f'<span style="background:rgba(248,81,73,0.12);color:{_inc_col};'                      f'border:1px solid rgba(248,81,73,0.3);padding:2px 6px;border-radius:3px;'                      f'font-size:0.6rem;font-weight:700;font-family:Roboto Mono,monospace;">⚡ HIT</span>'
        rows_html = ""
        for c in display[:50]:
            rows_html += (
                f'<div class="impact-row">'
                f'<div style="flex:2;font-family:Roboto Mono,monospace;font-size:0.68rem;'
                f'color:#1f6feb;">{c["customer_id"]}</div>'
                f'<div style="flex:2;font-size:0.78rem;">{c["name"]}</div>'
                f'<div style="flex:1.5;font-family:Roboto Mono,monospace;font-size:0.68rem;'
                f'color:#484F58;">{c["mobile"]}</div>'
                f'<div style="flex:2;font-family:Roboto Mono,monospace;font-size:0.68rem;'
                f'color:#1f6feb;">{c["gp_node"]}</div>'
                f'<div style="flex:1.5;font-size:0.72rem;color:#484F58;">{c["plan"]}</div>'
                f'<div style="flex:1">{badge_fault}</div>'
                f'</div>'
            )

        st.markdown(
            f'<div style="background:#060A14;border:1px solid #21262D;border-radius:8px;'
            f'max-height:300px;overflow-y:auto;">{rows_html}</div>',
            unsafe_allow_html=True,
        )

        if len(display) > 50:
            st.caption(f"Showing first 50 of {len(display)} customers. Export for full list.")

        # Export
        if st.button("📥 Export Impacted Customers CSV", use_container_width=False,
                     key=f"export_{_triage_verdict.get('incident_id','x')}"):
            import csv, io
            out = io.StringIO()
            if display:
                writer = csv.DictWriter(out, fieldnames=list(display[0].keys()))
                writer.writeheader()
                writer.writerows(display)
            _inc_tag = _triage_verdict.get("incident_id", "unknown")
            st.download_button(
                "⬇ Download CSV",
                data=out.getvalue(),
                file_name=f"impacted_customers_incident_{_inc_tag}.csv",
                mime="text/csv",
            )
# ── Activity log ──────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown("#### 📋 Session Activity Log")
log_text = "\n".join(st.session_state.cp_log[-15:]) or "[SYS] Complaint Portal ready — awaiting queries"
st.markdown(f'<div class="log-mini">{log_text}</div>', unsafe_allow_html=True)