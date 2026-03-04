"""
pages/1_AI_Analysis.py

Dashboard 1 — AI Fault Analysis
=================================
Phase 2 upgrades:
    - run_fusion() now calls _ledger_append() → incident added to ledger
    - build_network_graph() accepts incident_ledger for multi-fault colouring
    - Topology clustering: BHQ branches with >10 offline GPs → single collapsed
      pulsing-red cluster node labeled "Nx GP OFFLINE" to prevent UI clutter
    - Fault node injection badge shows live count from ledger
    - Reset now calls _ledger_clear() to wipe ledger + compat keys

Preserved from Phase 1:
    - Inter/Roboto Mono typography + #060A14 palette
    - All existing hardware labels, OSI diagnosis, edge fault panel
    - NLP scores bar chart, confidence donut, blast radius table
    - LLM+RAG assistant widget
"""

import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AI Analysis — NetFaultAI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Enterprise CSS — Inter + Roboto Mono + #060A14 palette ───────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Roboto+Mono:wght@300;400;500;600&family=Space+Grotesk:wght@400;500;600;700&display=swap');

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

/* ── Verdict / card boxes ── */
.verdict-box {
    background: linear-gradient(135deg, #0D1117 0%, #161B22 100%);
    border: 1px solid #21262D;
    border-radius: 12px;
    padding: 20px;
    font-family: 'Inter', sans-serif;
}
.hw-chip {
    display: inline-block;
    background: #1E3A5F;
    color: #7DD3FC;
    font-family: 'Roboto Mono', monospace;
    font-size: 0.75rem;
    font-weight: 500;
    padding: 3px 10px;
    border-radius: 20px;
    border: 1px solid #2563EB44;
    margin: 2px 0;
}
.badge-critical {
    background: rgba(248,81,73,0.15) !important;
    color: #f85149 !important;
    border: 1px solid rgba(248,81,73,0.4) !important;
    padding: 3px 10px !important;
    border-radius: 4px !important;
    font-size: 0.72rem !important;
    font-weight: 600 !important;
    font-family: 'Inter', sans-serif !important;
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
    text-transform: uppercase !important;
}
.fault-label {
    font-size: 1.5rem; font-weight: 700;
    color: #f85149;
    font-family: 'Inter', sans-serif;
    letter-spacing: -0.02em;
    margin: 8px 0;
}
.conf-label {
    font-size: 1.1rem; color: #FCD34D;
    font-family: 'Roboto Mono', monospace;
}
.osi-diag-panel {
    background: #0D1117;
    border: 1px solid #21262D;
    border-left: 4px solid #1f6feb;
    border-radius: 10px;
    padding: 16px 18px;
    font-family: 'Inter', sans-serif;
    font-size: 0.83rem;
    color: #8B949E;
    line-height: 1.85;
    white-space: pre-wrap;
    margin-top: 8px;
}
/* Phase 2 — cluster node legend chip */
.cluster-chip {
    display: inline-block !important;
    background: rgba(248,81,73,0.12) !important;
    border: 1px solid rgba(248,81,73,0.3) !important;
    border-radius: 4px !important;
    padding: 2px 8px !important;
    font-family: 'Roboto Mono', monospace !important;
    font-size: 0.7rem !important;
    color: #f85149 !important;
    margin-left: 6px !important;
}
/* Phase 2 — multi-fault indicator row */
.multi-fault-row {
    background: #0D1117 !important;
    border: 1px solid #21262D !important;
    border-left: 3px solid #f85149 !important;
    border-radius: 0 6px 6px 0 !important;
    padding: 6px 12px !important;
    margin-bottom: 4px !important;
    font-family: 'Roboto Mono', monospace !important;
    font-size: 0.72rem !important;
    color: #8B949E !important;
}

/* ── Button overrides — must come AFTER the broad div/span/label rule
       which would otherwise bleed #060A14 background into button internals ── */
.stButton > button {
    font-family: 'Inter', sans-serif !important;
    font-weight: 500 !important;
    font-size: 0.82rem !important;
    border-radius: 6px !important;
    border: 1px solid #30363D !important;
    background: #161B22 !important;
    background-color: #161B22 !important;
    color: #D1D9E6 !important;
    transition: all 0.15s ease !important;
}
.stButton > button:hover {
    border-color: #1f6feb !important;
    background: rgba(31,111,235,0.15) !important;
    background-color: rgba(31,111,235,0.15) !important;
    color: #58A6FF !important;
}
/* Primary (type="primary") — must be blue, not red */
.stButton > button[kind="primary"] {
    background: #1f6feb !important;
    background-color: #1f6feb !important;
    border-color: #1f6feb !important;
    color: #ffffff !important;
    font-weight: 600 !important;
}
.stButton > button[kind="primary"]:hover {
    background: #388bfd !important;
    background-color: #388bfd !important;
    border-color: #388bfd !important;
    color: #ffffff !important;
}
/* Prevent the broad span/div rule from bleeding into button child elements */
.stButton > button span,
.stButton > button div,
.stButton > button p {
    background: transparent !important;
    background-color: transparent !important;
    color: inherit !important;
}

::-webkit-scrollbar { width: 6px; }
::-webkit-scrollbar-track { background: #060A14; }
::-webkit-scrollbar-thumb { background: #21262D; border-radius: 3px; }
#MainMenu {visibility: hidden;} footer {visibility: hidden;} header {visibility: hidden;}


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
        return f"OLT (GPON Chassis) — {node_name.replace('BHQ-','')} Exchange"
    if node_name.startswith("DHQ-"):
        return f"Aggregation Router + Block Ring Node — {node_name.replace('DHQ-','')} DHQ"
    if node_name.startswith("SHQ-"):
        return "S-NOC Core Router — State HQ Puducherry"
    return node_name

def node_type_label(ntype: str) -> str:
    return {
        "shq": "S-NOC / Core Router",
        "dhq": "Aggregation Router",
        "bhq": "OLT (GPON) — Block HQ",
        "gp":  "ONT Access Point — Village GP",
    }.get(ntype, ntype.upper())

def _hw_short(node_name: str) -> str:
    if node_name.startswith("GP-"):  return "ONT + GP Switch"
    if node_name.startswith("BHQ-"): return "OLT (GPON)"
    if node_name.startswith("DHQ-"): return "Agg Router"
    if node_name.startswith("SHQ-"): return "S-NOC Core"
    return node_name


# ── Session guard ─────────────────────────────────────────────────────────────
if "G" not in st.session_state or st.session_state.G is None:
    st.warning("⏳ Loading topology… Please return to the main page first.")
    st.stop()

G            = st.session_state.G
base_metrics = st.session_state.base_metrics


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_resource
def get_engines():
    from engines.fusion       import FusionEngine
    from engines.blast_radius import BlastRadiusEngine
    fusion = FusionEngine(model_dir="models/distilbert_finetuned")
    blast  = BlastRadiusEngine(st.session_state.G)
    return fusion, blast

@st.cache_data(show_spinner=False)
def get_scenario_names():
    from engines.fault_scenarios import get_scenario_names as gsn
    return gsn()


# ── Build set of all offline GPs across all open incidents ───────────────────
def _all_offline_gps() -> set:
    """
    Return the union of affected_gp_names across all OPEN ledger incidents.
    Used by build_network_graph to colour nodes consistently.
    """
    ledger = st.session_state.get("incident_ledger", [])
    offline = set()
    for inc in ledger:
        if inc.get("status") != "OPEN":
            continue
        br = inc.get("blast_radius", {})
        for gp in br.get("affected_gp_names", []):
            offline.add(gp)
        for gp in br.get("affected_gps", []):
            offline.add(gp)
    return offline


def _all_fault_nodes() -> list:
    """Return list of (fault_node, incident_colour) for all OPEN incidents."""
    ledger  = st.session_state.get("incident_ledger", [])
    colours = ["#DC2626", "#f97316", "#d29922", "#a78bfa", "#38bdf8"]
    result  = []
    for i, inc in enumerate(inc for inc in ledger if inc.get("status") == "OPEN"):
        result.append((inc.get("fault_node"), colours[i % len(colours)]))
    return result


def build_network_graph(G, fault_node=None, incident_ledger=None):
    """
    PyVis network graph — Phase 2 upgrades:

    1. Multi-fault colouring: each incident's fault_node gets its own
       incident colour (red, orange, yellow, purple, cyan cycling).
    2. Topology clustering: for each BHQ branch, if the number of offline
       GP descendants exceeds _CLUSTER_THRESHOLD (10), the individual GP
       nodes are suppressed and replaced with a single pulsing cluster node
       labeled "Nx GP OFFLINE" to avoid visual clutter under storm scenarios.
    3. Offline GPs (not clustered) are coloured #DC2626 (alarm red).
    """
    _CLUSTER_THRESHOLD = 10   # GPs offline under one BHQ before clustering

    try:
        from pyvis.network import Network
    except ImportError:
        return None

    ledger         = incident_ledger or st.session_state.get("incident_ledger", [])
    open_incidents = [i for i in ledger if i.get("status") == "OPEN"]
    all_fault_nodes_set = {i.get("fault_node") for i in open_incidents if i.get("fault_node")}
    all_offline_gps     = _all_offline_gps()

    # Build fault-node → colour map (first incident = red, etc.)
    inc_colours = ["#DC2626", "#f97316", "#d29922", "#a78bfa", "#38bdf8"]
    fault_node_colour = {}
    for idx, inc in enumerate(open_incidents):
        fn = inc.get("fault_node")
        if fn:
            fault_node_colour[fn] = inc_colours[idx % len(inc_colours)]

    # ── Compute BHQ branches that need clustering ─────────────────────────
    import networkx as nx
    clustered_bhqs = {}   # bhq_node → count of offline GPs (if > threshold)
    gps_to_suppress = set()

    for node in G.nodes():
        if G.nodes[node].get("type") != "bhq":
            continue
        try:
            desc     = nx.descendants(G, node)
            off_gps  = [d for d in desc
                        if G.nodes[d].get("type") == "gp"
                        and (G.nodes[d].get("gp_name", d) in all_offline_gps
                             or d in all_offline_gps)]
            if len(off_gps) > _CLUSTER_THRESHOLD:
                clustered_bhqs[node] = len(off_gps)
                gps_to_suppress.update(off_gps)
        except Exception:
            pass

    net = Network(
        height="520px", width="100%",
        bgcolor="#060A14", font_color="#D1D9E6",
        directed=True,
    )
    net.barnes_hut(gravity=-3500, central_gravity=0.15,
                   spring_length=220, spring_strength=0.03, damping=0.09)

    type_colours = {
        "shq": "#7C3AED",
        "dhq": "#1f6feb",
        "bhq": "#D97706",
        "gp":  "#059669",
    }
    type_sizes = {"shq": 38, "dhq": 30, "bhq": 24, "gp": 10}

    added_nodes = set()

    for node in G.nodes():
        ndata = G.nodes[node]
        ntype = ndata.get("type", "gp")

        # ── Skip individual GPs that are absorbed into a cluster ──────────
        if node in gps_to_suppress:
            continue

        colour = type_colours.get(ntype, "#888")
        size   = type_sizes.get(ntype, 10)

        # Node label
        if ntype == "gp":
            label = ndata.get("gp_name", node.replace("GP-","").replace("_"," "))
        elif ntype == "bhq":
            label = f"OLT\n{node.replace('BHQ-','')}"
        elif ntype == "dhq":
            label = f"Agg Rtr\n{node.replace('DHQ-','')}"
        else:
            label = "S-NOC\nCore"

        # ── Fault node colouring (per-incident colour) ────────────────────
        if node in fault_node_colour:
            colour = fault_node_colour[node]
            size   = 46
        elif ntype == "gp" and (node in all_offline_gps
                                or ndata.get("gp_name","") in all_offline_gps):
            colour = "#DC2626"
            size   = 14

        # ── BHQ cluster overlay — add pulsing cluster node ────────────────
        cluster_label_extra = ""
        if node in clustered_bhqs:
            n_off = clustered_bhqs[node]
            cluster_label_extra = f"\n⚡{n_off}× GP OFFLINE"
            colour = "#DC2626"
            size   = max(size, 32)

        title = (
            f"<div style='font-family:Inter,sans-serif;min-width:200px'>"
            f"<b style='color:#f85149'>{node}</b><br>"
            f"<b>Hardware:</b> {hw_label(node)}<br>"
            f"<b>Type:</b> {node_type_label(ntype)}<br>"
            f"<b>Downstream Customers:</b> {ndata.get('customers', 0)}"
            + (f"<br><b style='color:#DC2626'>⚡ FAULT NODE</b>" if node in all_fault_nodes_set else "")
            + (f"<br><b style='color:#f97316'>⚡ {clustered_bhqs[node]}× GPs OFFLINE (CLUSTERED)</b>"
               if node in clustered_bhqs else "")
            + f"</div>"
        )

        net.add_node(
            node,
            label=label + cluster_label_extra,
            color=colour,
            size=size,
            title=title,
            font={"size": 8 if (ntype == "gp" and node not in fault_node_colour) else 11,
                  "color": "#fff",
                  "face": "Inter, sans-serif"},
        )
        added_nodes.add(node)

    # ── Add cluster placeholder nodes ─────────────────────────────────────
    for bhq_node, n_offline in clustered_bhqs.items():
        cluster_id = f"__CLUSTER_{bhq_node}__"
        cluster_label = f"{n_offline}×\nGP OFFLINE"
        net.add_node(
            cluster_id,
            label=cluster_label,
            color="#DC2626",
            size=28,
            shape="ellipse",
            title=(f"<div style='font-family:Inter,sans-serif'>"
                   f"<b style='color:#f85149'>Clustered Outage</b><br>"
                   f"{n_offline} GP nodes offline under {bhq_node}<br>"
                   f"Threshold exceeded ({_CLUSTER_THRESHOLD}+) — grouped for clarity"
                   f"</div>"),
            font={"size": 10, "color": "#FCA5A5", "face": "Inter, sans-serif"},
        )
        net.add_edge(bhq_node, cluster_id,
                     color="#DC262666", width=2.5, dashes=True,
                     title=f"{n_offline} offline ONTs grouped")
        added_nodes.add(cluster_id)

    # ── Edges ──────────────────────────────────────────────────────────────
    for u, v, edata in G.edges(data=True):
        if u not in added_nodes or v not in added_nodes:
            continue
        link_type = edata.get("link_type", "fiber")
        bw        = edata.get("bandwidth_gbps", 0)

        # Edge colour: fault-link if either end is a fault node
        if u in all_fault_nodes_set or v in all_fault_nodes_set:
            colour = "#DC262655"
            width  = 2.5
        elif u in all_offline_gps or v in all_offline_gps:
            colour = "#f9731655"
            width  = 1.5
        else:
            colour = "#21262D"
            width  = 1.2

        u_type     = G.nodes[u].get("type","gp")
        v_type     = G.nodes[v].get("type","gp")
        link_label = f"{bw}G" if (u_type in ("shq","dhq") and v_type in ("dhq","bhq")) else ""

        net.add_edge(u, v, color=colour, width=width,
                     title=f"{link_type} | {bw} Gbps", label=link_label)

    return net.generate_html()


def run_fusion(scenario_name):
    """
    Run the full AI pipeline for a scenario.
    Phase 2: appends result to incident_ledger via _ledger_append().
    Backward-compat keys (verdict, fault_active, active_scenario) are
    kept current by _ledger_append() automatically.
    """
    from engines.fault_scenarios import SCENARIOS, inject_fault
    from graph.topology_builder  import get_node_metrics

    # Import ledger helper from main (available via session state context)
    # We define a local fallback in case main.py helpers aren't importable
    def _local_ledger_append(v):
        import uuid
        from datetime import datetime
        v["incident_id"] = str(uuid.uuid4())[:8].upper()
        v["created_at"]  = datetime.now().isoformat()
        v["created_ts"]  = datetime.now()
        v["status"]      = "OPEN"
        if "incident_ledger" not in st.session_state:
            st.session_state.incident_ledger = []
        st.session_state.incident_ledger.append(v)
        if len(st.session_state.incident_ledger) > 20:
            st.session_state.incident_ledger = st.session_state.incident_ledger[-20:]
        st.session_state.verdict         = v
        st.session_state.fault_active    = True
        st.session_state.active_scenario = v.get("fault_type", scenario_name)
        return v

    fusion, blast = get_engines()
    scenario      = SCENARIOS[scenario_name]
    metrics       = get_node_metrics(G)
    metrics, _    = inject_fault(scenario_name, G, metrics)

    verdict = fusion.run(
        syslog   = scenario["syslog"],
        metrics  = metrics,
        G        = G,
        scenario = scenario,
    )

    try:
        br_report = blast.calculate(scenario["fault_node"])
        verdict["blast_radius"]["geographical_radius_km"] = br_report.get("geographical_radius_km", 0)
        verdict["blast_radius"]["affected_area_km2"]      = br_report.get("affected_area_km2", 0)
        verdict["blast_radius"]["affected_villages"]      = br_report.get("affected_villages", [])
        verdict["blast_radius"]["alternate_olts"]         = br_report.get("alternate_olts", [])
    except Exception:
        pass

    # Populate affected_gps key for page 3 customer lookup
    br = verdict["blast_radius"]
    if not br.get("affected_gps"):
        gp_names = br.get("affected_gp_names", [])
        if not gp_names:
            villages = br.get("affected_villages", [])
            gp_names = [f"GP-{v}" for v in villages]
        br["affected_gps"] = gp_names

    st.session_state.current_metrics = metrics

    # ── Phase 2: push to incident ledger ──────────────────────────────────
    try:
        # Try to use main.py's _ledger_append if it's in scope
        import importlib, sys as _sys
        if "main" in _sys.modules:
            _sys.modules["main"]._ledger_append(verdict)
        else:
            _local_ledger_append(verdict)
    except Exception:
        _local_ledger_append(verdict)

    _append_log(f"[INJECT #{verdict.get('incident_id','?')}] {scenario_name} → {scenario['fault_node']}")
    _append_log(f"[NLP]    {verdict['fault_type']} — {verdict['nlp']['confidence']:.0%} ({verdict['nlp']['method']})")
    _append_log(f"[FUSION] Conf: {verdict['unified_confidence']:.0%}  OSI L{verdict['osi_layer']} {verdict['osi_name']}")
    _append_log(f"[TICKET] {verdict['ticket_id']} → {verdict['ticket']['type']}")


def _append_log(line):
    st.session_state.log_stream.append(line)
    if len(st.session_state.log_stream) > 40:
        st.session_state.log_stream = st.session_state.log_stream[-40:]


# ═══════════════════════════════════════════════════════════════════════════════
# PAGE HEADER
# ═══════════════════════════════════════════════════════════════════════════════

open_incidents = [i for i in st.session_state.get("incident_ledger",[])
                  if i.get("status") == "OPEN"]
n_open = len(open_incidents)

st.markdown(
    '<div style="border-bottom:1px solid #21262D;padding-bottom:16px;margin-bottom:16px;">'
    '<h2 style="margin:0;font-family:Inter,sans-serif;color:#D1D9E6;">🧠 AI Fault Analysis</h2>'
    '<p style="margin:4px 0 0;color:#484F58;font-family:Inter,sans-serif;font-size:0.9rem;">'
    'TANFINET BharatNet — AI-powered real-time fault diagnosis &amp; OSI analysis'
    + (f' &nbsp;|&nbsp; <span style="color:#f85149;font-weight:600;">⚡ {n_open} concurrent incident{"s" if n_open!=1 else ""} active</span>' if n_open else "")
    + '</p></div>',
    unsafe_allow_html=True
)


# ═══════════════════════════════════════════════════════════════════════════════
# ROW 1 — SCENARIO SELECTOR + LEDGER SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════

scenario_names = get_scenario_names()
ctrl1, ctrl2, ctrl3, ctrl4 = st.columns([3.5, 1.2, 1.2, 1.2])

with ctrl1:
    selected = st.selectbox(
        "Select Fault Scenario",
        options=scenario_names, index=0,
        help="Each scenario injects a real TANFINET fault type at a specific BharatNet node",
    )
with ctrl2:
    inject_clicked = st.button("⚡ Inject Fault", use_container_width=True, type="primary")
with ctrl3:
    reset_clicked = st.button("🔄 Clear All Faults", use_container_width=True)
with ctrl4:
    if n_open == 0:
        st.markdown('<div style="padding:6px"><span class="badge-ok">🟢 NORMAL</span></div>',
                    unsafe_allow_html=True)
    elif n_open == 1:
        st.markdown('<div style="padding:6px"><span class="badge-critical">🔴 1 FAULT</span></div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div style="padding:6px"><span class="badge-critical">🔴 {n_open} FAULTS</span></div>',
                    unsafe_allow_html=True)

if inject_clicked:
    with st.spinner(f"Running AI pipeline for '{selected}'…"):
        run_fusion(selected)
    st.rerun()

if reset_clicked:
    # Phase 2: clear the full ledger
    st.session_state.incident_ledger    = []
    st.session_state.fault_active       = False
    st.session_state.active_scenario    = None
    st.session_state.verdict            = None
    st.session_state.active_incident_id = None
    st.session_state.current_metrics    = dict(base_metrics)
    st.session_state.log_stream         = []
    st.rerun()

# ── Phase 2: active incident strip (below controls) ─────────────────────────
if n_open > 1:
    st.markdown(
        f'<div style="margin:6px 0 10px;padding:8px 12px;background:#0D1117;'
        f'border:1px solid #21262D;border-left:3px solid #f97316;border-radius:0 6px 6px 0;">'
        f'<span style="font-family:Roboto Mono,monospace;font-size:0.72rem;color:#8B949E;">'
        f'⚡ MULTI-FAULT MODE — {n_open} concurrent incidents in ledger. '
        f'Topology clustering active for branches with &gt;10 offline GPs.'
        f'</span></div>',
        unsafe_allow_html=True
    )

st.markdown("---")


# ═══════════════════════════════════════════════════════════════════════════════
# ROW 2 — NETWORK GRAPH  |  AI VERDICT
# ═══════════════════════════════════════════════════════════════════════════════

graph_col, verdict_col = st.columns([6, 4])

with graph_col:
    st.markdown("#### 🗺 BharatNet Network Topology — Puducherry Phase-I")

    # Phase 2: show most-recent fault_node + multi-fault context
    fault_node = st.session_state.verdict.get("fault_node") if st.session_state.verdict else None

    # Legend
    legend_extra = ""
    if n_open > 1:
        legend_extra = '<span style="color:#f85149;">⚡ Cluster</span>'
    st.markdown(
        '<div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:8px;'
        'font-family:Inter,sans-serif;font-size:0.8rem;">'
        '<span>🟣 S-NOC Core</span>'
        '<span>🔵 Agg Router</span>'
        '<span>🟠 OLT/GPON</span>'
        '<span>🟢 ONT/GP</span>'
        '<span>🔴 Fault Node</span>'
        + (f'<span class="cluster-chip">Nx GP OFFLINE = cluster</span>' if n_open > 0 else "")
        + '</div>',
        unsafe_allow_html=True
    )

    html = build_network_graph(G, fault_node=fault_node,
                               incident_ledger=st.session_state.get("incident_ledger", []))
    if html:
        components.html(html, height=520, scrolling=False)
    else:
        st.info("PyVis not available — pip install pyvis")


with verdict_col:
    st.markdown("#### 🤖 AI Diagnosis Verdict")
    verdict = st.session_state.verdict

    if verdict is None:
        st.markdown("""
        <div class="verdict-box" style="text-align:center;padding:50px 20px;">
            <div style="font-size:2.5rem;margin-bottom:12px;">🎯</div>
            <div style="color:#484F58;font-family:Inter,sans-serif;font-size:0.9rem;">
                No active fault.<br>Select a scenario and click<br>
                <b style="color:#58A6FF">⚡ Inject Fault</b> to begin.
            </div>
        </div>
        """, unsafe_allow_html=True)
    else:
        priority    = verdict["ticket"].get("priority", "HIGH")
        badge_class = "badge-critical" if priority == "CRITICAL" else "badge-high"
        inc_id      = verdict.get("incident_id", "")

        st.markdown(f'<span class="{badge_class}">{priority}</span>', unsafe_allow_html=True)
        if inc_id:
            st.markdown(
                f'<span style="font-family:Roboto Mono,monospace;font-size:0.72rem;'
                f'color:#484F58;margin-left:8px;">#{inc_id}</span>',
                unsafe_allow_html=True
            )
        st.markdown(f'<div class="fault-label">⚡ {verdict["fault_type"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="conf-label">Confidence: {verdict["unified_confidence"]:.0%}</div>',
                    unsafe_allow_html=True)

        fn = verdict["fault_node"]
        st.markdown(f'<span class="hw-chip">🔧 {hw_label(fn)}</span>', unsafe_allow_html=True)
        st.markdown("---")

        m1, m2, m3 = st.columns(3)
        m1.metric("NLP",       f"{verdict['nlp']['confidence']:.0%}",    delta=verdict['nlp']['method'])
        m2.metric("Anomaly",   f"{verdict['anomaly']['confidence']:.0%}", delta=verdict['anomaly']['severity'])
        m3.metric("OSI Layer", f"L{verdict['osi_layer']}",               delta=verdict['osi_name'])

        st.markdown("---")
        scenario_loc = verdict.get("scenario_location","")
        st.markdown(f"**Fault Node:** `{fn}`")
        if scenario_loc:
            st.markdown(f"**Location:** {scenario_loc}")
        st.markdown(f"**Ticket:** `{verdict['ticket_id']}`")
        st.markdown(f"**Team:** {verdict['ticket'].get('assignment','N/A')}")
        st.markdown("---")

        st.markdown("**NLP Class Scores**")
        scores = verdict["nlp"].get("all_scores", {})
        if scores:
            fig_scores = go.Figure(go.Bar(
                x=list(scores.values()),
                y=list(scores.keys()),
                orientation="h",
                marker_color=["#DC2626" if k == verdict["fault_type"] else "#161B22"
                               for k in scores.keys()],
                marker_line_color=["#f85149" if k == verdict["fault_type"] else "#21262D"
                                    for k in scores.keys()],
                marker_line_width=1,
                text=[f"{v:.0%}" for v in scores.values()],
                textposition="outside",
                textfont=dict(family="Roboto Mono, monospace", size=10, color="#8B949E"),
            ))
            fig_scores.update_layout(
                height=230, margin=dict(l=0,r=50,t=5,b=5),
                paper_bgcolor="#060A14", plot_bgcolor="#060A14",
                font=dict(family="Inter, sans-serif", color="#8B949E", size=10),
                xaxis=dict(range=[0,1.15], showgrid=False, color="#484F58", tickformat=".0%"),
                yaxis=dict(color="#D1D9E6", tickfont=dict(family="Inter, sans-serif")),
            )
            st.plotly_chart(fig_scores, use_container_width=True)

        st.markdown("**Pipeline Stages**")
        stages = verdict.get("stages", {})
        for stage_name, stage in stages.items():
            icon = "✅" if stage.get("status") == "complete" else "⏳"
            desc = stage.get("description","")[:65]
            st.markdown(
                f'<div style="font-family:Inter,sans-serif;font-size:0.8rem;'
                f'color:#484F58;padding:2px 0">{icon} <b style="color:#8B949E">'
                f'{stage_name}</b>: {desc}…</div>',
                unsafe_allow_html=True
            )
        st.caption(f"⚡ Pipeline: {verdict.get('elapsed_ms',0):.1f} ms")


st.markdown("---")


# ═══════════════════════════════════════════════════════════════════════════════
# ROW 3 — BLAST RADIUS TABLE  |  CONFIDENCE CHART
# ═══════════════════════════════════════════════════════════════════════════════

blast_col, conf_col = st.columns([5, 5])

with blast_col:
    st.markdown("#### 💥 Blast Radius — Customer Impact")

    if verdict is None:
        st.info("No active fault. Inject a scenario to see customer impact.")
    else:
        br       = verdict.get("blast_radius", {})
        total    = br.get("total_gps_affected", 0)
        radius   = br.get("geographical_radius_km", 0)
        area     = br.get("affected_area_km2", 0)
        villages = br.get("affected_villages", [])
        alt_olts = br.get("alternate_olts", [])

        bc1, bc2, bc3 = st.columns(3)
        bc1.metric("ONTs / GPs Affected", total)
        bc2.metric("Radius (km)", f"{radius:.1f}")
        bc3.metric("Area (km²)",  f"{area:.0f}")

        ranked = br.get("ranked_remediation", [])
        if ranked:
            st.markdown("**Remediation Priority Order**")
            table_rows = []
            for r in ranked:
                sev  = r.get("severity","")
                badge = "🔴" if sev=="CRITICAL" else ("🟠" if sev=="HIGH" else "🟡")
                table_rows.append({
                    "Priority": f"#{r['priority']}",
                    "Segment":  r["segment"],
                    "Hardware": _hw_short(r["segment"]),
                    "ONTs":     r["customers_affected"],
                    "Dist km":  f"{r.get('distance_km',0):.1f}",
                    "Backup":   "✓ Yes" if r["has_alternate_path"] else "✗ None",
                    "Severity": f"{badge} {sev}",
                    "Action":   r.get("action","Investigate and remediate fault segment."),
                })
            st.dataframe(
                table_rows,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Action":   st.column_config.TextColumn("Remediation Action", width="large"),
                    "Hardware": st.column_config.TextColumn("Device Type", width="medium"),
                },
            )

        if villages:
            st.markdown(f"**Affected Villages — ONT Endpoints ({len(villages)} total)**")
            village_str = " • ".join(villages[:15])
            if len(villages) > 15:
                village_str += f"  (+{len(villages)-15} more)"
            st.markdown(
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.75rem;'
                f'color:#484F58;line-height:1.8;">{village_str}</div>',
                unsafe_allow_html=True
            )

        if alt_olts:
            st.markdown("**Nearest Alternate OLTs**")
            for alt in alt_olts:
                dist = alt.get("distance_km", 0)
                note = "✓ Practical" if dist < 20 else "⚠ Too far"
                st.markdown(
                    f'<div style="font-family:Roboto Mono,monospace;font-size:0.78rem;'
                    f'color:#8B949E;padding:2px 0;">'
                    f'• <b style="color:#58A6FF">{alt["olt_name"]}</b> — '
                    f'{dist:.1f} km — {alt.get("location","")} '
                    f'<span style="color:{"#3fb950" if dist<20 else "#d29922"}">{note}</span>'
                    f'</div>',
                    unsafe_allow_html=True
                )


with conf_col:
    st.markdown("#### 📊 Confidence Breakdown")

    if verdict is None:
        st.info("No active fault.")
    else:
        cb     = verdict.get("confidence_breakdown", {})
        labels = ["NLP (40%)", "Anomaly (40%)", "Context (20%)"]
        values = [cb.get("nlp_weighted",0), cb.get("anomaly_weighted",0), cb.get("context_weighted",0)]
        colours = ["#1f6feb", "#D97706", "#059669"]

        fig_donut = go.Figure(go.Pie(
            labels=labels, values=values, hole=0.62,
            marker_colors=colours,
            textinfo="label+percent",
            textfont=dict(family="Inter, sans-serif", size=10, color="#D1D9E6"),
            hovertemplate="%{label}: %{value:.3f}<extra></extra>",
        ))
        fig_donut.add_annotation(
            text=f"{verdict['unified_confidence']:.0%}",
            x=0.5, y=0.5,
            font=dict(size=28, color="#FCD34D", family="Inter, sans-serif"),
            showarrow=False,
        )
        fig_donut.update_layout(
            height=265, paper_bgcolor="#060A14",
            font=dict(family="Inter, sans-serif", color="#8B949E"),
            legend=dict(font=dict(family="Inter, sans-serif", color="#8B949E")),
            margin=dict(l=0,r=0,t=10,b=0),
        )
        st.plotly_chart(fig_donut, use_container_width=True)

        if cb.get("penalty_applied"):
            st.warning("⚠ Disagreement penalty −15%: NLP and Anomaly engines disagree on fault node")

        if st.session_state.current_metrics and verdict["fault_node"] in st.session_state.current_metrics:
            st.markdown("**Live SNMP Metrics — Fault Node**")
            fm = st.session_state.current_metrics[verdict["fault_node"]]
            thresholds   = {"cpu":80,"memory":85,"bandwidth_util":90,"packet_loss":10,"latency_ms":100}
            display_names = {"cpu":"CPU","memory":"Memory","bandwidth_util":"BW Util",
                             "packet_loss":"Pkt Loss","latency_ms":"RTT Latency"}
            for metric, val in fm.items():
                thresh  = thresholds.get(metric, 80)
                colour  = "#DC2626" if val > thresh else "#3fb950"
                unit    = "ms" if metric == "latency_ms" else "%"
                bar_val = min(100, val if metric != "latency_ms" else val / 20)
                dname   = display_names.get(metric, metric)
                st.markdown(
                    f'<div style="font-family:Roboto Mono,monospace;font-size:0.75rem;'
                    f'display:flex;justify-content:space-between;margin-bottom:2px;">'
                    f'<span style="color:#484F58">{dname}</span>'
                    f'<span style="color:{colour};font-weight:600">{val}{unit}</span>'
                    f'</div>',
                    unsafe_allow_html=True
                )
                st.progress(int(min(100, bar_val)) / 100)

        st.markdown("---")
        st.markdown("**🔬 OSI Layer Diagnosis**")
        osi_diag = verdict.get("osi_diagnosis","")
        if osi_diag:
            st.markdown(f'<div class="osi-diag-panel">{osi_diag}</div>', unsafe_allow_html=True)

        checklist = verdict.get("osi_checklist", [])
        if checklist:
            st.markdown("**📋 Remediation Steps**")
            for i, step in enumerate(checklist, 1):
                st.markdown(
                    f'<div style="font-family:Inter,sans-serif;font-size:0.82rem;'
                    f'color:#8B949E;padding:3px 0 3px 12px;border-left:2px solid #21262D;">'
                    f'<span style="color:#1f6feb;font-weight:600">{i}.</span> {step}'
                    f'</div>',
                    unsafe_allow_html=True
                )

        edge = verdict.get("edge_fault", {})
        if edge:
            pat_key   = edge.get("pattern","")
            diagnosis = edge.get("diagnosis","")
            boost     = edge.get("boost", 0)
            PAT_ICONS = {
                "silent_failure": ("🔇","Silent Failure — Last Mile","#f85149"),
                "dying_gasp":     ("💀","Dying Gasp — Power Failure", "#d29922"),
                "rogue_ont":      ("🔥","Rogue ONT — Optical Saturated","#d29922"),
            }
            icon, pat_label, pat_color = PAT_ICONS.get(pat_key, ("⚡", pat_key.replace("_"," ").title(), "#8B949E"))
            st.markdown(
                f'<div style="background:rgba(248,81,73,0.06);border:1px solid rgba(248,81,73,0.2);'
                f'border-left:3px solid {pat_color};border-radius:0 8px 8px 0;'
                f'padding:12px 14px;margin-top:10px;font-family:Inter,sans-serif;">'
                f'<div style="font-size:0.7rem;color:#484F58;font-weight:600;letter-spacing:0.06em;'
                f'text-transform:uppercase;margin-bottom:5px;">⚡ Edge Fault Intelligence</div>'
                f'<div style="font-size:0.9rem;font-weight:700;color:{pat_color};margin-bottom:4px;">'
                f'{icon} {pat_label}</div>'
                f'<div style="font-size:0.78rem;color:#8B949E;line-height:1.6;">{diagnosis}</div>'
                f'<div style="font-family:Roboto Mono,monospace;font-size:0.68rem;color:#484F58;'
                f'margin-top:6px;">confidence boost: +{boost:.0%}</div>'
                f'</div>',
                unsafe_allow_html=True
            )


# ═══════════════════════════════════════════════════════════════════════════════
# ROW 4 — SYSLOG EVIDENCE
# ═══════════════════════════════════════════════════════════════════════════════

if verdict:
    st.markdown("---")
    st.markdown("#### 📋 Syslog Evidence (NLP Engine Input)")
    st.code(verdict.get("syslog_input",""), language="text")

# ═══════════════════════════════════════════════════════════════════════════════
# ROW 5 — LLM + RAG NOC AI ASSISTANT
# ═══════════════════════════════════════════════════════════════════════════════

try:
    from engines.llm_rag_engine import render_llm_chat_widget
    render_llm_chat_widget(verdict=st.session_state.verdict, provider="claude")
except ImportError:
    pass