"""
pages/2_NOC_Operations.py

Dashboard 2 — NOC Operations (Single Pane of Glass)
=====================================================
Phase 2 upgrades:
    - build_gis_map() now accepts full incident_ledger list
    - Renders one distinct blast-radius Circle + convex-hull Polygon per incident
      with unique cycling colours (red, orange, yellow, purple, cyan)
    - Auto-zoom computes bounding box across ALL fault nodes when multiple
      incidents exist and centres the map on the midpoint
    - Affected nodes from all incidents are UNION'd for SLA heatmap colouring
    - Existing single-verdict fallback path preserved for backward compat

Preserved from Phase 1:
    - Gravity sizing: GP node radius scales with disconnected customers
    - SLA heatmapping: >300 = dark red, >100 = orange, >0 = yellow
    - OSI edge styling: L1 dashed red, L2/L3 thick orange
    - Dark Folium popups with Roboto Mono data fields
    - OSI 7-layer stack, auto ticket, radar chart, telemetry log
    - LLM+RAG assistant widget
"""

import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
import datetime
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="NOC Operations — NetFaultAI",
    page_icon="🖥",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Enterprise CSS — Inter + Roboto Mono + #060A14 palette ───────────────────
st.markdown("""
<style>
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
[class*="mono"], [class*="Mono"], [class*="terminal"], [class*="log"] {
    font-family: 'Roboto Mono', 'Courier New', monospace !important;
}
h1, h2, h3, h4, h5, h6 {
    font-family: 'Inter', sans-serif !important;
    font-weight: 700 !important;
    color: #D1D9E6 !important;
    letter-spacing: -0.025em !important;
}
[data-testid="stSidebar"] {
    background: #0D1117 !important;
    border-right: 1px solid #21262D !important;
}
[data-testid="stSidebar"] * { color: #8B949E !important; }

/* ── OSI layer rows ── */
.osi-row {
    display: flex; align-items: flex-start; padding: 8px 12px; margin: 3px 0;
    border-radius: 8px; border-left: 5px solid transparent;
    font-family: 'Inter', sans-serif; font-size: 0.82rem;
}
.osi-fault {
    background: linear-gradient(90deg, #1A0505 0%, #0D0303 100%);
    border-left-color: #f85149;
    animation: pulse-red 1.2s ease-in-out infinite;
}
.osi-cascade {
    background: linear-gradient(90deg, #1A1205 0%, #0D0902 100%);
    border-left-color: #d29922;
}
.osi-ok {
    background: linear-gradient(90deg, #071009 0%, #040906 100%);
    border-left-color: #3fb950;
}
@keyframes pulse-red {
    0%,100% { background: linear-gradient(90deg, #1A0505 0%, #0D0303 100%); }
    50%      { background: linear-gradient(90deg, #2D1010 0%, #1A0808 100%); }
}

/* ── Ticket box ── */
.ticket-box {
    background: #0D1117;
    border: 1px solid #21262D;
    border-radius: 10px; padding: 16px;
    font-family: 'Roboto Mono', monospace;
    font-size: 0.76rem; line-height: 1.75;
}
.tfield    { color: #58A6FF; font-weight: 600; }
.tval      { color: #D1D9E6; }
.tval-crit { color: #f85149; font-weight: 700; }
.tval-high { color: #FCD34D; font-weight: 700; }
.tval-hw   { color: #7DD3FC; font-family: 'Roboto Mono', monospace; }

/* ── Scrolling log ── */
.log-box {
    background: #020408; color: #3fb950;
    font-family: 'Roboto Mono', monospace; font-size: 0.72rem;
    padding: 12px; border-radius: 8px;
    border: 1px solid #0D2010;
    max-height: 170px; overflow-y: auto;
    white-space: pre-wrap; line-height: 1.6;
}

/* ── GPS badge ── */
.gps-badge {
    background: #0D1117; border: 1px solid #21262D;
    border-radius: 8px; padding: 8px 14px;
    font-family: 'Roboto Mono', monospace; font-size: 0.8rem;
    color: #3fb950; display: inline-block; margin-top: 8px;
}

/* ── Status bar ── */
.status-fault {
    background: #0D1117;
    border: 1px solid #30363D; border-left: 4px solid #f85149;
    border-radius: 10px; padding: 12px 20px;
    display: flex; align-items: center; gap: 24px; flex-wrap: wrap;
    font-family: 'Inter', sans-serif; margin-bottom: 14px;
}
.status-normal {
    background: #0D1117;
    border: 1px solid #21262D; border-left: 4px solid #3fb950;
    border-radius: 10px; padding: 12px 20px;
    font-family: 'Inter', sans-serif; margin-bottom: 14px;
}

/* ── OSI diag text ── */
.osi-diag-text {
    font-family: 'Inter', sans-serif;
    font-size: 0.80rem; color: #8B949E;
    line-height: 1.85; white-space: pre-wrap;
    background: #0D1117; border: 1px solid #21262D;
    border-left: 3px solid #1f6feb;
    border-radius: 8px; padding: 14px 16px;
    margin-top: 6px; max-height: 220px; overflow-y: auto;
}
.checklist-item {
    font-family: 'Inter', sans-serif; font-size: 0.78rem;
    color: #8B949E; padding: 3px 0 3px 10px;
    border-left: 2px solid #21262D; margin-bottom: 3px;
}

/* ── Phase 2: multi-incident status pills ── */
.incident-pill-strip {
    display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px;
}
.inc-pill {
    font-family: 'Roboto Mono', monospace !important;
    font-size: 0.68rem !important;
    padding: 2px 8px !important;
    border-radius: 3px !important;
    font-weight: 600 !important;
    border: 1px solid !important;
}

::-webkit-scrollbar { width: 5px; }
::-webkit-scrollbar-track { background: #060A14; }
::-webkit-scrollbar-thumb { background: #21262D; border-radius: 3px; }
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


# ── Hardware name helpers ─────────────────────────────────────────────────────
def hw_label(node_name: str) -> str:
    if node_name.startswith("GP-"):
        return f"ONT + GP Ring 10G Switch — {node_name.replace('GP-','').replace('_',' ')}"
    if node_name.startswith("BHQ-"):
        return f"OLT (GPON Chassis) — {node_name.replace('BHQ-','')}"
    if node_name.startswith("DHQ-"):
        return f"Aggregation Router — {node_name.replace('DHQ-','')} DHQ"
    if node_name.startswith("SHQ-"):
        return "S-NOC Core Router — State HQ"
    return node_name

def hw_short(node_name: str) -> str:
    if node_name.startswith("GP-"):  return "ONT / GP Switch"
    if node_name.startswith("BHQ-"): return "OLT (GPON)"
    if node_name.startswith("DHQ-"): return "Agg Router"
    if node_name.startswith("SHQ-"): return "S-NOC Core"
    return node_name


# ── Session guard ─────────────────────────────────────────────────────────────
if "G" not in st.session_state or st.session_state.G is None:
    st.warning("⏳ Please start from the main page to initialise the topology.")
    st.stop()

G       = st.session_state.G
verdict = st.session_state.get("verdict")


# ═══════════════════════════════════════════════════════════════════════════════
# MULTI-INCIDENT GIS MAP BUILDER
# ═══════════════════════════════════════════════════════════════════════════════

# Per-incident colour palette (cycles for >5 simultaneous)
_INC_COLOURS = [
    ("#f85149", "#7f1d1d"),   # red
    ("#f97316", "#7c2d12"),   # orange
    ("#d29922", "#713f12"),   # yellow/amber
    ("#a78bfa", "#4c1d95"),   # purple
    ("#38bdf8", "#0c4a6e"),   # cyan
]


def _convex_hull(coords: list) -> list:
    """Gift-wrap convex hull. Returns list of [lat,lon] pairs or []."""
    if len(coords) < 3:
        return coords
    try:
        def cross(O, A, B):
            return (A[0]-O[0])*(B[1]-O[1]) - (A[1]-O[1])*(B[0]-O[0])
        pts = sorted(set(map(tuple, coords)))
        if len(pts) < 3:
            return [[p[0],p[1]] for p in pts]
        lower, upper = [], []
        for p in pts:
            while len(lower)>=2 and cross(lower[-2],lower[-1],p)<=0: lower.pop()
            lower.append(p)
        for p in reversed(pts):
            while len(upper)>=2 and cross(upper[-2],upper[-1],p)<=0: upper.pop()
            upper.append(p)
        hull = lower[:-1] + upper[:-1]
        return [[p[0],p[1]] for p in hull]
    except Exception:
        return []


def build_gis_map(G, incident_ledger=None,
                  # ── Backward-compat single-verdict params ──────────────
                  fault_node=None, affected_gps=None, geo_radius_km=0,
                  osi_layer=None, fault_type=None):
    """
    Enterprise GIS map — Phase 2 multi-incident upgrade.

    When incident_ledger is provided and has OPEN incidents:
        - Computes a bounding box across all fault nodes and centres the
          map on the midpoint with a zoom level that fits all incidents.
        - Renders one blast-radius Circle per incident with its own colour.
        - Renders one convex-hull Polygon per incident over its affected GPs.
        - Union of all affected GPs is used for SLA heatmap node colouring.

    When no ledger / single fault (backward compat):
        - Falls back to original single-fault rendering.

    Preserved Phase 1 features:
        - Gravity sizing (GP radius 3–10 by customer count)
        - SLA heatmapping (>300 dark red, >100 orange, >0 yellow)
        - OSI edge styling (L1 dashed red, L2/L3 thick orange)
        - Dark Folium popup with Roboto Mono data rows
    """
    try:
        import folium
    except ImportError:
        return None

    # ── Build incident list from ledger or fall back to single verdict ────
    open_incidents = []
    if incident_ledger:
        open_incidents = [i for i in incident_ledger if i.get("status") == "OPEN"]

    # If no ledger entries but single-verdict params provided, synthesise one
    if not open_incidents and fault_node:
        open_incidents = [{
            "fault_node":   fault_node,
            "fault_type":   fault_type or "",
            "osi_layer":    osi_layer or 1,
            "incident_id":  "LEGACY",
            "blast_radius": {
                "affected_gps":      affected_gps or [],
                "affected_gp_names": affected_gps or [],
                "geo_radius_km":     geo_radius_km,
                "geographical_radius_km": geo_radius_km,
            },
        }]

    # ── Collect all fault node coordinates ────────────────────────────────
    fault_coords = []
    for inc in open_incidents:
        fn = inc.get("fault_node","")
        if fn and fn in G.nodes():
            lat = G.nodes[fn].get("latitude", 0)
            lon = G.nodes[fn].get("longitude", 0)
            if lat and lon:
                fault_coords.append((lat, lon))

    # ── Compute map centre + zoom ──────────────────────────────────────────
    if fault_coords:
        lats = [c[0] for c in fault_coords]
        lons = [c[1] for c in fault_coords]
        centre_lat = (min(lats) + max(lats)) / 2
        centre_lon = (min(lons) + max(lons)) / 2
        lat_span   = max(lats) - min(lats)
        lon_span   = max(lons) - min(lons)
        span       = max(lat_span, lon_span)

        if len(fault_coords) == 1:
            # Single fault — zoom in tight
            r_km = open_incidents[0].get("blast_radius",{}).get(
                "geo_radius_km",
                open_incidents[0].get("blast_radius",{}).get("geographical_radius_km",0)
            ) or 0
            zoom = 13 if r_km < 5 else (12 if r_km < 10 else (11 if r_km < 20 else 10))
        else:
            # Multi-fault — fit bounding box
            zoom = 11 if span < 0.3 else (10 if span < 0.8 else (9 if span < 1.5 else 8))

        centre = [centre_lat, centre_lon]
    else:
        centre, zoom = [11.67, 79.76], 10

    m = folium.Map(
        location=centre,
        zoom_start=zoom,
        tiles="CartoDB dark_matter",
        control_scale=False,
        zoom_control=True,
        prefer_canvas=True,
    )

    # ── Dark CSS + animations ─────────────────────────────────────────────
    dark_css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;500&family=Inter:wght@400;500;600&display=swap');
    .leaflet-popup-content-wrapper {
        background: #060A14 !important; border: 1px solid #21262D !important;
        border-radius: 8px !important; box-shadow: 0 4px 24px rgba(0,0,0,0.8) !important;
        color: #D1D9E6 !important; padding: 0 !important;
    }
    .leaflet-popup-tip { background: #060A14 !important; }
    .leaflet-popup-close-button { color: #1f6feb !important; }
    .leaflet-popup-content { margin: 0 !important; font-family: 'Inter', sans-serif !important; }
    .leaflet-tooltip {
        background: #0D1117 !important; border: 1px solid #30363D !important;
        color: #8B949E !important; font-family: 'Roboto Mono', monospace !important;
        font-size: 10px !important; border-radius: 4px !important;
        box-shadow: none !important; padding: 2px 7px !important;
    }
    @keyframes fault-pulse {
        0%,100% { stroke-opacity: 1.0; stroke-width: 3; }
        50%     { stroke-opacity: 0.3; stroke-width: 8; }
    }
    .map-legend {
        background: rgba(6,10,20,0.95) !important; border: 1px solid #21262D !important;
        border-radius: 8px !important; font-family: 'Inter', sans-serif !important;
        color: #8B949E !important; font-size: 10px !important;
        line-height: 2 !important; padding: 10px 14px !important;
    }
    </style>
    """
    m.get_root().header.add_child(folium.Element(dark_css))

    # ── Build union of all affected GPs across all incidents ──────────────
    all_affected = set()
    for inc in open_incidents:
        br = inc.get("blast_radius", {})
        for gp in br.get("affected_gps", []) + br.get("affected_gp_names", []):
            all_affected.add(gp)

    # ── SLA colour helper ─────────────────────────────────────────────────
    def sla_color(customers, is_affected, is_fault):
        if is_fault:
            return "#f85149", "#f85149"
        if is_affected:
            if customers > 300: return "#b91c1c", "#f85149"
            if customers > 100: return "#d97706", "#f59e0b"
            if customers > 0:   return "#ca8a04", "#fbbf24"
            return "#dc2626", "#ef4444"
        return None, None

    # ── OSI edge style helper ─────────────────────────────────────────────
    # Uses the MOST SEVERE OSI layer across all open incidents for edge styling
    min_osi = min((inc.get("osi_layer", 1) for inc in open_incidents), default=1)

    def edge_style(u, v, is_fault_link):
        u_type = G.nodes[u].get("type","gp")
        v_type = G.nodes[v].get("type","gp")
        is_bb  = (u_type not in ("gp",) and v_type not in ("gp",))
        if is_fault_link:
            layer = min_osi
            if layer == 1:
                return "#f85149", 2, 1.0, "8 5", "⚠ L1 Fiber Cut"
            elif layer in (2, 3):
                return "#f97316", 4, 1.0, None, "⚠ L3 Congestion"
            else:
                return "#f85149", 3, 1.0, "4 3", "⚠ Fault Link"
        else:
            if is_bb: return "#1f6feb", 2, 0.6, None, ""
            else:     return "#21262D", 1, 0.4, None, ""

    # ── All fault node set ─────────────────────────────────────────────────
    all_fault_nodes = {i.get("fault_node","") for i in open_incidents}

    # ── Draw fiber routes ─────────────────────────────────────────────────
    for u, v in G.edges():
        u_lat = G.nodes[u].get("latitude",0);  u_lon = G.nodes[u].get("longitude",0)
        v_lat = G.nodes[v].get("latitude",0);  v_lon = G.nodes[v].get("longitude",0)
        if not (u_lat and v_lat): continue

        is_fl = (u in all_fault_nodes or v in all_fault_nodes)
        color, weight, opacity, dash, tip_extra = edge_style(u, v, is_fl)
        bw        = G.edges[u,v].get("bandwidth_gbps",0)
        link_type = G.edges[u,v].get("link_type","fiber")
        tooltip   = f"{link_type} | {bw} Gbps {tip_extra}".strip()

        pl_kwargs = dict(
            locations=[(u_lat,u_lon),(v_lat,v_lon)],
            color=color, weight=weight, opacity=opacity, tooltip=tooltip,
        )
        if dash:
            pl_kwargs["dash_array"] = dash
        folium.PolyLine(**pl_kwargs).add_to(m)

    # ── Per-incident: blast radius circle + polygon ───────────────────────
    for idx, inc in enumerate(open_incidents):
        col_border, col_fill = _INC_COLOURS[idx % len(_INC_COLOURS)]
        inc_label = inc.get("incident_id","?")
        fn        = inc.get("fault_node","")
        br        = inc.get("blast_radius",{})
        r_km      = br.get("geo_radius_km") or br.get("geographical_radius_km") or 0

        if fn and fn in G.nodes():
            f_lat = G.nodes[fn].get("latitude",0)
            f_lon = G.nodes[fn].get("longitude",0)

            # Blast radius circle
            if r_km > 0 and f_lat:
                folium.Circle(
                    location=[f_lat, f_lon],
                    radius=r_km * 1000,
                    color=col_border, fill=True,
                    fill_color=col_fill, fill_opacity=0.06,
                    weight=1.5, dash_array="10 6",
                    tooltip=f"Incident #{inc_label} — Blast Radius: {r_km:.1f} km",
                ).add_to(m)

        # Convex hull polygon over affected GPs
        inc_gps  = set(br.get("affected_gps",[]) + br.get("affected_gp_names",[]))
        aff_coords = []
        for gp in inc_gps:
            if gp in G.nodes():
                lat = G.nodes[gp].get("latitude",0)
                lon = G.nodes[gp].get("longitude",0)
                if lat and lon:
                    aff_coords.append([lat,lon])

        hull = _convex_hull(aff_coords)
        if len(hull) >= 3:
            folium.Polygon(
                locations=hull,
                color=col_border, fill=True,
                fill_color=col_border, fill_opacity=0.05,
                weight=1.2, dash_array="4 3",
                tooltip=f"Blackout Zone #{inc_label} — {len(inc_gps)} GPs offline",
            ).add_to(m)

    # ── Helper: dark popup ────────────────────────────────────────────────
    def make_popup(node, ntype, ndata, is_fault, is_affected, customers, inc_id_str=""):
        title_col = "#f85149" if is_fault else ("#d29922" if is_affected else "#1f6feb")
        sla_label = ""
        if is_fault:
            sla_label = (f'<span style="background:rgba(248,81,73,0.15);color:#f85149;'
                         f'border:1px solid rgba(248,81,73,0.4);padding:2px 8px;'
                         f'border-radius:3px;font-size:9px;font-weight:600;">'
                         f'⚡ FAULT — #{inc_id_str}</span>')
        elif is_affected:
            if customers > 300:
                sla_label = ('<span style="background:rgba(185,28,28,0.2);color:#fca5a5;'
                             'border:1px solid rgba(248,81,73,0.3);padding:2px 8px;'
                             'border-radius:3px;font-size:9px;font-weight:600;">CRITICAL IMPACT</span>')
            elif customers > 100:
                sla_label = ('<span style="background:rgba(217,119,6,0.15);color:#fbbf24;'
                             'border:1px solid rgba(217,119,6,0.3);padding:2px 8px;'
                             'border-radius:3px;font-size:9px;font-weight:600;">MAJOR IMPACT</span>')
            else:
                sla_label = ('<span style="background:rgba(202,138,4,0.15);color:#fde047;'
                             'border:1px solid rgba(202,138,4,0.3);padding:2px 8px;'
                             'border-radius:3px;font-size:9px;font-weight:600;">MINOR IMPACT</span>')

        def row(label, val):
            return (f'<div style="display:flex;justify-content:space-between;'
                    f'padding:3px 0;border-bottom:1px solid #21262D;">'
                    f'<span style="color:#484F58;font-size:10px;">{label}</span>'
                    f'<span style="color:#8B949E;font-family:Roboto Mono,monospace;font-size:10px;">{val}</span>'
                    f'</div>')
        lat_v = ndata.get("latitude",0); lon_v = ndata.get("longitude",0)
        html  = (f'<div style="font-family:Inter,sans-serif;padding:12px 14px;min-width:220px;">'
                 f'<div style="color:{title_col};font-size:12px;font-weight:700;'
                 f'margin-bottom:4px;">{node}</div>'
                 f'<div style="margin-bottom:8px;">{sla_label}</div>'
                 + row("Hardware", hw_label(node)[:28])
                 + row("ONT endpoints", str(customers))
                 + row("GPS", f"{lat_v:.5f}°N, {lon_v:.5f}°E")
                 + row("Type", ntype.upper())
                 + f'</div>')
        return folium.Popup(html, max_width=260)

    # ── Determine which incident a node is a fault node for ───────────────
    fault_node_to_inc = {}
    for inc in open_incidents:
        fn = inc.get("fault_node","")
        if fn:
            fault_node_to_inc[fn] = inc.get("incident_id","?")

    # ── Node markers ──────────────────────────────────────────────────────
    for node in G.nodes():
        ndata    = G.nodes[node]
        lat      = ndata.get("latitude",0)
        lon      = ndata.get("longitude",0)
        ntype    = ndata.get("type","gp")
        customers = ndata.get("customers",0)
        if not (lat and lon): continue

        is_fault    = (node in all_fault_nodes)
        is_affected = (node in all_affected
                       or ndata.get("gp_name","") in all_affected)

        # Incident ID string for popup
        inc_id_str = fault_node_to_inc.get(node,"")

        # Pick colour + incident border
        if is_fault:
            # Find this node's incident colour
            fn_idx  = next((i for i,inc in enumerate(open_incidents)
                            if inc.get("fault_node","") == node), 0)
            col_bdr, _ = _INC_COLOURS[fn_idx % len(_INC_COLOURS)]
            fill    = col_bdr
            border  = col_bdr
        else:
            fill, border = sla_color(customers, is_affected, False)

        popup = make_popup(node, ntype, ndata, is_fault, is_affected, customers, inc_id_str)

        if ntype == "gp":
            # Gravity sizing
            base_r = 3
            if customers > 500:   base_r = 10
            elif customers > 200: base_r = 8
            elif customers > 100: base_r = 6
            elif customers > 50:  base_r = 5

            if fill is None: fill, border = "#3fb950", "#059669"
            gp_name = ndata.get("gp_name", node.replace("GP-","").replace("_"," "))
            folium.CircleMarker(
                location=[lat,lon], radius=base_r,
                color=border, fill=True, fill_color=fill, fill_opacity=0.9,
                weight=1.2 if not is_fault else 2.5,
                popup=popup,
                tooltip=f"{gp_name} | {customers} ONTs" + (" ⚡ FAULT" if is_fault else ""),
            ).add_to(m)

        else:
            type_colors = {"shq":"#7c3aed","dhq":"#1f6feb","bhq":"#d97706"}
            type_radii  = {"shq":14,"dhq":11,"bhq":9}
            if fill is None:
                fill   = type_colors.get(ntype,"#888")
                border = "#ffffff22"

            radius   = type_radii.get(ntype, 8)
            border_w = 3 if (is_fault or is_affected) else 2

            short_label = ("S-NOC" if ntype=="shq" else
                           f"Agg {node.replace('DHQ-','')}" if ntype=="dhq" else
                           f"OLT {node.replace('BHQ-','')}")

            folium.CircleMarker(
                location=[lat,lon], radius=radius,
                color=border, fill=True, fill_color=fill, fill_opacity=0.95,
                weight=border_w, popup=popup,
                tooltip=f"{hw_short(node)} — {node} | {customers} ONTs",
            ).add_to(m)

            # Label
            label_color = (fill if is_fault else ("#d29922" if is_affected else "#D1D9E6"))
            folium.Marker(
                location=[lat,lon],
                icon=folium.DivIcon(
                    html=(f'<div style="font-family:Inter,sans-serif;font-size:9px;'
                          f'font-weight:600;color:{label_color};'
                          f'text-shadow:0 1px 3px #000;white-space:nowrap;'
                          f'margin-top:{radius+4}px;margin-left:-30px;'
                          f'text-align:center;width:80px;">{short_label}</div>'),
                    icon_size=(80,20), icon_anchor=(40,0),
                ),
            ).add_to(m)

    # ── Legend ────────────────────────────────────────────────────────────
    osi_hint = ""
    if open_incidents:
        layer_names = {1:"L1 Physical",2:"L2 Data Link",3:"L3 Network"}
        if min_osi == 1:
            osi_hint = '<span style="color:#f97316;">── ── Fiber Cut (L1)</span><br>'
        elif min_osi in (2,3):
            osi_hint = '<span style="color:#f97316;">━━━ Congestion (L2/L3)</span><br>'

    # Build per-incident colour key
    inc_key_html = ""
    for idx, inc in enumerate(open_incidents):
        col,_ = _INC_COLOURS[idx % len(_INC_COLOURS)]
        iid   = inc.get("incident_id","?")
        fn    = inc.get("fault_node","?")
        inc_key_html += (f'<span style="color:{col};">◉</span> #{iid} {fn}<br>')

    legend = (
        '<div class="map-legend" style="position:fixed;bottom:26px;left:16px;z-index:9999;">'
        '<b style="color:#D1D9E6;font-size:11px;">TANFINET Network</b><br>'
        '<span style="color:#7c3aed;">●</span> S-NOC Core Router<br>'
        '<span style="color:#1f6feb;">●</span> Aggregation Router<br>'
        '<span style="color:#d97706;">●</span> OLT / GPON (BHQ)<br>'
        '<span style="color:#3fb950;">●</span> ONT / GP Village<br>'
        '<span style="color:#b91c1c;">●</span> Critical (&gt;300 cust)<br>'
        '<span style="color:#d97706;">●</span> Major (&gt;100 cust)<br>'
        + osi_hint
        + '<span style="color:#f85149;">◯ ──</span> Blast Radius Polygons<br>'
        + inc_key_html
        + '</div>'
    )
    m.get_root().html.add_child(folium.Element(legend))

    return m._repr_html_()


# ═══════════════════════════════════════════════════════════════════════════════
# PAGE HEADER + STATUS BAR
# ═══════════════════════════════════════════════════════════════════════════════

open_incidents = [i for i in st.session_state.get("incident_ledger",[])
                  if i.get("status") == "OPEN"]
n_open = len(open_incidents)

st.markdown(
    '<div style="border-bottom:1px solid #21262D;padding-bottom:14px;margin-bottom:14px;">'
    '<h2 style="margin:0;font-family:Inter,sans-serif;color:#D1D9E6;">'
    '🖥 NOC Operations — Single Pane of Glass</h2>'
    '<p style="margin:4px 0 0;color:#484F58;font-family:Inter,sans-serif;font-size:0.85rem;">'
    'TANFINET BharatNet Puducherry — Live fault visualization, OSI diagnosis &amp; auto-ticketing'
    + (f' &nbsp;|&nbsp; <span style="color:#f85149;font-weight:600;">⚡ {n_open} concurrent incident{"s" if n_open!=1 else ""}</span>' if n_open else "")
    + '</p></div>',
    unsafe_allow_html=True
)

# Status bar — multi-fault aware
if n_open == 0:
    st.markdown(
        '<div class="status-normal">'
        '<span style="color:#3fb950;font-size:1.0rem;font-weight:600;">'
        '🟢 NETWORK NORMAL — All TANFINET nodes operational</span>'
        '&nbsp;&nbsp;<span style="color:#484F58">Go to AI Analysis to inject a fault.</span>'
        '</div>',
        unsafe_allow_html=True
    )
elif n_open == 1:
    inc  = open_incidents[0]
    ft   = inc.get("fault_type","?")
    fn   = inc.get("fault_node","?")
    conf = inc.get("unified_confidence",0)
    prio = inc.get("ticket",{}).get("priority","HIGH")
    gps  = inc.get("blast_radius",{}).get("total_gps_affected",0)
    bc   = "#DC2626" if prio == "CRITICAL" else "#D97706"
    st.markdown(
        f'<div class="status-fault">'
        f'<span style="color:#f85149;font-size:1.2rem;font-weight:700;">⚡ FAULT ACTIVE</span>'
        f'<span>Type: <b style="color:#FCD34D">{ft}</b></span>'
        f'<span>Node: <b style="color:#58A6FF">{fn}</b></span>'
        f'<span>Device: <b style="color:#7DD3FC">{hw_short(fn)}</b></span>'
        f'<span>Confidence: <b style="color:#FCD34D">{conf:.0%}</b></span>'
        f'<span>Impact: <b style="color:#f85149">{gps} ONTs/GPs</b></span>'
        f'<span style="background:{bc};color:#fff;padding:3px 10px;'
        f'border-radius:5px;font-size:.8rem;font-weight:700;">{prio}</span>'
        f'</div>',
        unsafe_allow_html=True
    )
else:
    # Multi-fault status bar — show all incidents as colour pills
    inc_colour_map = [_INC_COLOURS[i % len(_INC_COLOURS)] for i in range(n_open)]
    pills_html = ""
    total_gps  = 0
    for idx, inc in enumerate(open_incidents):
        col,_  = inc_colour_map[idx]
        iid    = inc.get("incident_id","?")
        fn     = inc.get("fault_node","?")
        ft     = inc.get("fault_type","?")
        gps    = inc.get("blast_radius",{}).get("total_gps_affected",0)
        total_gps += gps
        pills_html += (f'<span style="background:rgba(0,0,0,0.3);'
                       f'border:1px solid {col};border-radius:4px;'
                       f'padding:3px 8px;font-family:Roboto Mono,monospace;'
                       f'font-size:0.68rem;color:{col};margin-right:6px;">'
                       f'#{iid} {fn}: {ft} ({gps} GPs)'
                       f'</span>')
    st.markdown(
        f'<div class="status-fault">'
        f'<span style="color:#f85149;font-size:1.2rem;font-weight:700;">'
        f'⚡ {n_open} CONCURRENT FAULTS</span>'
        f'<span style="color:#8B949E;font-size:0.82rem;">'
        f'Total impact: <b style="color:#f85149">{total_gps} ONTs/GPs offline</b></span>'
        f'<br style="width:100%">'
        f'<div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:4px;">{pills_html}</div>'
        f'</div>',
        unsafe_allow_html=True
    )

st.markdown("---")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN ROW — OSI STACK  |  GIS MAP  |  TICKET
# ═══════════════════════════════════════════════════════════════════════════════

osi_col, map_col, ticket_col = st.columns([2.6, 5.4, 2.8])


# ── LEFT: OSI 7-Layer Stack ───────────────────────────────────────────────────
with osi_col:
    st.markdown("#### 🔌 OSI Stack — TANFINET")

    OSI_LAYER_LABELS = {
        7:"Application", 6:"Presentation", 5:"Session",
        4:"Transport",   3:"Network",       2:"Data Link", 1:"Physical",
    }
    OSI_PROTO_HINTS = {
        7:"HTTP·DNS·VoIP·IPTV", 6:"TLS·NETCONF", 5:"PPPoE·RADIUS·SSH",
        4:"TCP·UDP", 3:"IP·BGP·OSPF·MPLS", 2:"Ethernet·VLAN·GPON-TC",
        1:"GPON·SFP·Fiber·UPS",
    }

    if verdict:
        osi_stack = verdict.get("osi_stack", {})
        for layer_num in range(7, 0, -1):
            if layer_num not in osi_stack: continue
            s      = osi_stack[layer_num]
            status = s["status"]
            name   = s["name"]
            proto  = OSI_PROTO_HINTS.get(layer_num,"")
            if status == "fault":
                css, icon, tip, tip_color = "osi-fault","🔴","⚡ ROOT FAULT LAYER","#f85149"
            elif status == "cascade":
                css, icon, tip, tip_color = "osi-cascade","🟠","↳ cascade failure","#FCD34D"
            else:
                css, icon, tip, tip_color = "osi-ok","🟢","Operational","#3fb950"
            st.markdown(
                f'<div class="osi-row {css}">'
                f'<div style="min-width:22px">{icon}</div>'
                f'<div>'
                f'<div><b style="color:#D1D9E6">L{layer_num} {name}</b></div>'
                f'<div style="font-size:0.68rem;color:#484F58;font-family:Roboto Mono,monospace">'
                f'{proto}</div>'
                f'<div style="font-size:0.7rem;color:{tip_color}">{tip}</div>'
                f'</div></div>',
                unsafe_allow_html=True
            )

        st.markdown("---")
        st.markdown(
            f'<div style="font-family:Inter,sans-serif;font-size:0.83rem;">'
            f'<b style="color:#8B949E">Root Layer:</b> '
            f'<span style="color:#f85149">L{verdict["osi_layer"]} {verdict["osi_name"]}</span><br>'
            f'<b style="color:#8B949E">Team:</b> '
            f'<span style="color:#58A6FF">'
            f'{verdict.get("remediation_team","").replace("_"," ").title()}</span>'
            f'</div>',
            unsafe_allow_html=True
        )

        st.markdown("---")
        st.markdown(
            '<div style="font-family:Inter,sans-serif;font-size:0.85rem;'
            'font-weight:600;color:#D1D9E6;margin-bottom:4px;">🔬 OSI Diagnosis</div>',
            unsafe_allow_html=True
        )
        osi_diag = verdict.get("osi_diagnosis","")
        if osi_diag:
            st.markdown(f'<div class="osi-diag-text">{osi_diag}</div>', unsafe_allow_html=True)

        if st.session_state.get("fault_active"):
            st.markdown("---")
            st.markdown(
                '<div style="font-family:Inter,sans-serif;font-size:0.85rem;'
                'font-weight:600;color:#D1D9E6;margin-bottom:4px;">📋 Checklist</div>',
                unsafe_allow_html=True
            )
            for step in verdict.get("osi_checklist",[])[:6]:
                st.markdown(f'<div class="checklist-item">{step}</div>', unsafe_allow_html=True)
    else:
        for layer_num in range(7, 0, -1):
            name  = OSI_LAYER_LABELS.get(layer_num,"")
            proto = OSI_PROTO_HINTS.get(layer_num,"")
            st.markdown(
                f'<div class="osi-row osi-ok">'
                f'🟢 <div><b style="color:#D1D9E6">L{layer_num} {name}</b>'
                f'<div style="font-size:0.68rem;color:#1E4A30;font-family:Roboto Mono,monospace">'
                f'{proto}</div></div></div>',
                unsafe_allow_html=True
            )


# ── CENTRE: GIS Map ───────────────────────────────────────────────────────────
with map_col:
    st.markdown("#### 🗺 Live GIS Map — TANFINET Puducherry Phase-I")

    map_html = build_gis_map(
        G,
        incident_ledger = st.session_state.get("incident_ledger", []),
        # Single-verdict compat params (used only if no ledger)
        fault_node   = verdict["fault_node"]                              if verdict else None,
        affected_gps = verdict["blast_radius"].get("affected_gps",[])    if verdict else [],
        geo_radius_km= verdict["blast_radius"].get("geographical_radius_km",0) if verdict else 0,
        osi_layer    = verdict.get("osi_layer")                           if verdict else None,
        fault_type   = verdict.get("fault_type")                          if verdict else None,
    )

    if map_html:
        components.html(map_html, height=530, scrolling=False)
    else:
        st.info("Folium not available — pip install folium")
        # Plotly fallback
        fig = go.Figure()
        type_colours = {"shq":"#7C3AED","dhq":"#1f6feb","bhq":"#D97706","gp":"#059669"}
        for node in G.nodes():
            nd  = G.nodes[node];  lat = nd.get("latitude"); lon = nd.get("longitude")
            if not (lat and lon): continue
            ntype = nd.get("type","gp")
            col   = "#DC2626" if node in {v.get("fault_node") for v in open_incidents} else type_colours.get(ntype,"#888")
            size  = 20 if col == "#DC2626" else (14 if ntype != "gp" else 6)
            fig.add_trace(go.Scattermapbox(
                lat=[lat], lon=[lon], mode="markers",
                marker=dict(size=size, color=col),
                name=node, hovertext=f"{hw_short(node)} — {node}", showlegend=False,
            ))
        fig.update_layout(
            mapbox=dict(style="carto-darkmatter", center=dict(lat=11.5,lon=79.72), zoom=9),
            margin=dict(l=0,r=0,t=0,b=0), paper_bgcolor="#060A14", height=530,
        )
        st.plotly_chart(fig, use_container_width=True)

    # GPS badge for most recent fault
    if verdict and verdict.get("fault_node") in G.nodes():
        fn    = verdict["fault_node"]
        f_lat = G.nodes[fn].get("latitude",0)
        f_lon = G.nodes[fn].get("longitude",0)
        st.markdown(
            f'<div class="gps-badge">'
            f'📍 Latest Fault GPS: <b>{f_lat:.6f}°N, {f_lon:.6f}°E</b>'
            f'&nbsp;&nbsp;|&nbsp;&nbsp;Device: <b>{hw_short(fn)}</b>'
            f'&nbsp;&nbsp;<a href="https://maps.google.com/?q={f_lat},{f_lon}" '
            f'target="_blank" style="color:#58A6FF">Open in Maps ↗</a>'
            f'</div>',
            unsafe_allow_html=True
        )

    st.markdown(
        '<div style="font-family:Inter,sans-serif;font-size:0.75rem;color:#484F58;margin-top:6px;">'
        '🟣 S-NOC &nbsp; 🔵 Agg Router &nbsp; 🟠 OLT/GPON &nbsp; 🟢 ONT/GP '
        '&nbsp; 🔴/🟠/🟡 Incidents (colour-coded) &nbsp; ◯ Blast Radius Polygons'
        '</div>',
        unsafe_allow_html=True
    )


# ── RIGHT: Auto-generated Ticket ─────────────────────────────────────────────
with ticket_col:
    st.markdown("#### 🎫 Auto-Generated Ticket")

    if verdict is None:
        st.markdown(
            '<div class="ticket-box" style="color:#484F58;text-align:center;padding:40px 0;">'
            '<div style="font-size:2rem;margin-bottom:10px;">🎫</div>'
            'No active fault.<br>Inject a scenario from<br>the AI Analysis page.'
            '</div>',
            unsafe_allow_html=True
        )
    else:
        ticket = verdict["ticket"]
        t_type = ticket.get("type","")
        prio   = ticket.get("priority","HIGH")
        pc     = "tval-crit" if prio == "CRITICAL" else "tval-high"
        fn     = ticket.get("fault_node","")
        hw     = ticket.get("hardware_at_node", hw_label(fn))
        inc_id = verdict.get("incident_id","")

        def tf(label, value, vc="tval"):
            return (f'<span class="tfield">{label}</span> '
                    f'<span class="{vc}">{value}</span><br>')
        def tf_hw(label, value):
            return (f'<span class="tfield">{label}</span> '
                    f'<span class="tval-hw">{value}</span><br>')

        html  = '<div class="ticket-box">'
        if inc_id:
            html += tf("Incident:", f"#{inc_id}")
        html += tf("ID:",       ticket.get("ticket_id",""))
        html += tf("Status:",   ticket.get("status","OPEN"))
        html += tf("Priority:", prio, pc)
        html += tf("Type:",     t_type.upper().replace("_"," "))
        html += tf("Assign:",   ticket.get("assignment",""))
        html += "<br>"
        html += tf("Fault:",    ticket.get("fault_type",""))
        html += tf("Node:",     fn)
        html += tf_hw("Device:", hw)
        html += tf("OSI:",      f"L{ticket.get('osi_layer',1)} {ticket.get('osi_name','')}")
        html += tf("Impact:",   f"{ticket.get('blast_radius_gps',0)} ONTs/GPs offline")
        html += tf("SLA Risk:", "⚠ YES — breach likely" if ticket.get("sla_breach_risk") else "Within SLA")
        html += tf("Created:",  ticket.get("created_at",""))
        html += "<br>"

        if t_type == "field_dispatch":
            html += tf_hw("GPS:", ticket.get("gps_coordinates",""))
            maps_link = ticket.get("maps_link","")
            if maps_link:
                html += (f'<a href="{maps_link}" target="_blank" '
                         f'style="color:#58A6FF;font-family:Roboto Mono,monospace;'
                         f'font-size:0.72rem;">↗ Open in Google Maps</a><br>')
            html += "<br>"
            html += '<b style="color:#58A6FF">Tools Required:</b><br>'
            for tool in ticket.get("tools_required",[]):
                html += f'<span class="tval">  ✓ {tool}</span><br>'
        else:
            html += tf_hw("Device IP:", ticket.get("device_ip",""))
            html += tf("Access:", ticket.get("access_method","SSH"))
            html += "<br>"
            html += '<b style="color:#58A6FF">CLI Commands:</b><br>'
            for cmd in ticket.get("cli_commands",[])[:8]:
                if cmd.startswith("#"):
                    html += (f'<span style="color:#484F58;font-family:Roboto Mono,monospace;'
                             f'font-size:0.72rem;">  {cmd}</span><br>')
                else:
                    html += f'<span class="tval">  $ {cmd}</span><br>'

        action = ticket.get("action_required","")
        html += "<br>"
        html += f'<b style="color:#FCD34D">⚡ Action Required:</b><br>'
        html += f'<span class="tval" style="white-space:normal;word-break:break-word;">{action}</span><br>'
        if ticket.get("long_term_action"):
            html += "<br>"
            html += f'<b style="color:#d29922">🔧 Long-term:</b><br>'
            html += f'<span class="tval" style="white-space:normal;">{ticket["long_term_action"]}</span><br>'
        html += '</div>'
        st.markdown(html, unsafe_allow_html=True)

        st.markdown("")
        b1, b2 = st.columns(2)
        with b1:
            if st.button("✅ Acknowledge", use_container_width=True):
                st.success("Ticket acknowledged")
        with b2:
            if st.button("📋 Export JSON", use_container_width=True):
                import json as _json
                st.download_button(
                    "⬇ Download",
                    data=_json.dumps(verdict["ticket"], indent=2),
                    file_name=f"{verdict['ticket_id']}.json",
                    mime="application/json",
                    use_container_width=True,
                )


# ═══════════════════════════════════════════════════════════════════════════════
# BOTTOM — LIVE TELEMETRY LOG + RADAR CHART
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown("---")
st.markdown("#### 📡 Live Telemetry Stream")

log_col, metrics_col = st.columns([6, 4])

with log_col:
    log_lines = st.session_state.get("log_stream", [])

    if not log_lines and not verdict:
        placeholder = [
            "[SYS]  NetFaultAI NOC Platform started — TANFINET Puducherry Phase-I",
            "[NET]  BharatNet topology loaded — 106 nodes (1 S-NOC, 2 Agg Routers, 4 OLTs, 99 ONTs)",
            "[AI]   distilBERT NLP engine ready (rule-based fallback active)",
            "[AI]   Isolation Forest anomaly engine ready — 106-node graph",
            "[GIS]  Puducherry Phase-I GPS coordinates loaded (real BBNL data)",
            "[ARCH] GP Ring 10G + Block Ring 100G + MPLS CSC topology built",
            "[SYS]  Phase 2 — Incident Ledger ready (max 20 concurrent faults)",
            "[SYS]  Awaiting fault injection…",
        ]
        log_text = "\n".join(placeholder)
    else:
        if verdict and st.session_state.get("fault_active"):
            fn  = verdict["fault_node"]
            met = st.session_state.get("current_metrics",{})
            if fn in met:
                fm  = met[fn]
                now = datetime.datetime.now().strftime("%H:%M:%S")
                line = (f"[{now}] SNMP POLL {fn} ({hw_short(fn)}): "
                        f"CPU={fm.get('cpu',0):.0f}% "
                        f"MEM={fm.get('memory',0):.0f}% "
                        f"BW={fm.get('bandwidth_util',0):.0f}% "
                        f"LOSS={fm.get('packet_loss',0):.0f}% "
                        f"RTT={fm.get('latency_ms',0):.0f}ms")
                if line not in log_lines:
                    log_lines.append(line)
        log_text = "\n".join(log_lines[-30:])

    st.markdown(f'<div class="log-box">{log_text}</div>', unsafe_allow_html=True)

with metrics_col:
    if verdict and st.session_state.current_metrics:
        st.markdown(
            '<div style="font-family:Inter,sans-serif;font-size:0.83rem;'
            'font-weight:600;color:#D1D9E6;margin-bottom:6px;">SNMP Radar — Fault Node</div>',
            unsafe_allow_html=True
        )
        fn = verdict["fault_node"]
        if fn in st.session_state.current_metrics:
            fm   = st.session_state.current_metrics[fn]
            cats = ["cpu","memory","bandwidth_util","packet_loss","latency_ms"]
            labs = ["CPU","Memory","BW Util","Pkt Loss","RTT"]
            vals = [fm.get(c,0) for c in cats]
            norms = [min(100, v/20) if c=="latency_ms" else min(100,v) for c,v in zip(cats,vals)]

            fig_r = go.Figure(go.Scatterpolar(
                r=norms + [norms[0]], theta=labs + [labs[0]],
                fill="toself",
                fillcolor="rgba(248,81,73,0.12)",
                line=dict(color="#f85149", width=2),
            ))
            fig_r.update_layout(
                polar=dict(
                    bgcolor="#060A14",
                    radialaxis=dict(visible=True, range=[0,100],
                                    gridcolor="#21262D", tickcolor="#484F58",
                                    tickfont=dict(color="#484F58", family="Roboto Mono")),
                    angularaxis=dict(color="#8B949E",
                                     tickfont=dict(family="Inter, sans-serif")),
                ),
                paper_bgcolor="#060A14",
                font=dict(family="Inter, sans-serif", color="#8B949E"),
                showlegend=False, height=230,
                margin=dict(l=10,r=10,t=10,b=10),
            )
            st.plotly_chart(fig_r, use_container_width=True)
    else:
        st.markdown(
            '<div style="font-family:Inter,sans-serif;color:#3fb950;font-size:1.5rem;'
            'text-align:center;padding:30px 0;">✓ All metrics normal</div>',
            unsafe_allow_html=True
        )


# ═══════════════════════════════════════════════════════════════════════════════
# BOTTOM — LLM + RAG NOC AI ASSISTANT
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown("---")
try:
    from engines.llm_rag_engine import render_llm_chat_widget
    render_llm_chat_widget(verdict=st.session_state.verdict, provider="claude")
except ImportError:
    pass