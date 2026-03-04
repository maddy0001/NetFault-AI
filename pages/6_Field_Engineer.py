"""
pages/6_Field_Engineer.py

Field Engineer Mobile Dashboard — NetFaultAI Phase 2
=====================================================
Mobile-optimised, high-contrast UI for field technicians.

Shows only Layer 1 / physical dispatch tickets from the incident ledger.
Each ticket card shows:
    - Fault ID + priority badge
    - Exact GPS coordinates + Google Maps link (large, tap-friendly)
    - D-Link DIR-615 Hardware Digital Twin LED widget
      (POWER=solid green, WLAN=solid green, WAN/ISP=flashing red)
    - Hardware device info (OLT/ONT model, tools required)
    - Syslog evidence snippet
    - Mark as On-Site / Resolved buttons

Styling: maximum contrast, large Inter font, #060A14 → #030508 background,
         #f85149 alarm red, fully mobile-responsive layout.
"""

import streamlit as st
from datetime import datetime
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Page config — narrow for mobile ──────────────────────────────────────────
st.set_page_config(
    page_title = "Field Engineer — NetFaultAI",
    page_icon  = "🔧",
    layout     = "wide",
    initial_sidebar_state = "collapsed",
)

# ── High-contrast mobile CSS ──────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=Roboto+Mono:wght@400;500;600;700&display=swap');

html, body, [class*="css"], [data-testid="stAppViewContainer"],
[data-testid="stMain"], .main, .block-container,
p, span, label, div, li, td, th, a {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    
    color: #EAEFF5 !important;
}
[data-testid="stAppViewContainer"], [data-testid="stMain"],
.main, .block-container { background: #030508 !important; }

/* ── Mobile: reduce side padding ── */
.block-container { padding: 1rem 1rem 2rem !important; max-width: 900px !important; }

h1, h2, h3, h4 {
    font-family: 'Inter', sans-serif !important;
    font-weight: 800 !important; color: #EAEFF5 !important;
    letter-spacing: -0.03em !important;
}
code, pre, .mono {
    font-family: 'Roboto Mono', monospace !important;
}
[data-testid="stSidebar"] { background: #0D1117 !important; }
[data-testid="stSidebar"] * { color: #8B949E !important; }

/* ── Dispatch ticket card ── */
.dispatch-card {
    background: #0A0D14;
    border: 2px solid #21262D;
    border-radius: 16px;
    padding: 20px 22px;
    margin-bottom: 20px;
    position: relative;
    overflow: hidden;
}
.dispatch-card.critical { border-color: #f85149; }
.dispatch-card.high     { border-color: #f97316; }

/* ── Ticket header ── */
.ticket-header {
    display: flex; align-items: flex-start;
    justify-content: space-between; margin-bottom: 16px;
}
.ticket-id {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.8rem; color: #484F58;
    letter-spacing: 0.06em; text-transform: uppercase;
}
.ticket-node {
    font-family: 'Inter', sans-serif;
    font-size: 1.5rem; font-weight: 800;
    color: #EAEFF5; letter-spacing: -0.04em;
    line-height: 1.2;
}
.ticket-hw {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.78rem; color: #58A6FF; margin-top: 2px;
}
.priority-badge {
    font-family: 'Inter', sans-serif;
    font-size: 0.75rem; font-weight: 800;
    padding: 6px 14px; border-radius: 8px;
    text-transform: uppercase; letter-spacing: 0.06em;
    flex-shrink: 0;
}
.priority-badge.critical {
    background: rgba(248,81,73,0.2);
    color: #f85149; border: 2px solid #f85149;
}
.priority-badge.high {
    background: rgba(249,115,22,0.2);
    color: #f97316; border: 2px solid #f97316;
}

/* ── GPS block ── */
.gps-block {
    background: #060A14;
    border: 1px solid #21262D;
    border-radius: 10px; padding: 14px 16px;
    margin: 14px 0;
    font-family: 'Roboto Mono', monospace;
}
.gps-label {
    font-size: 0.68rem; color: #484F58;
    text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 4px;
    font-family: 'Inter', sans-serif;
}
.gps-value {
    font-size: 1.35rem; font-weight: 700; color: #3fb950;
    letter-spacing: 0.02em; line-height: 1.3;
}
.maps-link {
    display: inline-block;
    background: #1f6feb; color: #ffffff !important;
    font-family: 'Inter', sans-serif;
    font-size: 0.85rem; font-weight: 600;
    padding: 10px 20px; border-radius: 8px;
    text-decoration: none; margin-top: 10px;
    letter-spacing: 0.02em;
}
.maps-link:hover { background: #388bfd !important; }

/* ═══════════════════════════════════════════════
   D-LINK DIR-615 HARDWARE DIGITAL TWIN
   ═══════════════════════════════════════════════ */
.router-twin {
    background: linear-gradient(180deg, #1a1d22 0%, #111318 100%);
    border: 2px solid #2a2d34;
    border-radius: 14px;
    padding: 18px 20px 14px;
    margin: 14px 0;
    font-family: 'Inter', sans-serif;
    box-shadow: 0 4px 24px rgba(0,0,0,0.6), inset 0 1px 0 rgba(255,255,255,0.05);
    position: relative;
    overflow: hidden;
}
.router-twin::before {
    content: '';
    position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #21262D 0%, #30363D 50%, #21262D 100%);
}
.router-brand {
    font-family: 'Inter', sans-serif;
    font-size: 0.68rem; font-weight: 700;
    color: #484F58; letter-spacing: 0.12em; text-transform: uppercase;
    margin-bottom: 4px;
}
.router-model {
    font-family: 'Roboto Mono', monospace;
    font-size: 1.1rem; font-weight: 600; color: #8B949E;
    margin-bottom: 14px;
}

/* LED container */
.led-strip {
    display: flex; gap: 20px; align-items: center;
    background: #0a0c11;
    border-radius: 8px; padding: 12px 16px;
    border: 1px solid #1a1d24;
}
.led-item {
    display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.led-dot {
    width: 12px; height: 12px; border-radius: 50%;
    position: relative;
}
/* Solid green — POWER */
.led-power {
    background: #22c55e;
    box-shadow: 0 0 6px #22c55e, 0 0 12px rgba(34,197,94,0.5);
}
/* Solid green — WLAN */
.led-wlan {
    background: #22c55e;
    box-shadow: 0 0 6px #22c55e, 0 0 12px rgba(34,197,94,0.5);
}
/* Flashing red — WAN/ISP (fault) */
.led-wan-fault {
    background: #f85149;
    box-shadow: 0 0 8px #f85149, 0 0 16px rgba(248,81,73,0.6);
    animation: led-blink 0.8s ease-in-out infinite;
}
/* Solid green — WAN/ISP (normal, used when no fault) */
.led-wan-ok {
    background: #22c55e;
    box-shadow: 0 0 6px #22c55e, 0 0 12px rgba(34,197,94,0.5);
}
@keyframes led-blink {
    0%,100% { opacity: 1; box-shadow: 0 0 8px #f85149, 0 0 16px rgba(248,81,73,0.6); }
    50%     { opacity: 0.15; box-shadow: none; }
}
.led-label {
    font-family: 'Inter', sans-serif;
    font-size: 0.62rem; color: #484F58;
    text-transform: uppercase; letter-spacing: 0.08em;
    text-align: center;
}
.led-status {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.65rem;
    text-align: center;
}
.led-status.ok     { color: #22c55e; }
.led-status.fault  { color: #f85149; }
.led-status.blink  { color: #f85149; animation: led-blink 0.8s ease-in-out infinite; }

/* Router antenna (decorative) */
.router-body {
    display: flex; align-items: flex-start; gap: 16px; margin-bottom: 12px;
}
.router-antenna {
    display: flex; gap: 10px; justify-content: flex-end; margin-bottom: 8px;
}
.antenna {
    width: 3px; height: 28px;
    background: linear-gradient(180deg, #484F58 0%, #30363D 100%);
    border-radius: 2px;
    position: relative;
}
.antenna::after {
    content: ''; position: absolute;
    top: -4px; left: -3px;
    width: 9px; height: 9px; border-radius: 50%;
    background: #30363D;
}
.router-vent {
    flex: 1;
    display: flex; gap: 2px; justify-content: center;
    padding-top: 4px;
}
.vent-line {
    width: 2px; height: 20px;
    background: #1a1d24; border-radius: 1px;
}

/* ── Fault type + OSI badge in twin ── */
.twin-fault-badge {
    display: inline-block;
    background: rgba(248,81,73,0.12);
    border: 1px solid rgba(248,81,73,0.3);
    border-radius: 4px; padding: 3px 10px;
    font-family: 'Roboto Mono', monospace; font-size: 0.7rem;
    color: #f85149; margin-top: 8px;
}

/* ── Tools list ── */
.tools-list {
    background: #060A14; border: 1px solid #21262D;
    border-radius: 8px; padding: 12px 14px; margin: 10px 0;
}
.tool-item {
    font-family: 'Roboto Mono', monospace; font-size: 0.8rem;
    color: #8B949E; padding: 4px 0;
    border-bottom: 1px solid #21262D;
}
.tool-item:last-child { border-bottom: none; }
.tool-item::before { content: '✓  '; color: #3fb950; }

/* ── Syslog evidence box ── */
.syslog-mini {
    background: #020408; color: #6b7280;
    font-family: 'Roboto Mono', monospace; font-size: 0.72rem;
    padding: 10px 12px; border-radius: 8px;
    border: 1px solid #0D1117; max-height: 100px;
    overflow-y: auto; white-space: pre-wrap; line-height: 1.6;
    margin-top: 10px;
}

/* ── Action buttons ── */
.stButton > button {
    font-family: 'Inter', sans-serif !important;
    font-weight: 700 !important; font-size: 0.92rem !important;
    border-radius: 10px !important; padding: 10px !important;
    border: 2px solid #30363D !important;
    background: #0D1117 !important; color: #EAEFF5 !important;
    transition: all 0.15s !important;
}
.stButton > button:hover {
    border-color: #1f6feb !important;
    background: rgba(31,111,235,0.15) !important;
}

/* ── No dispatch state ── */
.no-dispatch {
    background: #0A0D14; border: 2px solid #21262D;
    border-radius: 16px; padding: 40px 28px; text-align: center;
    margin-top: 20px;
}

::-webkit-scrollbar { width: 3px; }
::-webkit-scrollbar-track { background: #030508; }
::-webkit-scrollbar-thumb { background: #21262D; border-radius: 2px; }
#MainMenu {visibility:hidden;} footer {visibility:hidden;} header {visibility:hidden;}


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


# ── Session guard ─────────────────────────────────────────────────────────────
if "incident_ledger" not in st.session_state:
    st.session_state.incident_ledger = []
if "G" not in st.session_state:
    st.session_state.G = None


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def hw_label(node_name: str) -> str:
    if node_name.startswith("GP-"):
        return f"ONT + GP Ring 10G Switch — {node_name.replace('GP-','').replace('_',' ')}"
    if node_name.startswith("BHQ-"):
        return f"OLT (GPON Chassis) — {node_name.replace('BHQ-','')} Exchange"
    if node_name.startswith("DHQ-"):
        return f"Aggregation Router — {node_name.replace('DHQ-','')} DHQ"
    if node_name.startswith("SHQ-"):
        return "S-NOC Core Router — State HQ Puducherry"
    return node_name


def _is_field_dispatch(inc: dict) -> bool:
    """Return True if this incident needs a physical field engineer."""
    ticket  = inc.get("ticket", {})
    osi_l   = inc.get("osi_layer", 7)
    t_type  = ticket.get("type","")
    # Layer 1 (Physical) or explicit field_dispatch ticket
    return (t_type == "field_dispatch" or osi_l == 1)


def _get_gps(inc: dict) -> tuple:
    """Return (lat, lon) for the fault node, or (None, None)."""
    G  = st.session_state.get("G")
    fn = inc.get("fault_node","")
    if G and fn in G.nodes():
        lat = G.nodes[fn].get("latitude")
        lon = G.nodes[fn].get("longitude")
        if lat and lon:
            return lat, lon
    # Fallback from ticket
    ticket = inc.get("ticket",{})
    coords = ticket.get("gps_coordinates","")
    if coords and "," in str(coords):
        try:
            parts = str(coords).split(",")
            return float(parts[0].strip()), float(parts[1].strip())
        except Exception:
            pass
    return None, None


def _dlink_digital_twin(wan_fault: bool, fault_type: str, osi_layer: int) -> str:
    """
    Return HTML for the D-Link DIR-615 Hardware Digital Twin widget.

    LED states:
        POWER  — always solid green (device powered)
        WLAN   — always solid green (wireless active at customer premises)
        WAN/ISP— flashing red when wan_fault=True, solid green otherwise

    wan_fault is True for Layer 1 physical faults (fiber cut, power failure,
    rogue ONT) where the WAN uplink from the customer CPE to the OLT is down.
    """
    wan_class  = "led-wan-fault" if wan_fault else "led-wan-ok"
    wan_status = "FAULT" if wan_fault else "LINK UP"
    wan_status_class = "fault blink" if wan_fault else "ok"
    wan_pppoe  = "PPPoE — NO CARRIER" if wan_fault else "PPPoE — CONNECTED"
    vent_lines = '<div class="vent-line"></div>' * 8

    fault_badge = (
        f'<div class="twin-fault-badge">⚡ {fault_type} — L{osi_layer} Physical</div>'
        if wan_fault else ""
    )

    # Build as string concatenation — no leading indentation so Markdown does NOT
    # treat it as a <pre><code> block (4+ spaces on the first line triggers that bug).
    return (
        '<div class="router-twin">'
        '<div class="router-brand">D-Link</div>'
        '<div class="router-model">DIR-615 Wireless N Router (CPE)</div>'
        '<div class="router-antenna">'
        '<div class="antenna"></div>'
        '<div class="antenna"></div>'
        '</div>'
        '<div class="led-strip">'
        '<div class="led-item">'
        '<div class="led-dot led-power"></div>'
        '<div class="led-label">POWER</div>'
        '<div class="led-status ok">ON</div>'
        '</div>'
        '<div class="led-item">'
        '<div class="led-dot led-wlan"></div>'
        '<div class="led-label">WLAN</div>'
        '<div class="led-status ok">ACTIVE</div>'
        '</div>'
        '<div class="led-item">'
        f'<div class="led-dot {wan_class}"></div>'
        '<div class="led-label">WAN/ISP</div>'
        f'<div class="led-status {wan_status_class}">{wan_status}</div>'
        '</div>'
        f'<div class="router-vent" style="margin-left:auto;">{vent_lines}</div>'
        '</div>'
        f'{fault_badge}'
        '<div style="font-family:Roboto Mono,monospace;font-size:0.68rem;'
        'color:#484F58;margin-top:10px;line-height:1.8;">'
        '<b style="color:#8B949E">Model:</b> DIR-615 Rev H &nbsp;'
        '<b style="color:#8B949E">FW:</b> 20.07 &nbsp;'
        '<b style="color:#8B949E">Standard:</b> IEEE 802.11n &nbsp;'
        f'<b style="color:#8B949E">WAN:</b> {wan_pppoe}'
        '</div>'
        '</div>'
    )


# ═══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ═══════════════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.markdown("## 🔧 Field HQ")
    st.markdown("---")
    st.caption("NetFaultAI v3.0")
    st.caption("Phase 2 — Field Engineer")
    st.markdown("---")
    if st.button("🔄 Refresh", use_container_width=True):
        st.rerun()
    if st.button("↩ Back to NOC", use_container_width=True):
        st.switch_page("pages/2_NOC_Operations.py")
    if st.button("📊 SLA Dashboard", use_container_width=True):
        st.switch_page("pages/5_Executive_SLA.py")


# ═══════════════════════════════════════════════════════════════════════════════
# PAGE HEADER
# ═══════════════════════════════════════════════════════════════════════════════

now_str = datetime.now().strftime("%H:%M:%S")
st.markdown(
    f'<h2 style="font-family:Inter,sans-serif;font-size:1.8rem;font-weight:900;'
    f'color:#EAEFF5;margin-bottom:4px;">🔧 Field Dispatch</h2>'
    f'<p style="font-family:Roboto Mono,monospace;font-size:0.8rem;color:#484F58;'
    f'margin-bottom:16px;">TANFINET BharatNet — Physical Layer Dispatch Tickets &nbsp;|&nbsp; {now_str}</p>',
    unsafe_allow_html=True
)


# ═══════════════════════════════════════════════════════════════════════════════
# FILTER — FIELD DISPATCH ONLY
# ═══════════════════════════════════════════════════════════════════════════════

all_open = [i for i in st.session_state.incident_ledger if i.get("status") == "OPEN"]
dispatch  = [i for i in all_open if _is_field_dispatch(i)]
noc_only  = [i for i in all_open if not _is_field_dispatch(i)]


# ── Summary metrics ───────────────────────────────────────────────────────────
mc1, mc2, mc3 = st.columns(3)
mc1.metric("Field Dispatch Tickets", len(dispatch))
mc2.metric("NOC Remote Only",        len(noc_only))
mc3.metric("Total Active",           len(all_open))

st.markdown("---")


# ═══════════════════════════════════════════════════════════════════════════════
# DISPATCH TICKET CARDS
# ═══════════════════════════════════════════════════════════════════════════════

if not dispatch:
    st.markdown(
        '<div class="no-dispatch">'
        '<div style="font-size:2.5rem;margin-bottom:14px;">✅</div>'
        '<div style="font-size:1.3rem;font-weight:700;color:#3fb950;">'
        'No Physical Dispatch Required</div>'
        '<div style="color:#484F58;font-size:0.9rem;margin-top:8px;">'
        'All active incidents are remote NOC faults (L2/L3/L4+).<br>'
        'No field engineer deployment needed at this time.</div>'
        '</div>',
        unsafe_allow_html=True
    )
    if noc_only:
        st.markdown("")
        st.info(f"ℹ️  {len(noc_only)} NOC-remote incident(s) active — see NOC Operations page.")
else:
    # Sort: CRITICAL first
    dispatch_sorted = sorted(dispatch,
                             key=lambda i: (0 if i.get("ticket",{}).get("priority")=="CRITICAL" else 1))

    for inc in dispatch_sorted:
        iid      = inc.get("incident_id","?")
        fn       = inc.get("fault_node","?")
        ft       = inc.get("fault_type","?")
        osi_l    = inc.get("osi_layer", 1)
        conf     = inc.get("unified_confidence", 0)
        ticket   = inc.get("ticket", {})
        prio     = ticket.get("priority","HIGH").lower()
        syslog   = inc.get("syslog_input","")
        gps_off  = inc.get("blast_radius",{}).get("total_gps_affected",0)
        created  = inc.get("created_at","")

        # GPS
        lat, lon = _get_gps(inc)
        gps_str  = f"{lat:.6f}°N, {lon:.6f}°E" if (lat and lon) else "GPS unavailable"
        maps_url = f"https://maps.google.com/?q={lat},{lon}" if (lat and lon) else "#"

        # Hardware
        hw_str    = hw_label(fn)
        tools     = ticket.get("tools_required", [
            "OTDR (Optical TDR)", "SFP Spare Module", "Visual Fault Locator",
            "Fusion Splicer", "Optical Power Meter", "Safety PPE",
        ])

        # WAN fault if L1
        wan_fault = (osi_l == 1)

        # Elapsed time
        ts = inc.get("created_ts")
        if ts is None:
            try:
                ts = datetime.fromisoformat(inc.get("created_at",""))
            except Exception:
                ts = None
        elapsed = ""
        if ts:
            delta = (datetime.now() - ts).total_seconds()
            h, rem = divmod(int(delta), 3600)
            m, s   = divmod(rem, 60)
            elapsed = f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"

        # Card severity class
        card_cls = "critical" if prio == "critical" else "high"

        st.markdown(f'<div class="dispatch-card {card_cls}">', unsafe_allow_html=True)

        # Header row
        st.markdown(
            f'<div class="ticket-header">'
            f'  <div>'
            f'    <div class="ticket-id">#{iid} &nbsp;|&nbsp; {created[:19] if created else ""}'
            f'    {f" &nbsp;|&nbsp; ⏱ {elapsed}" if elapsed else ""}</div>'
            f'    <div class="ticket-node">{fn}</div>'
            f'    <div class="ticket-hw">{hw_str}</div>'
            f'  </div>'
            f'  <div class="priority-badge {card_cls}">{prio.upper()}</div>'
            f'</div>',
            unsafe_allow_html=True
        )

        # Two-column layout inside card
        left_c, right_c = st.columns([1, 1])

        with left_c:
            # GPS block
            st.markdown(
                f'<div class="gps-block">'
                f'  <div class="gps-label">📍 GPS Coordinates — Fault Location</div>'
                f'  <div class="gps-value">{gps_str}</div>'
                f'  <a class="maps-link" href="{maps_url}" target="_blank">'
                f'  🗺 Open in Google Maps</a>'
                f'</div>',
                unsafe_allow_html=True
            )

            # Fault summary
            st.markdown(
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.78rem;'
                f'color:#8B949E;line-height:1.9;margin-top:6px;">'
                f'<b style="color:#484F58">Fault Type:</b> '
                f'<span style="color:#f85149">{ft}</span><br>'
                f'<b style="color:#484F58">OSI Layer:</b> L{osi_l} Physical<br>'
                f'<b style="color:#484F58">Confidence:</b> {conf:.0%}<br>'
                f'<b style="color:#484F58">GPs Offline:</b> {gps_off} ONT endpoints<br>'
                f'<b style="color:#484F58">Assignment:</b> {ticket.get("assignment","Field Engineer Team")}'
                f'</div>',
                unsafe_allow_html=True
            )

            # Syslog evidence
            if syslog:
                st.markdown(
                    f'<div style="font-family:Inter,sans-serif;font-size:0.72rem;'
                    f'color:#484F58;margin-top:10px;margin-bottom:3px;'
                    f'text-transform:uppercase;letter-spacing:0.07em;">Syslog Evidence</div>'
                    f'<div class="syslog-mini">{syslog[:300]}</div>',
                    unsafe_allow_html=True
                )

        with right_c:
            # D-Link Digital Twin
            st.markdown(
                '<div style="font-family:Inter,sans-serif;font-size:0.72rem;'
                'color:#484F58;text-transform:uppercase;letter-spacing:0.07em;'
                'margin-bottom:4px;">Customer CPE — Hardware Digital Twin</div>',
                unsafe_allow_html=True
            )
            st.markdown(
                _dlink_digital_twin(wan_fault=wan_fault, fault_type=ft, osi_layer=osi_l),
                unsafe_allow_html=True
            )

            # Tools required
            if tools:
                tools_html = "".join(f'<div class="tool-item">{t}</div>' for t in tools)
                st.markdown(
                    f'<div style="font-family:Inter,sans-serif;font-size:0.72rem;'
                    f'color:#484F58;text-transform:uppercase;letter-spacing:0.07em;'
                    f'margin:10px 0 4px;">Tools Required</div>'
                    f'<div class="tools-list">{tools_html}</div>',
                    unsafe_allow_html=True
                )

        # Action required
        action = ticket.get("action_required","")
        if action:
            st.markdown(
                f'<div style="background:#060A14;border:1px solid #21262D;'
                f'border-left:3px solid #f85149;border-radius:8px;padding:12px 14px;'
                f'margin-top:10px;font-family:Inter,sans-serif;font-size:0.83rem;'
                f'color:#8B949E;line-height:1.7;">'
                f'<b style="color:#f85149;font-size:0.72rem;text-transform:uppercase;'
                f'letter-spacing:0.07em;">⚡ Action Required</b><br>{action}'
                f'</div>',
                unsafe_allow_html=True
            )

        st.markdown('</div>', unsafe_allow_html=True)  # close dispatch-card

        # Action buttons
        btn1, btn2, btn3 = st.columns(3)
        with btn1:
            if st.button(f"📍 On-Site #{iid}", key=f"onsite_{iid}", use_container_width=True):
                st.success(f"✓ Technician marked on-site for #{iid}")
        with btn2:
            if st.button(f"✅ Resolved #{iid}", key=f"res_{iid}", use_container_width=True):
                for item in st.session_state.incident_ledger:
                    if item.get("incident_id") == iid:
                        item["status"] = "RESOLVED"
                        break
                remaining = [i for i in st.session_state.incident_ledger
                             if i.get("status") == "OPEN"]
                st.session_state.verdict      = remaining[-1] if remaining else None
                st.session_state.fault_active = bool(remaining)
                st.rerun()
        with btn3:
            if st.button(f"📋 Export #{iid}", key=f"exp_{iid}", use_container_width=True):
                import json as _json
                st.download_button(
                    "⬇ Download Ticket JSON",
                    data=_json.dumps(ticket, indent=2, default=str),
                    file_name=f"dispatch_{iid}.json",
                    mime="application/json",
                    use_container_width=True,
                    key=f"dl_{iid}",
                )

        st.markdown("---")


# ═══════════════════════════════════════════════════════════════════════════════
# NOC-REMOTE INCIDENTS (non-physical, summary only)
# ═══════════════════════════════════════════════════════════════════════════════

if noc_only:
    with st.expander(f"🖥 NOC Remote Incidents ({len(noc_only)}) — No Field Dispatch Needed"):
        for inc in noc_only:
            iid = inc.get("incident_id","?")
            fn  = inc.get("fault_node","?")
            ft  = inc.get("fault_type","?")
            l   = inc.get("osi_layer","?")
            st.markdown(
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.75rem;'
                f'color:#8B949E;padding:4px 0;border-bottom:1px solid #21262D;">'
                f'<span style="color:#58A6FF">#{iid}</span> '
                f'{fn} — {ft} — L{l} — NOC remote resolution'
                f'</div>',
                unsafe_allow_html=True
            )