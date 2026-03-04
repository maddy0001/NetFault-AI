"""
pages/5_Executive_SLA.py

Executive SLA Dashboard — NetFaultAI Phase 2
=============================================
Business-facing dashboard for CXO / management consumption.

Features:
    - Reads incident_ledger from session state
    - Computes elapsed time per OPEN incident (live on each render)
    - SLA penalty formula: affected_customers × rate_per_minute × elapsed_minutes
    - Default rate: ₹2 / customer / minute (configurable via sidebar slider)
    - Per-incident penalty cards with animated urgency indicator
    - Summary bar: Total Financial Exposure across all open incidents
    - Plotly bar chart: penalty per incident
    - Incident age timeline chart
    - "Mark Resolved" buttons that close individual incidents in the ledger

Styling: Inter / Roboto Mono, #060A14 palette — matches enterprise design system
"""

import streamlit as st
import plotly.graph_objects as go
from datetime import datetime
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title = "Executive SLA — NetFaultAI",
    page_icon  = "📊",
    layout     = "wide",
    initial_sidebar_state = "collapsed",
)

# ── Enterprise CSS ────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Roboto+Mono:wght@300;400;500;600&display=swap');

html, body, [class*="css"], [data-testid="stAppViewContainer"],
[data-testid="stMain"], .main, .block-container,
p, span, label, div, li, td, th, a {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    
    color: #D1D9E6 !important;
}
[data-testid="stAppViewContainer"], [data-testid="stMain"],
.main, .block-container { background: #060A14 !important; }

h1, h2, h3, h4, h5, h6 {
    font-family: 'Inter', sans-serif !important;
    font-weight: 700 !important; color: #D1D9E6 !important;
    letter-spacing: -0.025em !important;
}
code, pre, kbd, .mono {
    font-family: 'Roboto Mono', monospace !important;
}
[data-testid="stSidebar"] {
    background: #0D1117 !important;
    border-right: 1px solid #21262D !important;
}
[data-testid="stSidebar"] * { color: #8B949E !important; }

/* ── Metric card override ── */
[data-testid="metric-container"] {
    background: #0D1117 !important;
    border: 1px solid #21262D !important;
    border-radius: 10px !important; padding: 14px 16px !important;
}
[data-testid="metric-container"] [data-testid="stMetricValue"] {
    font-family: 'Roboto Mono', monospace !important;
    font-size: 1.4rem !important; font-weight: 700 !important;
}

/* ── Penalty card ── */
.penalty-card {
    background: #0D1117;
    border: 1px solid #21262D;
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 14px;
    font-family: 'Inter', sans-serif;
    position: relative;
    overflow: hidden;
}
.penalty-card::before {
    content: '';
    position: absolute; top: 0; left: 0;
    width: 4px; height: 100%;
    border-radius: 12px 0 0 12px;
}
.penalty-card.critical::before { background: #f85149; }
.penalty-card.major::before    { background: #f97316; }
.penalty-card.minor::before    { background: #d29922; }

.penalty-amount {
    font-family: 'Roboto Mono', monospace;
    font-size: 2.2rem;
    font-weight: 700;
    letter-spacing: -0.03em;
}
.penalty-amount.critical { color: #f85149; }
.penalty-amount.major    { color: #f97316; }
.penalty-amount.minor    { color: #d29922; }

.inc-meta {
    font-family: 'Roboto Mono', monospace;
    font-size: 0.72rem;
    color: #484F58;
    line-height: 1.9;
}
.inc-meta b { color: #8B949E; }

/* ── Badge system ── */
.badge-critical {
    background: rgba(248,81,73,0.15) !important; color: #f85149 !important;
    border: 1px solid rgba(248,81,73,0.4) !important;
    padding: 3px 10px !important; border-radius: 4px !important;
    font-size: 0.72rem !important; font-weight: 600 !important;
    font-family: 'Inter', sans-serif !important; text-transform: uppercase !important;
}
.badge-ok {
    background: rgba(63,185,80,0.15) !important; color: #3fb950 !important;
    border: 1px solid rgba(63,185,80,0.4) !important;
    padding: 3px 10px !important; border-radius: 4px !important;
    font-size: 0.72rem !important; font-weight: 600 !important;
    font-family: 'Inter', sans-serif !important; text-transform: uppercase !important;
}

/* ── Urgency pulse ── */
@keyframes urgency-pulse {
    0%,100% { opacity: 1; }
    50%     { opacity: 0.4; }
}
.urgency-dot {
    display: inline-block;
    width: 8px; height: 8px;
    border-radius: 50%;
    background: #f85149;
    margin-right: 6px;
    animation: urgency-pulse 1.0s ease-in-out infinite;
}

/* ── Summary bar ── */
.summary-bar {
    background: linear-gradient(135deg, #0D1117 0%, #161B22 100%);
    border: 1px solid #30363D;
    border-radius: 12px;
    padding: 20px 28px;
    margin-bottom: 20px;
    display: flex; align-items: center; gap: 40px; flex-wrap: wrap;
}
.summary-kpi {
    text-align: center;
}
.summary-kpi .kpi-val {
    font-family: 'Roboto Mono', monospace;
    font-size: 2rem; font-weight: 700; color: #f85149;
    letter-spacing: -0.03em;
    display: block;
}
.summary-kpi .kpi-label {
    font-family: 'Inter', sans-serif;
    font-size: 0.7rem; color: #484F58;
    text-transform: uppercase; letter-spacing: 0.07em;
    display: block; margin-top: 2px;
}

/* ── Progress bar ── */
.sla-progress {
    height: 6px; border-radius: 3px;
    background: #21262D; margin: 6px 0 12px;
    overflow: hidden;
}
.sla-progress-fill {
    height: 100%; border-radius: 3px;
    transition: width 0.3s ease;
}

/* ── Buttons ── */
.stButton > button {
    font-family: 'Inter', sans-serif !important;
    font-weight: 500 !important; font-size: 0.8rem !important;
    border-radius: 6px !important; border: 1px solid #30363D !important;
    background: #161B22 !important; color: #D1D9E6 !important;
}
.stButton > button:hover {
    border-color: #1f6feb !important;
    background: rgba(31,111,235,0.1) !important;
}

::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: #060A14; }
::-webkit-scrollbar-thumb { background: #30363D; border-radius: 2px; }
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


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _elapsed_seconds(inc: dict) -> float:
    """Return elapsed seconds since incident was created."""
    ts = inc.get("created_ts")
    if ts is None:
        try:
            ts = datetime.fromisoformat(inc.get("created_at", ""))
        except Exception:
            return 0.0
    return max(0.0, (datetime.now() - ts).total_seconds())


def _customers_for_incident(inc: dict) -> int:
    """
    Estimate affected customer count from blast radius data.
    Uses ranked_remediation sum if available, else total_gps * avg assumption.
    """
    br      = inc.get("blast_radius", {})
    ranked  = br.get("ranked_remediation", [])
    if ranked:
        return sum(r.get("customers_affected", 0) for r in ranked)
    # Fallback: each GP assumed to serve ~50 customers
    return br.get("total_gps_affected", 0) * 50


def _penalty(inc: dict, rate_per_min: float) -> float:
    """₹ penalty = customers × rate × elapsed_minutes"""
    elapsed_min = _elapsed_seconds(inc) / 60.0
    customers   = _customers_for_incident(inc)
    return customers * rate_per_min * elapsed_min


def _severity_class(penalty_amount: float) -> str:
    if penalty_amount > 500_000: return "critical"
    if penalty_amount > 100_000: return "major"
    return "minor"


def _format_inr(amount: float) -> str:
    """Format float as Indian Rupee string with lakh/crore shorthand."""
    if amount >= 1_00_00_000:
        return f"₹{amount/1_00_00_000:.2f} Cr"
    if amount >= 1_00_000:
        return f"₹{amount/1_00_000:.2f} L"
    return f"₹{amount:,.0f}"


def _fmt_elapsed(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h > 0: return f"{h}h {m:02d}m {s:02d}s"
    return f"{m}m {s:02d}s"


# ── SLA thresholds (minutes) ──────────────────────────────────────────────────
_SLA_THRESHOLDS = {
    "shq": 30,   "dhq": 60,   "bhq": 90,   "gp": 120,
}

def _sla_threshold(inc: dict) -> int:
    """Return SLA restoration time (minutes) based on fault node type."""
    fn   = inc.get("fault_node","")
    G    = st.session_state.get("G")
    if G and fn in G.nodes():
        ntype = G.nodes[fn].get("type","gp")
        return _SLA_THRESHOLDS.get(ntype, 120)
    return 120


# ═══════════════════════════════════════════════════════════════════════════════
# SIDEBAR — RATE CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.markdown("## 📊 SLA Config")
    st.markdown("---")
    rate = st.slider(
        "Penalty Rate (₹ / customer / min)",
        min_value=0.5, max_value=20.0, value=2.0, step=0.5,
        help="Industry standard TRAI SLA penalty rate per affected subscriber per minute of downtime"
    )
    st.markdown("---")
    st.caption("SLA Restoration Targets:")
    st.caption("SHQ (Core): 30 min")
    st.caption("DHQ (Agg): 60 min")
    st.caption("BHQ (OLT): 90 min")
    st.caption("GP (ONT): 120 min")
    st.markdown("---")
    if st.button("🔄 Refresh", use_container_width=True):
        st.rerun()
    if st.button("↩ Back to NOC", use_container_width=True):
        st.switch_page("pages/2_NOC_Operations.py")


# ═══════════════════════════════════════════════════════════════════════════════
# PAGE HEADER
# ═══════════════════════════════════════════════════════════════════════════════

now_str = datetime.now().strftime("%d %b %Y  %H:%M:%S")

st.markdown(
    '<div style="border-bottom:1px solid #21262D;padding-bottom:14px;margin-bottom:20px;">'
    '<h2 style="margin:0;font-family:Inter,sans-serif;color:#D1D9E6;">📊 Executive SLA Dashboard</h2>'
    f'<p style="margin:4px 0 0;color:#484F58;font-family:Inter,sans-serif;font-size:0.85rem;">'
    f'TANFINET BharatNet Puducherry — Financial Impact &amp; SLA Breach Tracker &nbsp;|&nbsp; '
    f'<span style="font-family:Roboto Mono,monospace;color:#3fb950;">{now_str}</span></p>'
    '</div>',
    unsafe_allow_html=True
)


# ═══════════════════════════════════════════════════════════════════════════════
# COMPUTE PENALTIES
# ═══════════════════════════════════════════════════════════════════════════════

open_incidents = [i for i in st.session_state.incident_ledger
                  if i.get("status") == "OPEN"]
resolved       = [i for i in st.session_state.incident_ledger
                  if i.get("status") == "RESOLVED"]

# Pre-compute per-incident data
inc_data = []
for inc in open_incidents:
    elapsed_s   = _elapsed_seconds(inc)
    elapsed_m   = elapsed_s / 60.0
    customers   = _customers_for_incident(inc)
    pen         = _penalty(inc, rate)
    sla_thresh  = _sla_threshold(inc)
    sla_pct     = min(100.0, (elapsed_m / sla_thresh) * 100)
    sla_breached = elapsed_m > sla_thresh
    sev_cls     = _severity_class(pen)

    inc_data.append({
        "inc":          inc,
        "elapsed_s":    elapsed_s,
        "elapsed_m":    elapsed_m,
        "customers":    customers,
        "penalty":      pen,
        "sla_thresh":   sla_thresh,
        "sla_pct":      sla_pct,
        "sla_breached": sla_breached,
        "sev_cls":      sev_cls,
    })

total_penalty  = sum(d["penalty"] for d in inc_data)
total_customers= sum(d["customers"] for d in inc_data)
total_gps      = sum(d["inc"].get("blast_radius",{}).get("total_gps_affected",0) for d in inc_data)
breached_count = sum(1 for d in inc_data if d["sla_breached"])


# ═══════════════════════════════════════════════════════════════════════════════
# SUMMARY BAR
# ═══════════════════════════════════════════════════════════════════════════════

if not open_incidents:
    st.markdown(
        '<div style="background:#0D1117;border:1px solid #21262D;border-left:4px solid #3fb950;'
        'border-radius:10px;padding:24px 28px;text-align:center;">'
        '<div style="font-size:2rem;margin-bottom:8px;">✅</div>'
        '<div style="font-family:Inter,sans-serif;font-size:1.1rem;color:#3fb950;font-weight:600;">'
        'No Active Incidents — Zero Financial Exposure</div>'
        '<div style="color:#484F58;font-size:0.85rem;margin-top:6px;">'
        'All TANFINET nodes operational. Go to AI Analysis to inject a fault scenario.</div>'
        '</div>',
        unsafe_allow_html=True
    )
else:
    # Summary KPI strip
    sla_status_text = f"⚠ {breached_count} BREACHED" if breached_count else "Within SLA"
    sla_color       = "#f85149" if breached_count else "#3fb950"
    avg_age         = sum(d["elapsed_s"] for d in inc_data) / len(inc_data) if inc_data else 0

    st.markdown(
        f'<div class="summary-bar">'
        f'<div class="summary-kpi">'
        f'  <span class="kpi-val">{_format_inr(total_penalty)}</span>'
        f'  <span class="kpi-label">Total Exposure</span>'
        f'</div>'
        f'<div class="summary-kpi">'
        f'  <span class="kpi-val" style="color:#f97316;">{len(open_incidents)}</span>'
        f'  <span class="kpi-label">Active Incidents</span>'
        f'</div>'
        f'<div class="summary-kpi">'
        f'  <span class="kpi-val" style="color:#d29922;">{total_customers:,}</span>'
        f'  <span class="kpi-label">Customers Affected</span>'
        f'</div>'
        f'<div class="summary-kpi">'
        f'  <span class="kpi-val" style="color:#58A6FF;">{total_gps}</span>'
        f'  <span class="kpi-label">ONTs / GPs Offline</span>'
        f'</div>'
        f'<div class="summary-kpi">'
        f'  <span class="kpi-val" style="color:{sla_color};">{sla_status_text}</span>'
        f'  <span class="kpi-label">SLA Status</span>'
        f'</div>'
        f'<div class="summary-kpi">'
        f'  <span class="kpi-val" style="color:#8B949E;font-size:1.2rem;">'
        f'    {_fmt_elapsed(avg_age)}</span>'
        f'  <span class="kpi-label">Avg Incident Age</span>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True
    )

    st.markdown("---")

    # ─── Per-incident cards ──────────────────────────────────────────────────
    st.markdown("#### 🔴 Active Incident Penalty Cards")

    # Sort by penalty descending (worst first)
    inc_data_sorted = sorted(inc_data, key=lambda d: d["penalty"], reverse=True)

    card_cols = st.columns(min(len(inc_data_sorted), 3))

    for col_idx, d in enumerate(inc_data_sorted):
        inc         = d["inc"]
        sev_cls     = d["sev_cls"]
        iid         = inc.get("incident_id","?")
        fn          = inc.get("fault_node","?")
        ft          = inc.get("fault_type","?")
        osi         = inc.get("osi_layer","?")
        pen         = d["penalty"]
        elapsed_str = _fmt_elapsed(d["elapsed_s"])
        sla_pct     = d["sla_pct"]
        sla_breached= d["sla_breached"]
        customers   = d["customers"]
        gps_off     = inc.get("blast_radius",{}).get("total_gps_affected",0)

        # Progress bar colour
        bar_col = "#f85149" if sla_pct > 80 else ("#d29922" if sla_pct > 50 else "#3fb950")

        with card_cols[col_idx % 3]:
            # Breach badge
            breach_html = ""
            if sla_breached:
                breach_html = ('<span style="background:rgba(248,81,73,0.2);color:#f85149;'
                               'border:1px solid rgba(248,81,73,0.4);padding:2px 8px;'
                               'border-radius:3px;font-size:0.7rem;font-weight:700;">'
                               '⚡ SLA BREACHED</span>')
            else:
                breach_html = ('<span style="background:rgba(63,185,80,0.1);color:#3fb950;'
                               'border:1px solid rgba(63,185,80,0.3);padding:2px 8px;'
                               'border-radius:3px;font-size:0.7rem;font-weight:600;">'
                               '✓ Within SLA</span>')

            st.markdown(
                f'<div class="penalty-card {sev_cls}">'
                f'<div style="display:flex;justify-content:space-between;align-items:flex-start;'
                f'margin-bottom:10px;">'
                f'  <div>'
                f'    <div style="font-family:Roboto Mono,monospace;font-size:0.75rem;color:#484F58;">'
                f'    #{iid}</div>'
                f'    <div style="font-weight:700;font-size:1.0rem;color:#D1D9E6;">{fn}</div>'
                f'    <div style="font-size:0.78rem;color:#8B949E;">{ft} — L{osi}</div>'
                f'  </div>'
                f'  <div>{breach_html}</div>'
                f'</div>'
                f'<div class="penalty-amount {sev_cls}">{_format_inr(pen)}</div>'
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.68rem;'
                f'color:#484F58;margin-top:2px;">'
                f'₹{rate}/cust/min × {customers:,} cust × {d["elapsed_m"]:.1f} min</div>'
                f'<div style="margin:10px 0 4px;">'
                f'  <div style="display:flex;justify-content:space-between;'
                f'  font-family:Inter,sans-serif;font-size:0.72rem;color:#484F58;">'
                f'  <span>SLA Clock: {elapsed_str}</span>'
                f'  <span>Target: {d["sla_thresh"]} min</span>'
                f'  </div>'
                f'  <div class="sla-progress">'
                f'    <div class="sla-progress-fill" '
                f'    style="width:{min(100,sla_pct):.0f}%;background:{bar_col};"></div>'
                f'  </div>'
                f'</div>'
                f'<div class="inc-meta">'
                f'<b>Customers:</b> {customers:,} &nbsp; '
                f'<b>GPs offline:</b> {gps_off} &nbsp; '
                f'<b>Conf:</b> {inc.get("unified_confidence",0):.0%}'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True
            )

            # Resolve button
            if st.button(f"✅ Resolve #{iid}", key=f"resolve_{iid}", use_container_width=True):
                for item in st.session_state.incident_ledger:
                    if item.get("incident_id") == iid:
                        item["status"] = "RESOLVED"
                        break
                # Sync compat key
                remaining = [i for i in st.session_state.incident_ledger
                             if i.get("status") == "OPEN"]
                if remaining:
                    st.session_state.verdict      = remaining[-1]
                    st.session_state.fault_active = True
                else:
                    st.session_state.verdict      = None
                    st.session_state.fault_active = False
                st.rerun()

    # ── Charts ────────────────────────────────────────────────────────────────
    st.markdown("---")
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.markdown("#### 📊 Financial Exposure by Incident")

        labels    = [f"#{d['inc'].get('incident_id','?')}\n{d['inc'].get('fault_node','?')}"
                     for d in inc_data_sorted]
        penalties = [d["penalty"] for d in inc_data_sorted]
        bar_colors= ["#f85149" if d["sev_cls"]=="critical"
                     else ("#f97316" if d["sev_cls"]=="major" else "#d29922")
                     for d in inc_data_sorted]

        fig_bar = go.Figure(go.Bar(
            x=labels, y=penalties,
            marker_color=bar_colors,
            marker_line_color=["#f85149","#f97316","#d29922",
                               "#a78bfa","#38bdf8"] * 10,
            marker_line_width=1,
            text=[_format_inr(p) for p in penalties],
            textposition="outside",
            textfont=dict(family="Roboto Mono, monospace", size=11, color="#D1D9E6"),
        ))
        fig_bar.update_layout(
            height=320, paper_bgcolor="#060A14", plot_bgcolor="#060A14",
            font=dict(family="Inter, sans-serif", color="#8B949E"),
            xaxis=dict(color="#484F58", tickfont=dict(family="Inter, sans-serif", size=10)),
            yaxis=dict(color="#484F58", showgrid=True, gridcolor="#21262D",
                       tickformat=","),
            margin=dict(l=10, r=10, t=30, b=10),
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    with chart_col2:
        st.markdown("#### ⏱ SLA Clock — % Elapsed vs Target")

        names   = [f"#{d['inc'].get('incident_id','?')} {d['inc'].get('fault_node','?')}"
                   for d in inc_data_sorted]
        pcts    = [min(100, d["sla_pct"]) for d in inc_data_sorted]
        targets = [100.0] * len(pcts)
        b_cols  = ["#f85149" if p > 80 else ("#d29922" if p > 50 else "#3fb950")
                   for p in pcts]

        fig_sla = go.Figure()
        fig_sla.add_trace(go.Bar(
            name="Elapsed %", x=names, y=pcts,
            marker_color=b_cols, marker_line_width=0,
            text=[f"{p:.0f}%" for p in pcts],
            textposition="inside",
            textfont=dict(family="Roboto Mono, monospace", size=11, color="#fff"),
        ))
        fig_sla.add_trace(go.Scatter(
            name="SLA Target (100%)", x=names, y=targets,
            mode="lines",
            line=dict(color="#f85149", dash="dash", width=2),
        ))
        fig_sla.update_layout(
            height=320, paper_bgcolor="#060A14", plot_bgcolor="#060A14",
            font=dict(family="Inter, sans-serif", color="#8B949E"),
            xaxis=dict(color="#484F58", tickfont=dict(family="Inter, sans-serif", size=10)),
            yaxis=dict(color="#484F58", range=[0,120], showgrid=True,
                       gridcolor="#21262D", ticksuffix="%"),
            legend=dict(font=dict(family="Inter, sans-serif", color="#8B949E"),
                        bgcolor="#0D1117", bordercolor="#21262D"),
            margin=dict(l=10, r=10, t=30, b=10),
            barmode="overlay",
        )
        st.plotly_chart(fig_sla, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# RESOLVED INCIDENTS LOG
# ═══════════════════════════════════════════════════════════════════════════════

if resolved:
    st.markdown("---")
    with st.expander(f"📁 Resolved Incidents ({len(resolved)})", expanded=False):
        for inc in reversed(resolved):
            iid    = inc.get("incident_id","?")
            fn     = inc.get("fault_node","?")
            ft     = inc.get("fault_type","?")
            ts     = inc.get("created_at","?")
            st.markdown(
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.75rem;'
                f'color:#484F58;padding:4px 0;border-bottom:1px solid #21262D;">'
                f'<span style="color:#3fb950;">✓</span> '
                f'<span style="color:#8B949E;">#{iid}</span> '
                f'{fn} — {ft} — <span style="color:#484F58">{ts}</span>'
                f'</div>',
                unsafe_allow_html=True
            )


# ═══════════════════════════════════════════════════════════════════════════════
# FOOTER
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown("---")
st.markdown(
    '<div style="font-family:Inter,sans-serif;font-size:0.72rem;color:#484F58;'
    'text-align:center;">'
    'NetFaultAI v3.0 — Executive SLA Dashboard &nbsp;|&nbsp; '
    'Penalty Formula: <span style="font-family:Roboto Mono,monospace;">'
    'customers × rate × elapsed_minutes</span> &nbsp;|&nbsp; '
    'TRAI BharatNet SLA compliance framework &nbsp;|&nbsp; '
    'Values refresh on every page interaction</div>',
    unsafe_allow_html=True
)