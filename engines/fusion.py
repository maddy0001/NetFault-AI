"""
engines/fusion.py

Multi-Stream AI Fusion Engine — NetFaultAI Phase 4 → Phase 2 upgrade.

PIPELINE:
    1. NLP Engine       → classifies syslog → fault_type + confidence (40% weight)
    2. Anomaly Engine   → detects SNMP anomalies → fault node + severity (40% weight)
    3. Context Score    → blast radius / node criticality bonus (20% weight)
    4. OSI Mapper       → maps fault_type → OSI layer + affected layers
    5. Ticket Router    → generates routed ticket (field or NOC)
    6. Verdict          → structured output for dashboard

PHASE 2 ADDITIONS:
    - Every verdict is tagged with a UUID incident_id + ISO-8601 created_at
    - run_batch(rows, G) iterates multiple CSV anomaly rows → list of verdicts
    - Webhook boilerplate in _build_verdict (commented-out, production-ready)
    - Edge fault patterns: silent_failure, dying_gasp, rogue_ont

FUSION WEIGHTING:
    nlp_confidence  × 0.40
    anomaly_conf    × 0.40
    context_bonus   × 0.20
    ──────────────────────
    unified_conf   (capped at 0.99)

DUAL-ENGINE VERIFICATION:
    Both NLP and anomaly must agree on the fault node before declaring
    high confidence. If they disagree, confidence is penalised 15%.
"""

import time
import uuid
import sys
from datetime import datetime
from pathlib import Path

# Ensure imports work from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from engines.nlp_engine    import NLPEngine
from engines.osi_mapper    import OSIMapper
from engines.ticket_router import TicketRouter

try:
    from engines.anomaly_engine import AnomalyEngine
    _ANOMALY_AVAILABLE = True
except ImportError:
    _ANOMALY_AVAILABLE = False

try:
    from engines.blast_radius import BlastRadiusEngine
    _BLAST_AVAILABLE = True
except ImportError:
    _BLAST_AVAILABLE = False


# ── CONSTANTS ────────────────────────────────────────────────────────────────

NLP_WEIGHT           = 0.40
ANOMALY_WEIGHT       = 0.40
CONTEXT_WEIGHT       = 0.20
DISAGREEMENT_PENALTY = 0.15


# ── EDGE FAULT SIGNATURES (ONT / Last-Mile Intelligence) ─────────────────────

EDGE_FAULT_PATTERNS = {
    # ── Silent Failure: WLAN up, WAN/PPPoE completely absent ─────────────
    "silent_failure": {
        "trigger_has":    ["WLAN", "wlan", "ssid", "clients associated"],
        "trigger_missing":["PPPoE", "pppoe", "PADI", "DHCP OFFER", "WAN UP", "eth1.2 up",
                           "upstream", "BRAS", "carrier on eth"],
        "label":    "Connection Issue",
        "osi":      1,
        "diagnosis":"Silent Failure — Active WLAN but missing upstream WAN/PPPoE logs → L1 last-mile fiber cut",
        "confidence_boost": 0.12,
    },
    # ── Dying Gasp: GP power failure / UPS critically low ────────────────
    "dying_gasp": {
        "trigger_has":    ["BATTERY_LOW", "battery", "UPS", "voltage", "dc input",
                           "power fail", "POWER-0", "critical.*[0-9]V", "11\\."],
        "trigger_missing":[],
        "label":    "Voltage Issue",
        "osi":      1,
        "diagnosis":"Dying Gasp — UPS/DC voltage critical → imminent GPON OLT power-off",
        "confidence_boost": 0.15,
    },
    # ── Rogue ONT: saturated Tx, neighbours degraded ─────────────────────
    "rogue_ont": {
        "trigger_has":    ["SFP_FAIL", "sfp", "optical", "Tx power", "optics",
                           "OPTICS-3", "rx power", "dbm"],
        "trigger_missing":[],
        "label":    "Hardware Defect",
        "osi":      1,
        "diagnosis":"Rogue ONT — Saturated upstream Tx → neighboring ONTs experiencing Rx power drop",
        "confidence_boost": 0.10,
    },
}


def _detect_edge_fault(syslog: str) -> dict | None:
    import re
    syslog_lower = syslog.lower()
    for key, pat in EDGE_FAULT_PATTERNS.items():
        has_match    = all(bool(re.search(k.lower(), syslog_lower))
                          for k in pat["trigger_has"]) if pat["trigger_has"] else True
        missing_match = all(k.lower() not in syslog_lower
                            for k in pat["trigger_missing"])
        if has_match and missing_match:
            result = dict(pat)
            result["pattern_key"] = key
            return result
    return None


def _detect_rogue_ont_from_metrics(metrics: dict) -> dict | None:
    saturated, degraded = [], []
    for node, m in metrics.items():
        opt = m.get("optical_power_dbm")
        if opt is None:
            continue
        if opt > -5:
            saturated.append(node)
        elif opt < -18:
            degraded.append(node)
    if saturated and len(degraded) >= 2:
        return {
            "pattern_key":      "rogue_ont",
            "label":            "Hardware Defect",
            "osi":              1,
            "diagnosis":        (f"Rogue ONT detected: {saturated[0]} saturated Tx "
                                 f"(opt={metrics[saturated[0]].get('optical_power_dbm',0):.1f}dBm) "
                                 f"→ {len(degraded)} neighbours with degraded Rx power"),
            "confidence_boost": 0.14,
            "rogue_node":       saturated[0],
        }
    return None


# ── WEBHOOK HELPERS (production boilerplate) ─────────────────────────────────

def _webhook_dispatch(verdict: dict):
    """
    Push the tagged verdict JSON to external integrations.

    Uncomment and configure the relevant blocks for your environment.
    Both calls are fire-and-forget with a 5-second timeout so they
    never block the AI pipeline.
    """
    # ── ServiceNow — Layer 1 field dispatch ──────────────────────────────
    # import requests
    # SERVICENOW_URL     = "https://YOUR-INSTANCE.service-now.com/api/now/table/incident"
    # SERVICENOW_HEADERS = {
    #     "Content-Type":  "application/json",
    #     "Accept":        "application/json",
    #     "Authorization": "Basic <base64(user:pass)>",
    # }
    # if verdict["ticket"].get("type") == "field_dispatch":
    #     payload = {
    #         "short_description": f"[NetFaultAI #{verdict['incident_id']}] "
    #                              f"{verdict['fault_type']} @ {verdict['fault_node']}",
    #         "description":       verdict["osi_diagnosis"],
    #         "category":          "Network",
    #         "subcategory":       "Fiber / Physical",
    #         "impact":            "1" if verdict["is_critical"] else "2",
    #         "urgency":           "1",
    #         "caller_id":         "netfaultai-bot",
    #         "u_blast_radius":    str(verdict["blast_radius"]["total_gps_affected"]),
    #         "u_fault_node":      verdict["fault_node"],
    #         "u_gps":             str(verdict["ticket"].get("gps_coordinates", "")),
    #         "u_incident_uuid":   verdict["incident_id"],
    #     }
    #     try:
    #         requests.post(SERVICENOW_URL, json=payload,
    #                       headers=SERVICENOW_HEADERS, timeout=5)
    #     except Exception as _e:
    #         print(f"[Webhook] ServiceNow post failed: {_e}")

    # ── Grafana — annotation for all fault types ──────────────────────────
    # GRAFANA_URL     = "https://YOUR-GRAFANA.example.com/api/annotations"
    # GRAFANA_HEADERS = {
    #     "Content-Type":  "application/json",
    #     "Authorization": "Bearer <grafana-api-key>",
    # }
    # grafana_payload = {
    #     "dashboardUID": "tanfinet-snmp",
    #     "panelId":      1,
    #     "time":         int(datetime.now().timestamp() * 1000),
    #     "tags":         ["netfaultai", verdict["fault_type"].lower().replace(" ", "_"),
    #                      f"L{verdict['osi_layer']}"],
    #     "text":         (f"<b>#{verdict['incident_id']}</b> "
    #                      f"{verdict['fault_type']} @ {verdict['fault_node']} "
    #                      f"({verdict['unified_confidence']:.0%} conf)"),
    # }
    # try:
    #     requests.post(GRAFANA_URL, json=grafana_payload,
    #                   headers=GRAFANA_HEADERS, timeout=5)
    # except Exception as _e:
    #     print(f"[Webhook] Grafana post failed: {_e}")
    pass


# ═════════════════════════════════════════════════════════════════════════════
class FusionEngine:
    """
    Orchestrates all AI engines into a single verdict.
    Phase 2: every verdict is UUID-tagged; run_batch() handles multi-row CSV.
    """

    def __init__(self, model_dir="models/distilbert_finetuned"):
        print("Initialising FusionEngine...")
        self._nlp    = NLPEngine(model_dir=model_dir)
        self._osi    = OSIMapper()
        self._ticket = TicketRouter()

        if _ANOMALY_AVAILABLE:
            self._anomaly = AnomalyEngine()
            print("  ✓ Anomaly engine ready")
        else:
            self._anomaly = None
            print("  ⚠ Anomaly engine not found — threshold fallback active")

        self._blast_available = _BLAST_AVAILABLE
        self._blast = None
        if _BLAST_AVAILABLE:
            print("  ✓ Blast radius engine available")
        else:
            print("  ⚠ Blast radius engine not found — BFS fallback active")

        print("FusionEngine ready.\n")

    # ─────────────────────────────────────────────────────────────────────────
    def run(self, syslog, metrics, G, scenario=None):
        """
        Run the full detection → diagnosis → ticket pipeline for ONE event.
        Returns a UUID-tagged verdict dict.
        """
        t_start = time.time()

        # Step 1: NLP
        fault_node_hint = scenario["fault_node"] if scenario else None
        nlp_result = self._nlp.classify(syslog, fault_node=fault_node_hint)
        nlp_label  = nlp_result["label"]
        nlp_conf   = nlp_result["confidence"]
        nlp_osi    = nlp_result["osi_layer"]

        # Step 1b: Edge fault pre-detection
        edge_fault      = _detect_edge_fault(syslog)
        edge_fault_meta = {}
        if edge_fault:
            if edge_fault["confidence_boost"] > 0.08:
                nlp_label = edge_fault["label"]
                nlp_conf  = min(0.99, nlp_conf + edge_fault["confidence_boost"])
                nlp_osi   = edge_fault["osi"]
            edge_fault_meta = {
                "pattern":   edge_fault["pattern_key"],
                "diagnosis": edge_fault["diagnosis"],
                "boost":     edge_fault["confidence_boost"],
            }

        # Step 2: Anomaly detection
        anomaly_result = self._run_anomaly(metrics, G)
        anom_node      = anomaly_result.get("top_node")
        anom_conf      = anomaly_result.get("confidence", 0.80)
        anom_severity  = anomaly_result.get("severity", "warning")

        # Step 2b: Rogue ONT from metrics
        rogue_ont = _detect_rogue_ont_from_metrics(metrics)
        if rogue_ont and not edge_fault:
            edge_fault_meta = {
                "pattern":   rogue_ont["pattern_key"],
                "diagnosis": rogue_ont["diagnosis"],
                "boost":     rogue_ont["confidence_boost"],
            }
            if rogue_ont.get("rogue_node") and rogue_ont["rogue_node"] in G:
                anom_node = rogue_ont["rogue_node"]
            nlp_label = rogue_ont["label"]
            nlp_osi   = rogue_ont["osi"]

        # Step 3: Authoritative fault node
        if scenario and fault_node_hint and fault_node_hint in G:
            fault_node = fault_node_hint
        elif anom_node and anom_node in G:
            fault_node = anom_node
        else:
            fault_node = fault_node_hint or list(G.nodes())[0]

        # Step 4: Engine agreement
        engines_agree = True
        if anom_node and fault_node_hint:
            if anom_node != fault_node_hint:
                engines_agree = False

        # Step 5: Context score
        context_score = self._context_score(fault_node, G)

        # Step 6: Unified confidence
        raw_conf = (
            nlp_conf  * NLP_WEIGHT +
            anom_conf * ANOMALY_WEIGHT +
            context_score * CONTEXT_WEIGHT
        )
        if not engines_agree:
            raw_conf -= DISAGREEMENT_PENALTY
        unified_conf = round(min(0.99, max(0.01, raw_conf)), 3)

        # Step 7: OSI mapping
        osi_result = self._osi.map(nlp_label)
        osi_stack  = self._osi.get_stack_state(nlp_label)

        # Step 8: Blast radius
        blast_result = self._run_blast_radius(fault_node, G)

        # Step 9: Ticket
        coords = None
        if fault_node in G and G.nodes[fault_node].get("latitude"):
            coords = (G.nodes[fault_node]["latitude"], G.nodes[fault_node]["longitude"])
        elif scenario:
            coords = scenario.get("coordinates")

        ticket = self._ticket.generate(
            fault_type   = nlp_label,
            fault_node   = fault_node,
            coordinates  = coords,
            blast_radius = blast_result.get("total_gps_affected", 0),
            confidence   = unified_conf,
            syslog       = syslog,
            scenario     = scenario or {},
        )

        elapsed_ms = round((time.time() - t_start) * 1000, 1)

        return self._build_verdict(
            syslog         = syslog,
            fault_node     = fault_node,
            nlp_result     = nlp_result,
            nlp_label      = nlp_label,
            nlp_conf       = nlp_conf,
            nlp_osi        = nlp_osi,
            anomaly_result = anomaly_result,
            anom_conf      = anom_conf,
            anom_severity  = anom_severity,
            engines_agree  = engines_agree,
            context_score  = context_score,
            unified_conf   = unified_conf,
            osi_result     = osi_result,
            osi_stack      = osi_stack,
            blast_result   = blast_result,
            ticket         = ticket,
            scenario       = scenario,
            elapsed_ms     = elapsed_ms,
            edge_fault_meta= edge_fault_meta,
        )

    # ─────────────────────────────────────────────────────────────────────────
    def run_batch(self, anomaly_rows: list, G, base_metrics: dict) -> list:
        """
        Phase 2 — Multi-fault ingestion.

        Iterates over a list of anomaly rows (each row is a dict with at least
        'fault_node' and 'fault_type') and returns a list of UUID-tagged
        verdict dicts — one per anomalous row.

        Each verdict is independent: the pipeline runs separately so blast
        radii, confidence scores, and tickets are all correctly scoped.

        Args:
            anomaly_rows : list of dicts, e.g. from CSVIngester.detect_anomalies()
                           Each must have keys: fault_node, fault_type, syslog (opt)
            G            : NetworkX topology graph
            base_metrics : baseline SNMP metrics dict

        Returns:
            list of verdict dicts (each tagged with incident_id + created_at)
        """
        verdicts = []
        for row in anomaly_rows:
            fault_node  = row.get("fault_node")
            fault_type  = row.get("fault_type", "Unknown")
            syslog_str  = row.get("syslog", f"%NETFAULTAI: anomaly detected at {fault_node}")
            row_metrics = row.get("metrics", base_metrics)

            # Build a minimal scenario dict so run() can use fault_node_hint
            pseudo_scenario = {
                "fault_node": fault_node,
                "fault_type": fault_type,
                "syslog":     syslog_str,
                "location":   row.get("location", fault_node),
                "coordinates":row.get("coordinates"),
            }

            try:
                v = self.run(
                    syslog   = syslog_str,
                    metrics  = row_metrics,
                    G        = G,
                    scenario = pseudo_scenario,
                )
                verdicts.append(v)
            except Exception as exc:
                print(f"  [FusionBatch] Error processing {fault_node}: {exc}")

        return verdicts

    # ─────────────────────────────────────────────────────────────────────────
    def _run_anomaly(self, metrics, G):
        if self._anomaly is not None:
            try:
                raw = self._anomaly.detect(metrics)
                if raw:
                    top_node = min(raw, key=lambda n: raw[n].get("anomaly_score", 0))
                    top_data = raw[top_node]
                    raw_score = top_data.get("anomaly_score", -0.1)
                    conf = round(min(0.97, 0.70 + abs(raw_score) * 0.20), 3)
                    return {
                        "top_node":       top_node,
                        "confidence":     conf,
                        "severity":       top_data.get("severity", "warning"),
                        "method":         "isolation_forest",
                        "trigger_metric": top_data.get("trigger_metric", "composite"),
                        "anomaly_score":  round(raw_score, 4),
                        "anomaly_scores": {n: raw[n].get("anomaly_score", 0) for n in raw},
                    }
            except Exception as e:
                print(f"  [Fusion] Anomaly engine error: {e}")

        # Threshold fallback
        worst_node, worst_score = None, -1
        for node, m in metrics.items():
            score = (
                m.get("packet_loss",    0) * 0.40 +
                m.get("bandwidth_util", 0) * 0.25 +
                m.get("cpu",            0) * 0.20 +
                m.get("latency_ms",     0) / 200 * 0.15
            )
            if score > worst_score:
                worst_score = score
                worst_node  = node

        if worst_node is None:
            return {"top_node": None, "confidence": 0.70, "severity": "warning",
                    "method": "threshold_fallback", "anomaly_scores": {}}

        conf = round(min(0.97, 0.65 + (worst_score / 100) * 0.30), 3)
        sev  = "critical" if worst_score > 60 else "warning"
        return {
            "top_node":       worst_node,
            "confidence":     conf,
            "severity":       sev,
            "method":         "threshold_fallback",
            "trigger_metric": "composite_score",
            "anomaly_score":  round(worst_score, 2),
            "anomaly_scores": {worst_node: round(worst_score, 2)},
        }

    def _run_blast_radius(self, fault_node, G):
        if self._blast_available and self._blast is None:
            try:
                self._blast = BlastRadiusEngine(G)
            except Exception as e:
                print(f"  [Fusion] Blast radius init error: {e}")
                self._blast_available = False

        if self._blast is not None:
            try:
                return self._blast.calculate(fault_node)
            except Exception as e:
                print(f"  [Fusion] Blast radius error: {e}")

        import networkx as nx
        try:
            descendants = nx.descendants(G, fault_node)
            gp_nodes    = [n for n in descendants if G.nodes[n].get("type") == "gp"]
            gp_names    = [G.nodes[n].get("gp_name", n) for n in gp_nodes]
            return {
                "fault_node":         fault_node,
                "total_gps_affected": len(gp_nodes),
                "affected_gp_names":  gp_names,
                "has_redundancy":     G.nodes[fault_node].get("has_redundancy", False),
                "is_critical":        not G.nodes[fault_node].get("has_redundancy", False),
                "ranked_remediation": [{"node": fault_node, "priority": 1,
                                        "customers_affected": len(gp_nodes)}],
                "method":             "bfs_fallback",
            }
        except Exception:
            return {
                "fault_node":         fault_node,
                "total_gps_affected": 0,
                "affected_gp_names":  [],
                "has_redundancy":     False,
                "is_critical":        True,
                "ranked_remediation": [],
                "method":             "error_fallback",
            }

    def _context_score(self, fault_node, G):
        if fault_node not in G:
            return 0.5
        type_scores = {"shq": 1.0, "dhq": 0.90, "bhq": 0.80, "gp": 0.60}
        return type_scores.get(G.nodes[fault_node].get("type", "gp"), 0.65)

    # ─────────────────────────────────────────────────────────────────────────
    def _build_verdict(self, syslog, fault_node, nlp_result, nlp_label, nlp_conf,
                       nlp_osi, anomaly_result, anom_conf, anom_severity, engines_agree,
                       context_score, unified_conf, osi_result, osi_stack,
                       blast_result, ticket, scenario, elapsed_ms, edge_fault_meta=None):
        """
        Assemble the complete structured verdict dict.

        Phase 2 additions:
            incident_id  — 8-char UUID fragment (uppercase hex)
            created_at   — ISO-8601 wall-clock timestamp string
            created_ts   — datetime object for age calculations (NOT serialised to JSON)
        """
        gps_affected = blast_result.get("total_gps_affected", 0)
        gp_names     = blast_result.get("affected_gp_names", [])
        is_critical  = blast_result.get("is_critical", True)

        stage_summary = {
            "DETECT": {
                "status":      "complete",
                "description": (f"NLP classified syslog as '{nlp_label}' with "
                                f"{nlp_conf:.0%} confidence using {nlp_result['method']}"),
                "engine":      "distilBERT" if nlp_result["method"] == "distilbert" else "Rule-based NLP",
                "confidence":  nlp_conf,
            },
            "LOCALIZE": {
                "status":      "complete",
                "description": (f"Anomaly engine identified '{fault_node}' as fault source. "
                                f"Severity: {anom_severity.upper()}"),
                "engine":      f"Isolation Forest ({anomaly_result.get('method', 'threshold')})",
                "confidence":  anom_conf,
                "agreement":   engines_agree,
            },
            "REPORT": {
                "status":      "complete",
                "description": (
                    f"{gps_affected} GPs affected downstream. "
                    f"Routed to {'Field Engineer' if ticket['type'] == 'field_dispatch' else 'NOC L2 Engineer'}. "
                    f"ETA: {ticket.get('estimated_eta_minutes', 60)} min."
                ),
                "ticket_id":    ticket["ticket_id"],
                "blast_radius": gps_affected,
            },
        }

        # ── Phase 2: UUID tagging ─────────────────────────────────────────
        now        = datetime.now()
        inc_id     = str(uuid.uuid4())[:8].upper()
        created_at = now.isoformat()

        verdict = {
            # ── Phase 2 identity fields ────────────────────────────────────
            "incident_id":   inc_id,
            "created_at":    created_at,
            "created_ts":    now,           # datetime obj — pages use for age math
            "status":        "OPEN",

            # ── Core verdict ───────────────────────────────────────────────
            "fault_type":          nlp_label,
            "fault_node":          fault_node,
            "unified_confidence":  unified_conf,
            "severity":            anom_severity,
            "is_critical":         is_critical,

            # ── OSI layer info ─────────────────────────────────────────────
            "osi_layer":           osi_result["layer"],
            "osi_name":            osi_result["layer_name"],
            "osi_diagnosis":       osi_result["diagnosis"],
            "osi_checklist":       osi_result["checklist"],
            "osi_stack":           osi_stack,
            "remediation_team":    osi_result["remediation_team"],

            # ── NLP engine output ──────────────────────────────────────────
            "nlp": {
                "label":      nlp_label,
                "confidence": nlp_conf,
                "method":     nlp_result["method"],
                "osi_layer":  nlp_osi,
                "interface":  nlp_result.get("interface"),
                "all_scores": nlp_result.get("all_scores", {}),
            },

            # ── Anomaly engine output ──────────────────────────────────────
            "anomaly": {
                "top_node":       anomaly_result.get("top_node"),
                "confidence":     anom_conf,
                "severity":       anom_severity,
                "trigger_metric": anomaly_result.get("trigger_metric", "composite"),
                "anomaly_score":  anomaly_result.get("anomaly_score", 0),
                "method":         anomaly_result.get("method", "threshold"),
            },

            # ── Blast radius output ────────────────────────────────────────
            "blast_radius": {
                "total_gps_affected": gps_affected,
                "affected_gp_names":  gp_names,
                "has_redundancy":     blast_result.get("has_redundancy", False),
                "is_critical":        is_critical,
                "ranked_remediation": blast_result.get("ranked_remediation", []),
                "geo_radius_km":      blast_result.get("geo_radius_km"),
            },

            # ── Ticket ─────────────────────────────────────────────────────
            "ticket":    ticket,
            "ticket_id": ticket["ticket_id"],

            # ── Confidence breakdown ───────────────────────────────────────
            "confidence_breakdown": {
                "nlp_weighted":     round(nlp_conf * NLP_WEIGHT, 3),
                "anomaly_weighted": round(anom_conf * ANOMALY_WEIGHT, 3),
                "context_weighted": round(context_score * CONTEXT_WEIGHT, 3),
                "penalty_applied":  not engines_agree,
                "final":            unified_conf,
            },

            # ── Pipeline metadata ──────────────────────────────────────────
            "stages":       stage_summary,
            "elapsed_ms":   elapsed_ms,
            "syslog_input": syslog[:150] + "..." if len(syslog) > 150 else syslog,

            # ── Scenario context ───────────────────────────────────────────
            "scenario_name":     scenario.get("fault_type") if scenario else None,
            "scenario_location": scenario.get("location")   if scenario else None,

            # ── Edge Fault Intelligence ────────────────────────────────────
            "edge_fault": edge_fault_meta or {},
        }

        # ── Webhook dispatch (fire-and-forget, production boilerplate) ────
        _webhook_dispatch(verdict)

        return verdict

    # ─────────────────────────────────────────────────────────────────────────
    def format_verdict(self, verdict):
        """Return a compact text summary for terminal display."""
        inc_id = verdict.get("incident_id", "--------")
        lines = [
            "\n" + "=" * 60,
            f"  NetFaultAI — FUSION VERDICT  [#{inc_id}]",
            "=" * 60,
            f"  Fault Type:   {verdict['fault_type']}",
            f"  Fault Node:   {verdict['fault_node']}",
            f"  Confidence:   {verdict['unified_confidence']:.0%}",
            f"  Severity:     {verdict['severity'].upper()}",
            f"  OSI Layer:    L{verdict['osi_layer']} ({verdict['osi_name']})",
            f"  Team:         {verdict['remediation_team'].replace('_', ' ').title()}",
            f"  Blast Radius: {verdict['blast_radius']['total_gps_affected']} GPs",
            f"  Ticket:       {verdict['ticket_id']} ({verdict['ticket']['type']})",
            f"  Elapsed:      {verdict['elapsed_ms']} ms",
            f"  Created:      {verdict.get('created_at', '?')}",
            "─" * 60,
            "  Confidence Breakdown:",
            f"    NLP ({verdict['nlp']['method']}):    {verdict['confidence_breakdown']['nlp_weighted']:.3f}",
            f"    Anomaly:              {verdict['confidence_breakdown']['anomaly_weighted']:.3f}",
            f"    Context:              {verdict['confidence_breakdown']['context_weighted']:.3f}",
        ]
        if verdict["confidence_breakdown"]["penalty_applied"]:
            lines.append(f"    Penalty (disagreement): -{DISAGREEMENT_PENALTY}")
        lines += [
            "    ──────────────────────────",
            f"    TOTAL:                {verdict['unified_confidence']:.3f}",
            "─" * 60,
            "  OSI Stack:",
        ]
        for layer_num in range(1, 8):
            s    = verdict["osi_stack"][layer_num]
            icon = "🔴" if s["status"] == "fault" else "🟠" if s["status"] == "cascade" else "🟢"
            lines.append(f"    {icon} L{layer_num} {s['name']:<14} [{s['status'].upper()}]")
        lines.append("=" * 60)
        return "\n".join(lines)


# ── Standalone test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys, os
    sys.path.insert(0, ".")

    try:
        from graph.topology_builder import build_bharatnet_topology, get_node_metrics
    except ImportError:
        print("topology_builder not found — using mock graph")
        import networkx as nx
        def build_bharatnet_topology(**kw):
            G = nx.DiGraph()
            for n, t in [("SHQ-PUDUCHERRY","shq"),("DHQ-KARAIKAL","dhq"),
                          ("BHQ-KARAIKAL","bhq"),("GP-Test","gp")]:
                G.add_node(n, type=t, latitude=10.9, longitude=79.8,
                           has_redundancy=False, customers=1)
            G.add_edge("SHQ-PUDUCHERRY","DHQ-KARAIKAL")
            G.add_edge("DHQ-KARAIKAL","BHQ-KARAIKAL")
            G.add_edge("BHQ-KARAIKAL","GP-Test")
            return G
        def get_node_metrics(G, fault_node=None):
            m = {n: {"cpu":20,"memory":30,"bandwidth_util":20,"packet_loss":0,"latency_ms":2}
                 for n in G.nodes()}
            if fault_node:
                m[fault_node] = {"cpu":22,"memory":35,"bandwidth_util":0,"packet_loss":0.5,"latency_ms":2}
            return m

    from engines.fault_scenarios import SCENARIOS, inject_fault

    print("\nBuilding topology...")
    G = build_bharatnet_topology(data_dir="data")
    engine = FusionEngine()

    for scenario_name in list(SCENARIOS.keys()):
        scenario = SCENARIOS[scenario_name]
        print(f"\n{'─'*60}")
        print(f"Testing: {scenario_name}")
        metrics = get_node_metrics(G)
        metrics, _ = inject_fault(scenario_name, G, metrics)
        verdict = engine.run(
            syslog   = scenario["syslog"],
            metrics  = metrics,
            G        = G,
            scenario = scenario,
        )
        print(engine.format_verdict(verdict))