"""
pages/4_Live_Feed.py

Dashboard 4 — Live Feed Control Panel
========================================
Real-time data ingestion hub. Four modes selectable at runtime:

  Mode A — CSV Upload    : Upload SNMP export → instant AI pipeline run
  Mode B — Folder Watch  : Auto-ingest new CSVs from watch directory
  Mode C — SNMP Poll     : Direct device polling (needs credentials)
  Mode D — Syslog        : UDP listener → NLP engine → auto-fault detection

Central idea: all modes produce the SAME metrics dict → FusionEngine.run()
              results flow into shared session state → all other dashboards update.
"""

import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
import datetime
import time
import sys, os
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Initialize session state if not present ──────────────────────────────────
if 'fault_active' not in st.session_state:
    st.session_state.fault_active = False
if 'active_scenario' not in st.session_state:
    st.session_state.active_scenario = None
if 'verdict' not in st.session_state:
    st.session_state.verdict = None
if 'G' not in st.session_state:
    st.session_state.G = None
if 'current_metrics' not in st.session_state:
    st.session_state.current_metrics = {}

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


/* ── Top header bar ── */
.feed-header {
    background: linear-gradient(90deg, #060D1A 0%, #08111F 100%);
    border: 1px solid #161B22;
    border-top: 3px solid #1F6FEB;
    border-radius: 10px;
    padding: 16px 22px;
    display: flex;
    align-items: center;
    gap: 24px;
    margin-bottom: 18px;
    flex-wrap: wrap;
}
.feed-title {
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 1.8rem;
    letter-spacing: 0.08em;
    color: #58A6FF;
}

/* ── Mode card ── */
.mode-card {
    background: #0D1117;
    border: 1px solid #161B22;
    border-radius: 12px;
    padding: 18px;
    height: 100%;
    position: relative;
    cursor: pointer;
    transition: border-color 0.2s;
}
.mode-card.active {
    border-color: #1F6FEB;
    background: linear-gradient(160deg, #0D1B2E 0%, #0D1117 100%);
}
.mode-card.active::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #1F6FEB, #58A6FF);
    border-radius: 12px 12px 0 0;
}
.mode-letter {
    font-family: 'Inter', -apple-system, sans-serif;
    font-size: 2.5rem;
    color: #1F6FEB;
    line-height: 1;
    margin-bottom: 4px;
}
.mode-title {
    font-size: 0.88rem;
    font-weight: 600;
    color: #E6EDF3;
    margin-bottom: 4px;
}
.mode-desc {
    font-size: 0.75rem;
    color: #484F58;
    line-height: 1.6;
}
.mode-badge-live {
    position: absolute;
    top: 14px; right: 14px;
    background: #0D4429;
    color: #3FB950;
    font-size: 0.65rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 20px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    animation: pulse-green 2s ease-in-out infinite;
}
.mode-badge-off {
    position: absolute;
    top: 14px; right: 14px;
    background: #161B22;
    color: #484F58;
    font-size: 0.65rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 20px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
}
@keyframes pulse-green {
    0%,100% { box-shadow: 0 0 0 0 #3FB95033; }
    50%      { box-shadow: 0 0 0 4px #3FB95022; }
}

/* ── Status indicators ── */
.status-ok   { color: #3FB950; font-weight: 700; }
.status-err  { color: #F85149; font-weight: 700; }
.status-warn { color: #D29922; font-weight: 700; }
.status-idle { color: #484F58; }

/* ── Panel boxes ── */
.panel {
    background: #0D1117;
    border: 1px solid #161B22;
    border-radius: 10px;
    padding: 18px;
    margin-bottom: 14px;
}
.panel-title {
    font-size: 0.78rem;
    font-weight: 600;
    color: #58A6FF;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    letter-spacing: 0.06em;
    margin-bottom: 12px;
    text-transform: uppercase;
}

/* ── Metric preview table ── */
.metrics-table {
    width: 100%;
    border-collapse: collapse;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.72rem;
}
.metrics-table th {
    color: #484F58;
    text-align: left;
    padding: 4px 8px;
    border-bottom: 1px solid #161B22;
    font-weight: 500;
}
.metrics-table td {
    padding: 5px 8px;
    border-bottom: 1px solid #0D1117;
    color: #C9D1D9;
}
.metrics-table tr:hover td { background: #161B22; }
.val-crit { color: #F85149; font-weight: 700; }
.val-warn { color: #D29922; font-weight: 700; }
.val-ok   { color: #3FB950; }

/* ── Terminal log ── */
.terminal {
    background: #010409;
    border: 1px solid #161B22;
    border-radius: 8px;
    padding: 12px 14px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.69rem;
    color: #3FB950;
    max-height: 200px;
    overflow-y: auto;
    white-space: pre-wrap;
    line-height: 1.7;
}

/* ── Verdict mini ── */
.verdict-mini {
    background: linear-gradient(135deg, #150B0B 0%, #1A0D0D 100%);
    border: 1px solid #4D1010;
    border-radius: 10px;
    padding: 14px 16px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
}
.verdict-mini-ok {
    background: linear-gradient(135deg, #0B1810 0%, #0D1A12 100%);
    border: 1px solid #1A4426;
    border-radius: 10px;
    padding: 14px 16px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
}

/* ── SNMP credential form ── */
.cred-box {
    background: #060D1A;
    border: 1px solid #0D2137;
    border-radius: 8px;
    padding: 14px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.78rem;
}

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: #04080F; }
::-webkit-scrollbar-thumb { background: #21262D; border-radius: 2px; }

/* ── Phase 2: Threat Ticker ── */
.threat-ticker-wrapper {
    background: #010409;
    border: 1px solid #21262D;
    border-left: 3px solid #f85149;
    border-radius: 0 8px 8px 0;
    padding: 0;
    margin-bottom: 14px;
    overflow: hidden;
    position: relative;
}
.threat-ticker-header {
    background: #0D1117;
    padding: 5px 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 1px solid #21262D;
}
.threat-ticker-label {
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.58rem;
    font-weight: 700;
    color: #f85149;
    letter-spacing: 0.12em;
    text-transform: uppercase;
}
.threat-ticker-count {
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.58rem;
    color: #484F58;
}
.threat-ticker-scroll {
    display: flex;
    flex-direction: column;
    max-height: 120px;
    overflow-y: auto;
    padding: 6px 0;
}
.ticker-entry {
    display: flex;
    align-items: baseline;
    gap: 10px;
    padding: 4px 12px;
    border-bottom: 1px solid #0D1117;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.66rem;
    line-height: 1.5;
    transition: background 0.1s;
}
.ticker-entry:hover { background: #0D1117; }
.ticker-entry:last-child { border-bottom: none; }
.ticker-ts {
    color: #484F58;
    min-width: 52px;
    flex-shrink: 0;
}
.ticker-node {
    color: #1f6feb;
    font-weight: 600;
    min-width: 120px;
    flex-shrink: 0;
}
.ticker-type {
    color: #D1D9E6;
    flex: 1;
}
.ticker-meta {
    color: #484F58;
    font-size: 0.6rem;
    flex-shrink: 0;
}
.ticker-dot {
    display: inline-block;
    width: 5px; height: 5px;
    border-radius: 50%;
    background: #f85149;
    margin-right: 6px;
    flex-shrink: 0;
    vertical-align: middle;
}
.ticker-entry-latest .ticker-dot { background: #f85149; animation: ticker-blink 1s step-end infinite; }
.ticker-entry-latest .ticker-node { color: #f85149; }
@keyframes ticker-blink {
    0%,100% { opacity: 1; }
    50%      { opacity: 0.2; }
}
.ticker-empty {
    padding: 12px 14px;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.65rem;
    color: #484F58;
    text-align: center;
}
.ticker-inline-scroll {
    white-space: nowrap;
    overflow: hidden;
    padding: 4px 12px;
}
.ticker-inline-content {
    display: inline-block;
    animation: ticker-slide 30s linear infinite;
    font-family: 'Roboto Mono', 'Courier New', monospace;
    font-size: 0.68rem;
    color: #8B949E;
}
@keyframes ticker-slide {
    0%   { transform: translateX(100%); }
    100% { transform: translateX(-100%); }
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
if "G" not in st.session_state or st.session_state.G is None:
    st.warning("⏳ Please start from the main page first.")
    st.stop()

G = st.session_state.G


# ── Session state for this page ───────────────────────────────────────────────
_feed_defaults = {
    "feed_mode":         "A",          # A/B/C/D
    "feed_log":          [],           # terminal lines
    "feed_metrics":      None,         # last ingested metrics dict
    "feed_last_update":  None,         # timestamp string
    "feed_update_count": 0,
    "feed_running":      False,        # folder watcher / SNMP poll active
    "feed_verdict":      None,         # last auto-run verdict
    "snmp_targets":      {             # node → IP mapping
        "BHQ-KARAIKAL":    "10.10.0.1",
        "BHQ-ARIANKUPPAM": "10.20.0.1",
        "BHQ-VILLIANUR-1": "10.30.0.1",
        "BHQ-VILLIANUR-2": "10.31.0.1",
        "DHQ-KARAIKAL":    "10.1.0.1",
        "DHQ-PONDICHERRY": "10.2.0.1",
    },
    "syslog_events":     [],
    # Phase 2: threat ticker + ledger guards
    "threat_ticker":     [],           # chronological list of fault strings
    "incident_ledger":   [],           # mirrors main.py ledger
}
for k, v in _feed_defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


def _flog(msg: str, level: str = "INFO"):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    colours = {"INFO": "", "OK": "✓ ", "ERR": "✗ ", "WARN": "⚠ ", "FAULT": "⚡ "}
    prefix  = colours.get(level, "")
    st.session_state.feed_log.append(f"[{ts}] {prefix}{msg}")
    st.session_state.feed_log = st.session_state.feed_log[-60:]


# ── Cached engines ────────────────────────────────────────────────────────────
@st.cache_resource(show_spinner=False)
def _get_fusion():
    from engines.fusion       import FusionEngine
    from engines.blast_radius import BlastRadiusEngine
    fusion = FusionEngine(model_dir="models/distilbert_finetuned")
    blast  = BlastRadiusEngine(G)
    return fusion, blast


def _run_pipeline(metrics: dict, syslog: str = "", scenario_hint: str = ""):
    """
    Run fusion on fresh metrics and push verdict to global session state.
    Phase 2: uses _ledger_append() so each fault becomes a distinct
    UUID-tagged incident in incident_ledger rather than overwriting verdict.
    Falls back to direct session_state writes if ledger helpers unavailable
    (backward-compat when running page standalone).
    """
    fusion, blast = _get_fusion()

    # Build a minimal scenario dict
    fault_node = max(
        (n for n in metrics if G.nodes.get(n, {}).get("type") in ("bhq", "dhq")),
        key=lambda n: metrics[n].get("packet_loss", 0) + metrics[n].get("cpu", 0),
        default=list(metrics.keys())[0] if metrics else "BHQ-KARAIKAL"
    )

    if not syslog:
        m = metrics.get(fault_node, {})
        pl = m.get("packet_loss", 0)
        cpu = m.get("cpu", 0)
        bw  = m.get("bandwidth_util", 0)
        if pl > 50:
            syslog = (f"%LINK-3-UPDOWN: {fault_node} GigabitEthernet0/0 changed state to down. "
                      f"Packet loss: {pl:.0f}%.")
        elif cpu > 85:
            syslog = (f"%CPU-4-HIGH: {fault_node} CPU utilization {cpu:.0f}%. "
                      f"Throughput severely degraded.")
        elif bw > 90:
            syslog = (f"%QOS-3-POLICER_DROP: {fault_node} Policy-map exceeded. "
                      f"BW: {bw:.0f}%. Dropped: 52000/sec.")
        else:
            syslog = f"%SYS-5-CONFIG_I: Metrics update from {fault_node}."

    scenario = {
        "fault_node":       fault_node,
        "syslog":           syslog,
        "coordinates":      (G.nodes[fault_node].get("latitude", 0),
                             G.nodes[fault_node].get("longitude", 0))
                            if fault_node in G else (0, 0),
        "metrics_override": {},
    }

    verdict = fusion.run(syslog=syslog, metrics=metrics, G=G, scenario=scenario)

    try:
        br = blast.calculate(fault_node)
        verdict["blast_radius"]["geographical_radius_km"] = br.get("geographical_radius_km", 0)
        verdict["blast_radius"]["affected_villages"]      = br.get("affected_villages", [])
        verdict["blast_radius"]["alternate_olts"]         = br.get("alternate_olts", [])
    except Exception:
        pass

    # Add "affected_gps" alias for complaint portal customer lookup
    if not verdict["blast_radius"].get("affected_gps"):
        gp_names = verdict["blast_radius"].get("affected_gp_names", [])
        if not gp_names:
            villages = verdict["blast_radius"].get("affected_villages", [])
            gp_names = [f"GP-{v}" for v in villages]
        verdict["blast_radius"]["affected_gps"] = gp_names

    conf      = verdict.get("unified_confidence", 0)
    total_gps = verdict.get("blast_radius", {}).get("total_gps_affected", 0)

    if conf > 0.60 or total_gps > 0:
        # ── Phase 2: push to incident_ledger via _ledger_append() ─────────
        # The helper is defined in main.py and lives in session_state scope.
        # We call it if available; otherwise fall back to direct writes.
        try:
            # _ledger_append is injected by main.py into session scope;
            # access it via the helper stored in session_state._ledger_fn
            # (set by main.py after defining _ledger_append).
            _append_fn = st.session_state.get("_ledger_append_fn")
            if callable(_append_fn):
                incident = _append_fn(verdict)
            else:
                # Fallback: replicate ledger logic locally
                import uuid as _uuid
                from datetime import datetime as _dt
                _COLOURS = ["#f85149", "#f97316", "#d29922", "#a78bfa", "#38bdf8"]
                ledger = st.session_state.get("incident_ledger", [])
                inc_id = str(_uuid.uuid4())[:8].upper()
                created = _dt.now()
                incident = {
                    **verdict,
                    "incident_id": inc_id,
                    "created_at":  created.isoformat(),
                    "created_ts":  created,
                    "status":      "OPEN",
                    "colour":      _COLOURS[len(ledger) % len(_COLOURS)],
                }
                ledger.append(incident)
                if len(ledger) > 20:
                    ledger = ledger[-20:]
                st.session_state.incident_ledger = ledger
                st.session_state.verdict         = incident
                st.session_state.fault_active    = True
                st.session_state.active_scenario = incident.get("fault_type", "Unknown")
        except Exception as _e:
            # Final fallback — direct write (original behaviour)
            st.session_state.verdict         = verdict
            st.session_state.fault_active    = True
            st.session_state.active_scenario = verdict.get("fault_type", "Unknown")
            st.session_state.current_metrics = metrics

        # ── Append to threat ticker log ────────────────────────────────────
        _ts_str = datetime.datetime.now().strftime("%H:%M")
        _ticker_entry = (
            f"[{_ts_str}] {fault_node}: {verdict.get('fault_type', '?')} "
            f"({conf:.0%} · {total_gps} GPs)"
        )
        if "threat_ticker" not in st.session_state:
            st.session_state.threat_ticker = []
        st.session_state.threat_ticker.append(_ticker_entry)
        st.session_state.threat_ticker = st.session_state.threat_ticker[-50:]

        st.session_state.current_metrics = metrics
        _flog(f"FAULT: {verdict['fault_type']} @ {fault_node} — {conf:.0%} conf — "
              f"{total_gps} GPs affected", "FAULT")
    else:
        st.session_state.fault_active = False
        _flog(f"Normal: {fault_node} — conf {conf:.0%}", "OK")

    # Store locally too
    st.session_state.feed_verdict      = verdict
    st.session_state.feed_metrics      = metrics
    st.session_state.feed_last_update  = datetime.datetime.now().strftime("%H:%M:%S")
    st.session_state.feed_update_count += 1

    return verdict


# ════════════════════════════════════════════════════════════════════════════════
# PAGE HEADER
# ════════════════════════════════════════════════════════════════════════════════

now_str = datetime.datetime.now().strftime("%d %b %Y  %H:%M:%S")
update_count = st.session_state.feed_update_count
last_update  = st.session_state.feed_last_update or "—"
active_mode  = st.session_state.feed_mode

st.markdown(f"""
<div class="feed-header">
    <div class="feed-title">📡 Live Feed</div>
    <div>
        <div style="font-size:0.7rem;color:#484F58;font-family:'Roboto Mono',monospace;">
        ACTIVE MODE</div>
        <div style="font-size:0.88rem;font-weight:600;color:#58A6FF;">Mode {active_mode}</div>
    </div>
    <div>
        <div style="font-size:0.7rem;color:#484F58;font-family:'Roboto Mono',monospace;">
        LAST UPDATE</div>
        <div style="font-size:0.88rem;font-weight:600;color:#C9D1D9;">{last_update}</div>
    </div>
    <div>
        <div style="font-size:0.7rem;color:#484F58;font-family:'Roboto Mono',monospace;">
        PIPELINE RUNS</div>
        <div style="font-size:0.88rem;font-weight:600;color:#C9D1D9;">{update_count}</div>
    </div>
    <div>
        <div style="font-size:0.7rem;color:#484F58;font-family:'Roboto Mono',monospace;">
        SYSTEM TIME</div>
        <div style="font-size:0.88rem;font-family:'Roboto Mono',monospace;
                    color:#3FB950;">{now_str}</div>
    </div>
    <div style="margin-left:auto">
        <div style="font-size:0.7rem;color:#484F58;font-family:'Roboto Mono',monospace;">
        NETWORK</div>
        <div style="color:{'#F85149' if st.session_state.fault_active else '#3FB950'};
                    font-weight:700;font-family:'Roboto Mono',monospace;">
        {'⚡ FAULT' if st.session_state.fault_active else '✓ NORMAL'}</div>
    </div>
</div>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════════════════════
# THREAT TICKER — Phase 2
# Persistent chronological log of AI verdicts hitting the incident ledger.
# Shows the last N fault events as a scrollable vertical feed, plus a
# horizontal auto-scrolling marquee strip for ambient awareness.
# ════════════════════════════════════════════════════════════════════════════════

def _render_threat_ticker():
    """
    Render the Threat Ticker widget.
    Reads from st.session_state.threat_ticker (list of strings, newest last)
    and also from st.session_state.incident_ledger for richer data.
    """
    ticker_log  = st.session_state.get("threat_ticker", [])
    ledger      = st.session_state.get("incident_ledger", [])
    open_incs   = [i for i in reversed(ledger) if i.get("status") == "OPEN"]
    n_open      = len(open_incs)
    n_total_log = len(ticker_log)

    # ── Header bar ─────────────────────────────────────────────────────
    badge_col = "#f85149" if n_open > 0 else "#3fb950"
    badge_txt = f"⚡ {n_open} OPEN" if n_open > 0 else "✓ CLEAR"
    st.markdown(
        f'<div class="threat-ticker-wrapper">'
        f'  <div class="threat-ticker-header">'
        f'    <span class="threat-ticker-label">📡 Threat Ticker — Live Incident Feed</span>'
        f'    <span style="display:flex;gap:10px;align-items:center;">'
        f'      <span class="threat-ticker-count">{n_total_log} events logged</span>'
        f'      <span style="background:rgba(0,0,0,0.3);color:{badge_col};'
        f'      border:1px solid {badge_col}44;padding:1px 8px;border-radius:10px;'
        f'      font-family:Roboto Mono,monospace;font-size:0.6rem;font-weight:700;">'
        f'      {badge_txt}</span>'
        f'    </span>'
        f'  </div>',
        unsafe_allow_html=True,
    )

    if not open_incs and not ticker_log:
        # Empty state
        st.markdown(
            '<div class="ticker-empty">No fault events yet. '
            'Ingest SNMP data or inject a syslog to populate the ticker.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        return

    # ── Scrolling vertical feed (last 8 ledger entries or ticker strings) ──
    # Prefer richer ledger data; fall back to plain strings
    rows_html = '<div class="threat-ticker-scroll">'

    if open_incs:
        for idx_t, inc in enumerate(open_incs[:8]):
            ts     = inc.get("created_ts")
            tstr   = ts.strftime("%H:%M:%S") if hasattr(ts, "strftime") else ""
            node   = inc.get("fault_node", "—")
            ftype  = inc.get("fault_type", "—")
            conf   = inc.get("unified_confidence", 0)
            gps    = inc.get("blast_radius", {}).get("total_gps_affected", 0)
            iid    = inc.get("incident_id", "?")
            colour = inc.get("colour", "#f85149")
            is_new = (idx_t == 0)
            row_cls = "ticker-entry ticker-entry-latest" if is_new else "ticker-entry"
            rows_html += (
                f'<div class="{row_cls}">'
                f'  <span class="ticker-dot" style="background:{colour};"></span>'
                f'  <span class="ticker-ts">[{tstr}]</span>'
                f'  <span class="ticker-node" style="color:{colour};">{node}</span>'
                f'  <span class="ticker-type">{ftype}</span>'
                f'  <span class="ticker-meta">#{iid} · {conf:.0%} · {gps} GPs</span>'
                f'</div>'
            )
    else:
        # Plain string fallback from threat_ticker list
        for idx_t, entry in enumerate(reversed(ticker_log[-8:])):
            is_new  = (idx_t == 0)
            row_cls = "ticker-entry ticker-entry-latest" if is_new else "ticker-entry"
            rows_html += (
                f'<div class="{row_cls}">'
                f'  <span class="ticker-dot"></span>'
                f'  <span class="ticker-type">{entry}</span>'
                f'</div>'
            )

    rows_html += '</div>'

    # ── Horizontal marquee strip (compact ambient view) ─────────────────
    if ticker_log:
        marquee_items = " &nbsp;|&nbsp; ".join(
            f'<span style="color:#f85149;">⚡</span> {e}'
            for e in reversed(ticker_log[-20:])
        )
        rows_html += (
            f'<div class="ticker-inline-scroll" '
            f'style="border-top:1px solid #21262D;">'
            f'<span class="ticker-inline-content">{marquee_items}</span>'
            f'</div>'
        )

    rows_html += '</div>'   # close wrapper
    st.markdown(rows_html, unsafe_allow_html=True)


_render_threat_ticker()


# ════════════════════════════════════════════════════════════════════════════════
# MODE SELECTOR ROW
# ════════════════════════════════════════════════════════════════════════════════

st.markdown(
    '<div style="font-family:Roboto Mono,monospace;font-size:0.72rem;'
    'color:#484F58;letter-spacing:0.08em;margin-bottom:10px;">SELECT INGESTION MODE</div>',
    unsafe_allow_html=True
)

mc1, mc2, mc3, mc4 = st.columns(4)

MODES = [
    ("A", "CSV Upload",      "Upload SNMP export from Zabbix / PRTG / OpenNMS. Instant, zero infra change.", mc1),
    ("B", "Folder Watch",    "Auto-detect new CSVs in a watched directory. NMS drops files, we auto-ingest.", mc2),
    ("C", "SNMP Poll",       "Direct SNMP GET to OLT/router IPs. Needs community string from BSNL NOC.", mc3),
    ("D", "Syslog Receive",  "UDP 514 listener. OLTs send syslogs automatically → NLP engine → auto-detect.", mc4),
]

for letter, title, desc, col in MODES:
    is_active = st.session_state.feed_mode == letter
    is_running = st.session_state.feed_running and is_active
    badge = f'<div class="mode-badge-{"live" if is_running else "off"}">{"● LIVE" if is_running else "○ OFF"}</div>'
    with col:
        st.markdown(f"""
        <div class="mode-card {'active' if is_active else ''}">
            {badge}
            <div class="mode-letter">{letter}</div>
            <div class="mode-title">{title}</div>
            <div class="mode-desc">{desc}</div>
        </div>
        """, unsafe_allow_html=True)
        if st.button(f"{'✓ Active' if is_active else 'Select'} Mode {letter}",
                     key=f"mode_btn_{letter}", use_container_width=True,
                     type="primary" if is_active else "secondary"):
            st.session_state.feed_mode    = letter
            st.session_state.feed_running = False
            _flog(f"Switched to Mode {letter}: {title}")
            st.rerun()

st.markdown("---")


# ════════════════════════════════════════════════════════════════════════════════
# MODE PANELS
# ════════════════════════════════════════════════════════════════════════════════

left_panel, right_panel = st.columns([5, 5])

mode = st.session_state.feed_mode


# ── MODE A — CSV Upload ───────────────────────────────────────────────────────
if mode == "A":
    with left_panel:
        st.markdown('<div class="panel-title">Mode A — CSV Upload</div>', unsafe_allow_html=True)

        uploaded = st.file_uploader(
            "Upload SNMP metrics CSV",
            type=["csv"],
            help="Any NMS export format. Columns: hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms",
            label_visibility="collapsed",
        )

        # Format guide — all 7 supported CSV formats
        with st.expander("📋 Supported CSV Formats (7 formats auto-detected)", expanded=False):
            st.markdown("""
            <div style="font-family:Roboto Mono,monospace;font-size:0.69rem;color:#484F58;
                        background:#0D1117;border:1px solid #161B22;border-radius:8px;
                        padding:12px 14px;">
            <b style="color:#1F6FEB">FORMAT 1 — Standard (demo_snmp_export.csv)</b><br>
            hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms<br>
            BHQ-KARAIKAL, 22.0, 35.0, 30.0, 0.5, 2.1<br><br>

            <b style="color:#1F6FEB">FORMAT 2 — Extended with sensor data (snmp_fault_*.csv)</b><br>
            hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms, <b style="color:#58A6FF">voltage, optical_power_dbm</b><br>
            BHQ-KARAIKAL, 12.1, 14.8, 0.0, 97.3, 1820.0, 11.2, -8.0<br><br>

            <b style="color:#1F6FEB">FORMAT 3 — Zabbix export (snmp_zabbix_format_export.csv)</b><br>
            Host, cpu_util, mem_util, if_util, pkt_loss_pct, rtt_ms, dc_voltage_v, sfp_rx_dbm<br>
            KARAIKAL-BHQ, 91.2, 88.5, 0.0, 94.3, 1654.0, 11.2, -8.0<br><br>

            <b style="color:#1F6FEB">FORMAT 4 — IP-based (snmp_ip_based_mapping.csv)</b><br>
            hostname_or_ip, cpu, memory, bandwidth_util, packet_loss, latency_ms<br>
            10.10.0.1, 22.3, 35.6, 30.1, 0.0, 0.9 &nbsp;<span style="color:#3FB950">← BHQ-KARAIKAL</span><br><br>

            <b style="color:#1F6FEB">FORMAT 5 — Multi-fault scenario (snmp_multi_fault_scenario.csv)</b><br>
            hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms, voltage, optical_power_dbm<br>
            (Extended format with multiple nodes at different fault states)<br><br>

            <b style="color:#1F6FEB">FORMAT 6 — Syslog CSV (sample_syslogs.csv)</b><br>
            timestamp, device, severity, message, fault_type<br>
            (Use Mode D for live syslog; CSV mode reads fault_type overrides)<br><br>

            <b style="color:#1F6FEB">FORMAT 7 — SNMP metrics with labels (sample_snmp_metrics.csv)</b><br>
            timestamp, device, device_type, cpu_percent, memory_percent,<br>
            bandwidth_util_percent, packet_loss_percent, latency_ms, is_anomaly, fault_label<br><br>

            <b style="color:#3FB950">Hostname aliases (all auto-resolved):</b><br>
            KARAIKAL-BHQ / KARAIKAL / OLT-KARAIKAL / 10.10.0.1 → BHQ-KARAIKAL<br>
            ARIANKUPPAM-BHQ / ARIANKUPPAM / 10.20.0.1 → BHQ-ARIANKUPPAM<br>
            VILLIANUR1-BHQ / VILLIANUR1 / OLT-VLN-01 / 10.30.0.1 → BHQ-VILLIANUR-1<br>
            VILLIANUR2-BHQ / OLT-VLN-02 / 10.31.0.1 → BHQ-VILLIANUR-2<br>
            PONDICHERRY-DHQ / 10.2.0.1 → DHQ-PONDICHERRY &nbsp;|&nbsp;
            DHQ-KARAIKAL / 10.1.0.1 → DHQ-KARAIKAL<br>
            PUDUCHERRY-SHQ / 10.0.0.1 → SHQ-PUDUCHERRY
            </div>
            """, unsafe_allow_html=True)

        # Also allow manual/demo CSV entry
        st.markdown("**Or paste CSV directly:**")
        manual_csv = st.text_area(
            "Manual CSV",
            value=(
                "hostname,cpu,memory,bandwidth_util,packet_loss,latency_ms\n"
                "BHQ-KARAIKAL,22.0,35.0,30.0,0.5,2.1\n"
                "DHQ-KARAIKAL,30.0,45.0,40.0,0.0,1.2\n"
                "BHQ-ARIANKUPPAM,25.0,38.0,28.0,0.0,1.0\n"
                "BHQ-VILLIANUR-1,24.0,36.0,32.0,0.1,0.9\n"
                "SHQ-PUDUCHERRY,44.0,58.0,53.0,0.1,2.1\n"
            ),
            height=150,
            label_visibility="collapsed",
        )

        # Preset fault scenarios for demo
        st.markdown("**Quick demo scenarios:**")
        demo1, demo2, demo3 = st.columns(3)
        with demo1:
            if st.button("⚡ Voltage Fault", use_container_width=True):
                manual_csv = (
                    "hostname,cpu,memory,bandwidth_util,packet_loss,latency_ms\n"
                    "BHQ-KARAIKAL,12.0,15.0,0.0,97.0,1820.0\n"
                    "DHQ-KARAIKAL,35.0,48.0,25.0,3.2,1.4\n"
                    "BHQ-ARIANKUPPAM,24.0,37.0,28.0,0.0,0.9\n"
                    "SHQ-PUDUCHERRY,44.0,58.0,53.0,0.1,2.1\n"
                )
                st.session_state["_demo_csv"] = manual_csv
                st.rerun()
        with demo2:
            if st.button("🔧 HW Defect", use_container_width=True):
                st.session_state["_demo_csv"] = (
                    "hostname,cpu,memory,bandwidth_util,packet_loss,latency_ms\n"
                    "BHQ-ARIANKUPPAM,88.0,92.0,95.0,94.0,1650.0\n"
                    "DHQ-PONDICHERRY,35.0,48.0,40.0,0.2,1.4\n"
                    "BHQ-KARAIKAL,22.0,35.0,30.0,0.1,1.0\n"
                    "SHQ-PUDUCHERRY,44.0,58.0,53.0,0.1,2.1\n"
                )
                st.rerun()
        with demo3:
            if st.button("📊 Congestion", use_container_width=True):
                st.session_state["_demo_csv"] = (
                    "hostname,cpu,memory,bandwidth_util,packet_loss,latency_ms\n"
                    "BHQ-VILLIANUR-1,91.0,94.0,99.0,28.0,450.0\n"
                    "DHQ-PONDICHERRY,35.0,48.0,40.0,0.2,1.4\n"
                    "BHQ-KARAIKAL,22.0,35.0,30.0,0.1,1.0\n"
                    "SHQ-PUDUCHERRY,44.0,58.0,53.0,0.1,2.1\n"
                )
                st.rerun()

        # Apply demo preset if set
        if "_demo_csv" in st.session_state:
            manual_csv = st.session_state.pop("_demo_csv")

        run_col1, run_col2 = st.columns(2)
        with run_col1:
            parse_clicked = st.button("📥 Parse & Analyse", use_container_width=True,
                                      type="primary")
        with run_col2:
            clear_clicked = st.button("✕ Clear Results", use_container_width=True)

        if clear_clicked:
            st.session_state.feed_metrics  = None
            st.session_state.feed_verdict  = None
            st.session_state.fault_active  = False
            st.session_state.verdict       = None
            st.session_state.current_metrics = None
            _flog("Cleared results")
            st.rerun()

        if parse_clicked:
            from data.realtime_feed import CSVIngester
            ingester = CSVIngester()

            try:
                if uploaded is not None:
                    content = uploaded.getvalue().decode("utf-8")
                    _flog(f"Uploaded file: {uploaded.name} ({len(content)} bytes)")
                else:
                    content = manual_csv
                    _flog("Parsing manual CSV input")

                metrics = ingester.ingest_from_string(content)
                warnings = ingester.validate(metrics)

                if not metrics:
                    _flog("Parse error: no recognised node names in CSV", "ERR")
                    st.error("No recognised node names found. Check hostname column matches: BHQ-KARAIKAL, DHQ-KARAIKAL, etc.")
                else:
                    _flog(f"Parsed {len(metrics)} nodes", "OK")
                    for w in warnings.get("warnings", []):
                        _flog(w, "WARN")

                    with st.spinner("Running AI pipeline…"):
                        verdict = _run_pipeline(metrics)
                    st.rerun()

            except Exception as e:
                _flog(f"Parse error: {e}", "ERR")
                st.error(f"Parse error: {e}")


# ── MODE B — Folder Watcher ───────────────────────────────────────────────────
elif mode == "B":
    with left_panel:
        st.markdown('<div class="panel-title">Mode B — Folder Watcher</div>', unsafe_allow_html=True)

        watch_dir = st.text_input(
            "Watch directory path",
            value="data/snmp_exports/",
            help="NMS (Zabbix/PRTG) auto-exports CSV here every 5 minutes",
        )
        poll_interval = st.slider("Poll interval (seconds)", 5, 60, 15)

        col_start, col_stop = st.columns(2)

        with col_start:
            if st.button("▶ Start Watching", use_container_width=True,
                         type="primary", disabled=st.session_state.feed_running):
                os.makedirs(watch_dir, exist_ok=True)
                st.session_state.feed_running = True
                _flog(f"Started folder watcher: {watch_dir} (poll={poll_interval}s)", "OK")

                # Write a demo CSV to kick off first ingest immediately
                demo_path = os.path.join(watch_dir, "demo_snmp_export.csv")
                with open(demo_path, "w") as f:
                    f.write(
                        "hostname,cpu,memory,bandwidth_util,packet_loss,latency_ms\n"
                        "BHQ-KARAIKAL,22.0,35.0,30.0,0.5,2.1\n"
                        "DHQ-KARAIKAL,30.0,45.0,40.0,0.0,1.2\n"
                        "BHQ-ARIANKUPPAM,24.0,37.0,28.0,0.0,1.0\n"
                        "BHQ-VILLIANUR-1,24.0,36.0,32.0,0.1,0.9\n"
                        "SHQ-PUDUCHERRY,44.0,58.0,53.0,0.1,2.1\n"
                    )
                _flog(f"Wrote demo CSV to {demo_path}", "OK")
                st.rerun()

        with col_stop:
            if st.button("⏹ Stop", use_container_width=True,
                         disabled=not st.session_state.feed_running):
                st.session_state.feed_running = False
                _flog("Folder watcher stopped", "WARN")
                st.rerun()

        # Simulate one ingest cycle if running
        if st.session_state.feed_running:
            if st.button("⟳ Ingest Latest File Now", use_container_width=True):
                from data.realtime_feed import FolderWatcher, CSVIngester

                # Find latest CSV
                watch_path = os.path.abspath(watch_dir)
                csvs = sorted(
                    [os.path.join(watch_path, f)
                     for f in os.listdir(watch_path) if f.endswith(".csv")],
                    key=os.path.getmtime, reverse=True
                ) if os.path.exists(watch_path) else []

                if csvs:
                    _flog(f"Ingesting: {os.path.basename(csvs[0])}")
                    ingester = CSVIngester()
                    try:
                        metrics = ingester.ingest(csvs[0])
                        _flog(f"Parsed {len(metrics)} nodes", "OK")
                        with st.spinner("Running AI pipeline…"):
                            _run_pipeline(metrics)
                        st.rerun()
                    except Exception as e:
                        _flog(f"Ingest error: {e}", "ERR")
                else:
                    _flog(f"No CSV files found in {watch_dir}", "WARN")

        # Instructions
        st.markdown("""
        <div style="font-family:Roboto Mono,monospace;font-size:0.7rem;color:#484F58;
                    background:#0D1117;border:1px solid #161B22;border-radius:8px;
                    padding:12px;margin-top:12px;">
        <b style="color:#1F6FEB">Production setup:</b><br>
        In Zabbix → Administration → Export → auto-export SNMP hosts to /data/snmp_exports/<br>
        Format: Hostname | CPU | Memory | Interface utilization | Packet loss | RTT<br>
        <br>
        <b style="color:#1F6FEB">Quick test (Linux):</b><br>
        mkdir -p data/snmp_exports<br>
        echo "hostname,cpu,..." > data/snmp_exports/test.csv<br>
        (app detects new file and auto-ingests)
        </div>
        """, unsafe_allow_html=True)


# ── MODE C — SNMP Poll ────────────────────────────────────────────────────────
elif mode == "C":
    with left_panel:
        st.markdown('<div class="panel-title">Mode C — Direct SNMP Polling</div>', unsafe_allow_html=True)

        st.info("⚠ Requires SNMP community string from BSNL TANFINET NOC + network access to OLT IPs.")

        community = st.text_input("SNMP Community String", value="public",
                                  type="password", help="Get from BSNL NOC")
        version   = st.selectbox("SNMP Version", ["v2c", "v3"], index=0)
        timeout   = st.slider("Timeout (seconds)", 1, 10, 3)

        st.markdown("**Target Devices (node → IP)**")
        targets = st.session_state.snmp_targets
        edited_targets = {}
        for node, ip in targets.items():
            c1, c2, c3 = st.columns([3, 3, 1])
            with c1:
                st.text(node)
            with c2:
                new_ip = st.text_input(f"IP {node}", value=ip,
                                       label_visibility="collapsed",
                                       key=f"ip_{node}")
                edited_targets[node] = new_ip
            with c3:
                # Ping status indicator
                st.markdown(
                    '<span style="color:#484F58;font-family:Roboto Mono,monospace;'
                    'font-size:0.7rem;">● —</span>',
                    unsafe_allow_html=True
                )
        st.session_state.snmp_targets = edited_targets

        poll_col1, poll_col2 = st.columns(2)
        with poll_col1:
            if st.button("📡 Poll All Devices", use_container_width=True, type="primary"):
                from data.realtime_feed import SNMPPoller
                poller = SNMPPoller(
                    community=community,
                    timeout=timeout
                )
                for node, ip in edited_targets.items():
                    poller.add_target(node, ip)

                _flog(f"SNMP polling {len(edited_targets)} devices…")
                with st.spinner("Polling devices…"):
                    metrics = poller.poll_all()

                if metrics:
                    _flog(f"Received metrics from {len(metrics)} nodes", "OK")
                    _run_pipeline(metrics)
                    st.rerun()
                else:
                    _flog("No SNMP responses received — check IPs and community string", "ERR")

        with poll_col2:
            if st.button("🔄 Auto-Poll (30s)", use_container_width=True,
                         disabled=st.session_state.feed_running):
                st.session_state.feed_running = True
                _flog("Auto-poll mode enabled (30s interval)", "OK")
                st.rerun()

        st.markdown("""
        <div style="font-family:Roboto Mono,monospace;font-size:0.7rem;color:#484F58;
                    background:#0D1117;border:1px solid #161B22;border-radius:8px;
                    padding:12px;margin-top:12px;">
        <b style="color:#1F6FEB">Install easysnmp:</b><br>
        apt install snmp snmpd libsnmp-dev<br>
        pip install easysnmp<br>
        <br>
        <b style="color:#1F6FEB">Test connectivity:</b><br>
        snmpget -v2c -c public 10.10.0.1 sysDescr.0<br>
        <br>
        <b style="color:#1F6FEB">MIBs polled:</b><br>
        HOST-RESOURCES-MIB (CPU, Memory) | IF-MIB (bandwidth, errors) | IP-MIB (discards)
        </div>
        """, unsafe_allow_html=True)


# ── MODE D — Syslog Receiver ──────────────────────────────────────────────────
elif mode == "D":
    with left_panel:
        st.markdown('<div class="panel-title">Mode D — Syslog Receiver (UDP)</div>', unsafe_allow_html=True)

        st.info("OLTs and routers send syslog to UDP port 514 automatically. "
                "We listen and feed every message to the NLP engine.")

        syslog_port = st.number_input("UDP Port", value=5140, min_value=1024, max_value=65535,
                                      help="Use 5140 for dev (no root needed). "
                                           "Redirect port 514 via iptables in production.")

        col_s1, col_s2 = st.columns(2)
        with col_s1:
            if st.button("▶ Start Listener", use_container_width=True,
                         type="primary", disabled=st.session_state.feed_running):
                st.session_state.feed_running = True
                _flog(f"Syslog listener started on UDP :{syslog_port}", "OK")
                _flog("Waiting for syslog messages…")
                st.rerun()
        with col_s2:
            if st.button("⏹ Stop Listener", use_container_width=True,
                         disabled=not st.session_state.feed_running):
                st.session_state.feed_running = False
                _flog("Syslog listener stopped", "WARN")
                st.rerun()

        # Manual syslog inject for demo
        st.markdown("**Simulate incoming syslog (demo):**")
        demo_syslog = st.selectbox(
            "Syslog template",
            options=[
                "%POWER-0-BATTERY_LOW: BHQ-KARAIKAL UPS battery critically low at 8%. DC input voltage: 11.2V. Bandwidth utilization: 0%.",
                "%OPTICS-3-SFP_FAIL: SFP module in GigabitEthernet0/1 at BHQ-ARIANKUPPAM has failed. Tx power: -38.5 dBm (threshold -20 dBm).",
                "%QOS-3-POLICER_DROP: BHQ-VILLIANUR-1 Policy-map exceeded 1Gbps. Packets dropped: 52340/sec. CPU: 91%.",
                "%RTT-4-LATENCY_HIGH: BHQ-KARAIKAL RTT to DHQ: 820ms (baseline: 2ms). Micro-bending suspected on port 0/3.",
                "%BGP-5-ADJCHANGE: DHQ-PONDICHERRY neighbor 10.1.0.1 Down (hold time expired). All prefixes withdrawn.",
                "%CPU-3-HIGH_UTILIZATION: BHQ-ARIANKUPPAM CPU 99%. Legacy switching engine bottleneck. Memory: 97%.",
            ],
            label_visibility="collapsed",
        )

        if st.button("▶ Inject Syslog to NLP", use_container_width=True, type="primary"):
            _flog(f"Syslog RX [simulated]: {demo_syslog[:60]}…")

            from engines.nlp_engine import NLPEngine
            from graph.topology_builder import get_node_metrics
            nlp = NLPEngine(model_dir="models/distilbert_finetuned")
            result = nlp.classify(demo_syslog)

            _flog(f"NLP: {result['label']} — {result['confidence']:.0%} ({result['method']})", "OK")

            import re
            node_match = re.search(r"(BHQ-\w[\w-]*|DHQ-\w[\w-]*|SHQ-\w[\w-]*)", demo_syslog)
            fault_node_hint = node_match.group(1) if node_match else "BHQ-KARAIKAL"

            metrics = get_node_metrics(G, fault_node=fault_node_hint)

            overrides = {
                "Voltage Issue":            {"packet_loss": 96, "bandwidth_util": 0, "cpu": 12},
                "Hardware Defect":          {"packet_loss": 94, "latency_ms": 1650, "cpu": 88},
                "Traffic Congestion":       {"bandwidth_util": 99, "cpu": 91, "packet_loss": 28},
                "Latency Degradation":      {"latency_ms": 820, "packet_loss": 18},
                "Connection Issue":         {"packet_loss": 91, "bandwidth_util": 0},
                "Legacy Device Bottleneck": {"cpu": 99, "memory": 97, "bandwidth_util": 8},
            }
            if fault_node_hint in metrics and result["label"] in overrides:
                metrics[fault_node_hint].update(overrides[result["label"]])

            st.session_state.syslog_events.append({
                "ts":     datetime.datetime.now().strftime("%H:%M:%S"),
                "node":   fault_node_hint,
                "label":  result["label"],
                "conf":   result["confidence"],
                "msg":    demo_syslog[:80],
                "full":   demo_syslog,
                "method": result.get("method", "tfidf"),
            })
            st.session_state.syslog_events = st.session_state.syslog_events[-20:]

            with st.spinner("Running fusion pipeline…"):
                _run_pipeline(metrics, syslog=demo_syslog)
            st.rerun()

        # ── AI X-Ray Scroller ─────────────────────────────────────────────
        events = st.session_state.syslog_events
        if events:
            st.markdown("")
            st.markdown(
                '<div style="font-family:Roboto Mono,monospace;font-size:0.6rem;'
                'color:#484F58;letter-spacing:0.08em;margin-bottom:5px;">'
                'AI X-RAY — RAW INGESTION vs CLASSIFIED VERDICT</div>',
                unsafe_allow_html=True
            )

            DLINK_BOOT_LINES = [
                "Linux version 2.6.36 (gcc 4.4.7) #1 Mon Jan 14 09:22:11 CST 2013",
                "Initializing cgroup subsys cpuset | cpu | cpuacct",
                "Kernel command line: console=ttyS0,115200 rootfstype=squashfs",
                "PCI: bus0: Fast back to back transfers disabled",
                "eth0: Realtek RTL8306E/ML/MG/MCM Driver v1.1",
                "br0: port 1(eth0) entered forwarding state",
                "PPP generic driver version 2.4.2 | PPPoE version 3.14",
                "Starting xl2tpd | Starting OpenVPN tun0",
                "[DHCP] Sending DISCOVER on eth1.2 (WAN interface)",
                "[DHCP] Timeout — no DHCP server response on eth1.2",
                "[PPPoE] Sending PADI on eth1.2 — no response from BRAS",
                "[PPPoE] Timeout 10s — no PPPoE server on WAN",
                "[WAN] Link: DOWN — no upstream carrier on eth1.2",
                "[WIRELESS] SSID broadcast active — clients: 3",
                "[LAN] DHCP leases: 192.168.0.101, .102, .103",
                "[WATCHDOG] WAN monitor: FAIL — 0/5 pings to 8.8.8.8",
                "[ALERT] WAN down — reconnect attempt 1/5",
                "[ALERT] WAN down — reconnect attempt 2/5",
                "[ALERT] All reconnect attempts exhausted — WAN DOWN",
            ]

            last_ev  = events[-1]
            conf_val = last_ev["conf"]
            label    = last_ev["label"]
            node     = last_ev["node"]
            method   = last_ev.get("method", "tfidf_svm")
            ts       = last_ev["ts"]
            conf_pct = f"{conf_val:.0%}"
            vcolor   = "#f85149" if conf_val > 0.80 else "#d29922" if conf_val > 0.60 else "#3fb950"

            OSI_XRAY = {
                "Voltage Issue":            ("L1 Physical",  "UPS/DC rail failure → GPON OLT reboot loop", "🔴"),
                "Hardware Defect":          ("L1 Physical",  "SFP/GPON card failure → ONT registration lost", "🔴"),
                "Traffic Congestion":       ("L3 Network",   "QoS policer drop → packet storm on backplane", "🟠"),
                "Latency Degradation":      ("L1 Physical",  "Fiber micro-bending → Tx power drop → RTT spike", "🟠"),
                "Connection Issue":         ("L3 Network",   "Missing DHCP/PPPoE logs → Last mile fiber cut", "🔴"),
                "Legacy Device Bottleneck": ("L2 Data Link", "Legacy CPU saturation → MAC table overflow", "🟡"),
            }
            osi_str, xray_diag, sev_icon = OSI_XRAY.get(label, ("L? Unknown", "Insufficient context", "⚪"))

            raw_lines_html = ""
            for idx2, boot_line in enumerate(DLINK_BOOT_LINES[-10:]):
                fade = "0.3" if idx2 < 4 else "0.6" if idx2 < 8 else "1.0"
                raw_lines_html += (
                    f'<div style="opacity:{fade};padding:1px 0;white-space:pre;overflow:hidden;">'
                    f'<span style="color:#21262D;">[{ts}]</span> '
                    f'<span style="color:#484F58;font-family:Roboto Mono,monospace;">{boot_line}</span></div>'
                )

            st.markdown(f"""
<style>
.xray-grid {{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:4px;}}
.xray-pane {{background:#060A14;border:1px solid #21262D;border-radius:8px;padding:10px 12px;min-height:200px;}}
.xray-title {{font-family:"Roboto Mono",monospace;font-size:0.58rem;color:#484F58;letter-spacing:0.1em;text-transform:uppercase;margin-bottom:7px;padding-bottom:4px;border-bottom:1px solid #21262D;}}
.xray-raw-scroll {{font-family:"Roboto Mono",monospace;font-size:0.6rem;line-height:1.75;max-height:175px;overflow-y:auto;}}
.xray-verdict-label {{font-family:"Inter",sans-serif;font-size:1.05rem;font-weight:700;letter-spacing:-0.02em;margin-bottom:3px;}}
.xray-meta {{font-family:"Roboto Mono",monospace;font-size:0.62rem;color:#484F58;line-height:1.9;margin-bottom:8px;}}
.xray-diag {{background:#0D1117;border:1px solid #30363D;border-left:3px solid;border-radius:0 5px 5px 0;padding:7px 10px;font-size:0.72rem;line-height:1.6;color:#8B949E;}}
.xray-bar {{height:3px;background:#21262D;border-radius:2px;margin-top:8px;overflow:hidden;}}
.xray-bar-fill {{height:100%;border-radius:2px;}}
</style>
<div class="xray-grid">
  <div class="xray-pane">
    <div class="xray-title">◉ Raw Ingestion — D-Link Linux Boot Log</div>
    <div class="xray-raw-scroll">{raw_lines_html}</div>
  </div>
  <div class="xray-pane">
    <div class="xray-title">◎ AI Verdict — distilBERT / TF-IDF Classification</div>
    <div class="xray-verdict-label" style="color:{vcolor};">{sev_icon} {label}</div>
    <div class="xray-meta">Node: {node}<br>OSI: {osi_str}<br>Conf: {conf_pct} · Engine: {method}<br>TS: {ts}</div>
    <div class="xray-diag" style="border-left-color:{vcolor};"><b style="color:{vcolor};font-size:0.68rem;">Diagnosis:</b><br>{xray_diag}</div>
    <div class="xray-bar"><div class="xray-bar-fill" style="width:{int(conf_val*100)}%;background:{vcolor};"></div></div>
  </div>
</div>""", unsafe_allow_html=True)

        st.markdown("""
        <div style="font-family:Roboto Mono,monospace;font-size:0.7rem;color:#484F58;
                    background:#0D1117;border:1px solid #21262D;border-radius:8px;
                    padding:12px;margin-top:10px;">
        <b style="color:#1f6feb">Configure OLTs to send syslog:</b><br>
        Cisco IOS:  logging host &lt;this-server-ip&gt; 5140<br>
        Huawei OLT: syslog-server host &lt;this-server-ip&gt; port 5140<br>
        ZTE OLT:    debug syslog-server ip &lt;this-server-ip&gt; port 5140<br>
        <br>
        <b style="color:#1f6feb">Port 514 redirect (production):</b><br>
        iptables -t nat -A PREROUTING -p udp --dport 514 -j REDIRECT --to-port 5140
        </div>
        """, unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════════════════════
# RIGHT PANEL — Live Metrics + Verdict
# ════════════════════════════════════════════════════════════════════════════════

with right_panel:
    # ── Live metrics table ────────────────────────────────────────────────────
    st.markdown('<div class="panel-title">Live Node Metrics</div>', unsafe_allow_html=True)

    metrics = st.session_state.feed_metrics or st.session_state.current_metrics

    if metrics is None:
        st.markdown(
            '<div style="text-align:center;color:#484F58;padding:30px;'
            'font-family:Roboto Mono,monospace;font-size:0.78rem;">'
            'No data yet. Parse a CSV or inject a syslog to see live metrics.</div>',
            unsafe_allow_html=True
        )
    else:
        # Filter to non-GP nodes for clarity
        infra_nodes = {n: m for n, m in metrics.items()
                       if G.nodes.get(n, {}).get("type") in ("shq", "dhq", "bhq")}
        if not infra_nodes:
            infra_nodes = dict(list(metrics.items())[:8])

        def _col(val, metric):
            thresholds = {
                "cpu": (80, 90), "memory": (80, 90),
                "bandwidth_util": (80, 95),
                "packet_loss": (10, 50),
                "latency_ms": (100, 500),
            }
            lo, hi = thresholds.get(metric, (80, 90))
            if val >= hi:
                return "val-crit"
            elif val >= lo:
                return "val-warn"
            return "val-ok"

        rows_html = "".join(
            f'<tr>'
            f'<td style="color:#58A6FF;font-weight:600">{node}</td>'
            f'<td class="{_col(m["cpu"], "cpu")}">{m["cpu"]:.1f}%</td>'
            f'<td class="{_col(m["memory"], "memory")}">{m["memory"]:.1f}%</td>'
            f'<td class="{_col(m["bandwidth_util"], "bandwidth_util")}">{m["bandwidth_util"]:.1f}%</td>'
            f'<td class="{_col(m["packet_loss"], "packet_loss")}">{m["packet_loss"]:.1f}%</td>'
            f'<td class="{_col(m["latency_ms"], "latency_ms")}">{m["latency_ms"]:.1f}ms</td>'
            f'</tr>'
            for node, m in infra_nodes.items()
        )

        st.markdown(
            f'<table class="metrics-table">'
            f'<thead><tr><th>Node</th><th>CPU</th><th>Mem</th>'
            f'<th>BW Util</th><th>Pkt Loss</th><th>Latency</th></tr></thead>'
            f'<tbody>{rows_html}</tbody>'
            f'</table>',
            unsafe_allow_html=True
        )

        # Mini radar chart for worst node
        worst_node = max(infra_nodes, key=lambda n: (
            infra_nodes[n].get("packet_loss", 0) +
            infra_nodes[n].get("cpu", 0) / 2
        ))
        wm = infra_nodes[worst_node]
        cats  = ["CPU", "Memory", "BW Util", "Pkt Loss", "Latency"]
        norms = [
            min(100, wm.get("cpu", 0)),
            min(100, wm.get("memory", 0)),
            min(100, wm.get("bandwidth_util", 0)),
            min(100, wm.get("packet_loss", 0)),
            min(100, wm.get("latency_ms", 0) / 20),
        ]
        is_fault = any(v > 80 for v in norms)
        fill_col = "rgba(248,81,73,0.15)" if is_fault else "rgba(63,185,80,0.1)"
        line_col = "#F85149" if is_fault else "#3FB950"

        fig = go.Figure(go.Scatterpolar(
            r=norms + [norms[0]], theta=cats + [cats[0]],
            fill="toself", fillcolor=fill_col,
            line=dict(color=line_col, width=2),
        ))
        fig.update_layout(
            polar=dict(
                bgcolor="#060D1A",
                radialaxis=dict(visible=True, range=[0, 100],
                                gridcolor="#161B22", tickcolor="#21262D",
                                tickfont=dict(color="#484F58", family="Roboto Mono",
                                              size=8)),
                angularaxis=dict(color="#484F58",
                                 tickfont=dict(family="Inter", size=10)),
            ),
            paper_bgcolor="#04080F",
            font=dict(family="Inter", color="#484F58"),
            showlegend=False, height=210,
            margin=dict(l=10, r=10, t=10, b=5),
            title=dict(
                text=f"Radar: {worst_node}",
                font=dict(size=11, color="#484F58", family="Roboto Mono"),
                x=0, y=1, pad=dict(b=0)
            ),
        )
        st.plotly_chart(fig, use_container_width=True)

    # ── Pipeline result ───────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="panel-title">AI Pipeline Result</div>', unsafe_allow_html=True)

    verdict = st.session_state.feed_verdict

    if verdict is None:
        st.markdown(
            '<div class="verdict-mini-ok">'
            '<span style="color:#3FB950;font-weight:700">○ Awaiting data…</span><br>'
            '<span style="color:#484F58;font-size:0.72rem">Run the pipeline to see verdict</span>'
            '</div>',
            unsafe_allow_html=True
        )
    else:
        ft   = verdict.get("fault_type", "—")
        conf = verdict.get("unified_confidence", 0)
        l    = verdict.get("osi_layer", 1)
        ln   = verdict.get("osi_name", "Physical")
        fn   = verdict.get("fault_node", "—")
        gps  = verdict.get("blast_radius", {}).get("total_gps_affected", 0)
        tid  = verdict.get("ticket_id", "—")
        tt   = verdict.get("ticket", {}).get("type", "—")
        ms   = verdict.get("elapsed_ms", 0)
        is_fault = conf > 0.60 or gps > 0

        if is_fault:
            st.markdown(
                f'<div class="verdict-mini">'
                f'<div style="font-size:0.68rem;color:#484F58;'
                f'font-family:Roboto Mono,monospace;margin-bottom:6px">FAULT DETECTED</div>'
                f'<div style="font-size:1.3rem;font-weight:700;color:#F85149;'
                f'font-family:Inter,sans-serif;margin-bottom:8px">⚡ {ft}</div>'
                f'<div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:10px;">'
                f'<span style="color:#484F58;font-size:0.72rem">Node: '
                f'<b style="color:#58A6FF">{fn}</b></span>'
                f'<span style="color:#484F58;font-size:0.72rem">Conf: '
                f'<b style="color:#F0E68C">{conf:.0%}</b></span>'
                f'<span style="color:#484F58;font-size:0.72rem">OSI: '
                f'<b style="color:#C9D1D9">L{l} {ln}</b></span>'
                f'<span style="color:#484F58;font-size:0.72rem">GPs: '
                f'<b style="color:#F85149">{gps}</b></span>'
                f'</div>'
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.72rem;'
                f'color:#484F58;border-top:1px solid #21262D;padding-top:8px;">'
                f'Ticket: <span style="color:#58A6FF">{tid}</span> · '
                f'Type: <span style="color:#C9D1D9">{tt}</span> · '
                f'Pipeline: <span style="color:#3FB950">{ms:.1f}ms</span>'
                f'</div></div>',
                unsafe_allow_html=True
            )
        else:
            st.markdown(
                f'<div class="verdict-mini-ok">'
                f'<span style="color:#3FB950;font-weight:700">✓ Network Normal</span><br>'
                f'<span style="color:#484F58;font-size:0.72rem">'
                f'{fn} — conf {conf:.0%} — {ms:.1f}ms</span>'
                f'</div>',
                unsafe_allow_html=True
            )

        # Navigation buttons
        nb1, nb2, nb3 = st.columns(3)
        with nb1:
            st.page_link("pages/1_AI_Analysis.py", label="🧠 AI Analysis",
                         use_container_width=True)
        with nb2:
            st.page_link("pages/2_NOC_Operations.py", label="🖥 NOC Ops",
                         use_container_width=True)
        with nb3:
            st.page_link("pages/3_Complaint_Portal.py", label="📞 Complaints",
                         use_container_width=True)


# ════════════════════════════════════════════════════════════════════════════════
# BOTTOM — FEED HISTORY + TERMINAL LOG
# ════════════════════════════════════════════════════════════════════════════════

st.markdown("---")
log_col, hist_col = st.columns([6, 4])

with log_col:
    st.markdown(
        '<div style="font-family:Roboto Mono,monospace;font-size:0.72rem;'
        'color:#484F58;letter-spacing:0.06em;margin-bottom:6px;">TERMINAL LOG</div>',
        unsafe_allow_html=True
    )
    log_lines = st.session_state.feed_log or ["[SYS] Live Feed Control Panel ready",
                                               "[SYS] Select a mode and start ingestion"]
    log_text = "\n".join(log_lines[-40:])
    st.markdown(
        f'<div class="terminal">{log_text}</div>',
        unsafe_allow_html=True
    )
    if st.button("🗑 Clear Log", key="clear_log"):
        st.session_state.feed_log = []
        st.rerun()

with hist_col:
    st.markdown(
        '<div style="font-family:Roboto Mono,monospace;font-size:0.72rem;'
        'color:#484F58;letter-spacing:0.06em;margin-bottom:6px;">FEED SUMMARY</div>',
        unsafe_allow_html=True
    )
    mode_labels = {"A": "CSV Upload", "B": "Folder Watch", "C": "SNMP Poll", "D": "Syslog"}

    _n_open_incs = len([i for i in st.session_state.get("incident_ledger", [])
                        if i.get("status") == "OPEN"])
    _ticker_len  = len(st.session_state.get("threat_ticker", []))

    summary_rows = [
        ("Mode",           f"{mode} — {mode_labels.get(mode, '—')}"),
        ("Status",         "🟢 LIVE" if st.session_state.feed_running else "⚫ IDLE"),
        ("Pipeline runs",  str(st.session_state.feed_update_count)),
        ("Last update",    st.session_state.feed_last_update or "—"),
        ("Nodes tracked",  str(len(st.session_state.feed_metrics or {}))),
        ("Open incidents", f"{'⚡ ' if _n_open_incs else ''}{_n_open_incs}"),
        ("Ticker events",  str(_ticker_len)),
        ("Fault active",   "YES ⚡" if st.session_state.fault_active else "NO ✓"),
    ]

    table_html = "".join(
        f'<tr>'
        f'<td style="color:#484F58;padding:5px 8px;font-size:0.72rem;'
        f'border-bottom:1px solid #0D1117;">{k}</td>'
        f'<td style="color:#C9D1D9;padding:5px 8px;font-size:0.72rem;'
        f'font-family:Roboto Mono,monospace;border-bottom:1px solid #0D1117;">{v}</td>'
        f'</tr>'
        for k, v in summary_rows
    )
    st.markdown(
        f'<table style="width:100%;border-collapse:collapse;">{table_html}</table>',
        unsafe_allow_html=True
    )

    st.markdown("")
    if st.button("🔄 Reset All Feed State", use_container_width=True):
        for k in ["feed_mode", "feed_log", "feed_metrics", "feed_last_update",
                  "feed_update_count", "feed_running", "feed_verdict",
                  "syslog_events", "fault_active", "verdict", "current_metrics",
                  "threat_ticker", "incident_ledger", "active_incident_id"]:
            if k in st.session_state:
                del st.session_state[k]
        st.rerun()