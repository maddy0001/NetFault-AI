"""
engines/ticket_router.py

Automated ticket generation and routing for NetFaultAI — TANFINET BharatNet.

TANFINET HARDWARE CONTEXT (from architecture diagrams):
    Customer Premises : ONT (Optical Network Terminal), STB, PC, Phone
    Access (BHQ)      : OLT (Optical Line Terminal) — GPON chassis
    Aggregation Ring  : GP Ring 10G Switches (green nodes)
    Block Ring        : Block Ring 100G Routers (blue nodes)
    Core Backhaul     : Aggregation Router → MPLS CSC Lease BW
    Internet Exit     : Chennai / Trichy via ISP MPLS
    Management        : S-NOC (State NOC)

TICKET TYPES:
    field_dispatch   → L1 faults (physical: power, SFP, fiber, LCO cable)
                       Contains: GPS, hardware names, tools, ordered checklist
    remote_noc_l2    → L2/L3 faults (OLT ASIC overflow, Agg Router QoS)
                       Contains: CLI commands, config snippets, NOC steps

NOTE: ETA removed — field engineer location is unknown at ticket creation time.
      SLA breach risk is still calculated based on fault type.
"""

import uuid
import datetime


# ── PRIORITY RULES ────────────────────────────────────────────────────────────

def _determine_priority(fault_type, blast_radius, confidence):
    """
    Priority rules based on fault severity and customer impact.
    CRITICAL → SNMP + field team alerted immediately
    HIGH     → NOC L1 escalated within 15 minutes
    MEDIUM   → NOC scheduled within 2 hours
    """
    physical_faults = {
        "Voltage Issue", "Hardware Defect",
        "Connection Issue", "Latency Degradation"
    }

    if fault_type in physical_faults and blast_radius > 10:
        return "CRITICAL"
    if fault_type in physical_faults:
        return "CRITICAL" if confidence >= 0.90 else "HIGH"
    if blast_radius > 10:
        return "HIGH"
    if blast_radius >= 5:
        return "HIGH"
    return "MEDIUM"


def _sla_breach_risk(fault_type, blast_radius):
    """
    Return True if this fault likely breaches BharatNet SLA (4-hour resolution).
    Fiber cuts and latency degradation (OTDR + splice) typically exceed 4 hours.
    """
    high_risk = {"Connection Issue", "Latency Degradation"}
    return fault_type in high_risk and blast_radius > 5


def _default_tools(fault_type):
    """Default tool lists per fault type for field engineers."""
    tools_map = {
        "Voltage Issue": [
            "Multimeter (AC/DC)",
            "UPS battery pack (48V telecom grade)",
            "Portable generator (5 kVA minimum)",
            "AC power extension cable",
            "PPE: insulated gloves",
        ],
        "Hardware Defect": [
            "Compatible SFP+ module (check OLT part number first)",
            "Optical power meter (OPM)",
            "Fiber optic cleaner pen",
            "OTDR (to rule out fiber as root cause)",
            "ESD wrist strap",
        ],
        "Latency Degradation": [
            "OTDR (40 km range recommended for TANFINET spans)",
            "Optical power meter",
            "Fusion splicer + splice protection sleeves",
            "Cable locator / cable route map",
            "Fiber cable drum (emergency restore)",
        ],
        "Connection Issue": [
            "OTDR (40 km range)",
            "Fusion splicer",
            "Fiber cable drum (matching cable type)",
            "Optical power meter",
            "Trenching / duct access tools",
            "Traffic cones / safety equipment",
        ],
    }
    return tools_map.get(fault_type, ["General telecom toolkit", "Optical power meter"])


def _node_hardware_label(fault_node: str) -> str:
    """
    Return the real hardware name for a given BharatNet node name.
    Maps internal node IDs to physical device labels shown on diagrams.
    """
    if fault_node.startswith("GP-"):
        return f"ONT + GP Ring 10G Switch ({fault_node})"
    if fault_node.startswith("BHQ-"):
        return f"OLT — GPON Chassis ({fault_node})"
    if fault_node.startswith("DHQ-"):
        return f"Aggregation Router / Block Ring Node ({fault_node})"
    if fault_node.startswith("SHQ-"):
        return f"S-NOC Core Router ({fault_node})"
    return fault_node


# ── FIELD DISPATCH TICKET ─────────────────────────────────────────────────────

def _build_field_ticket(fault_type, fault_node, coordinates, blast_radius,
                        confidence, syslog, scenario):
    """
    Build a field engineer dispatch ticket for L1 physical faults.
    No ETA — field engineer location unknown at dispatch time.
    """
    lat, lon = coordinates if coordinates else (0.0, 0.0)
    priority  = _determine_priority(fault_type, blast_radius, confidence)
    sla_risk  = _sla_breach_risk(fault_type, blast_radius)
    tools     = scenario.get("tools_required", _default_tools(fault_type))
    long_term = scenario.get("long_term_action", "Schedule hardware review with vendor.")

    # Full remediation action (not truncated)
    action_map = {
        "Voltage Issue": (
            "Restore power supply at OLT site. "
            "Check mains AC availability at MCB/fuse board. "
            "Measure UPS DC output (expected 48V ± 5%). "
            "Replace UPS battery if capacity < 20%. "
            "Connect portable generator (5 kVA) if mains unavailable. "
            "After power restore: verify all GPON ports initialize and ONTs re-register."
        ),
        "Hardware Defect": (
            "Replace failed SFP/GPON laser module at OLT. "
            "Read DOM first: 'show interface gpon-olt X transceiver'. "
            "Healthy Tx power: -3 to -8 dBm. If < -20 dBm, SFP failed. "
            "Clean fiber connector before inserting new SFP. "
            "Verify all downstream ONTs re-register post-replacement."
        ),
        "Latency Degradation": (
            "Locate and re-splice degraded fiber section. "
            "Run OTDR from OLT toward GPs to identify loss event (> 0.5 dB). "
            "GPS the fault location using OTDR distance + cable route map. "
            "Perform fusion splice (target < 0.1 dB loss). "
            "Re-OTDR post-repair to confirm. Verify OLT DOM Rx power restored."
        ),
        "Connection Issue": (
            "Locate and repair fiber cable break. "
            "Run OTDR immediately to determine break distance. "
            "Dispatch fusion splicing team with 40km-range OTDR + splice kit. "
            "Expose duct at break point, perform fusion splice. "
            "After fiber restore: wait 2–3 min for BGP reconvergence. "
            "Confirm all GP IPs reachable from Agg Router."
        ),
    }

    action = action_map.get(fault_type, f"Investigate physical fault at {fault_node}. "
                             f"Check optical power, power supply, and cable integrity.")

    ticket_id = f"TKT-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return {
        "ticket_id":          ticket_id,
        "status":             "OPEN",
        "type":               "field_dispatch",
        "priority":           priority,
        "assignment":         "Field Engineer — TANFINET Infrastructure Maintenance",
        "team":               "TANFINET Infrastructure Maintenance Team",

        "fault_type":         fault_type,
        "fault_node":         fault_node,
        "hardware_at_node":   _node_hardware_label(fault_node),
        "osi_layer":          scenario.get("osi_layer", 1),
        "osi_name":           scenario.get("osi_name", "Physical"),

        "location":           scenario.get("location", ""),
        "gps_coordinates":    f"{lat:.6f}°N, {lon:.6f}°E",
        "latitude":           lat,
        "longitude":          lon,
        "maps_link":          f"https://maps.google.com/?q={lat},{lon}",

        "blast_radius_gps":   blast_radius,
        "sla_breach_risk":    sla_risk,
        # ETA removed — field engineer location unknown at dispatch

        "tools_required":     tools,
        "syslog_evidence":    syslog[:200] if syslog else "",
        "nlp_confidence":     f"{confidence:.0%}",

        "action_required":    action,
        "long_term_action":   long_term,

        "created_at":         created_at,
        "created_by":         "NetFaultAI AutoDispatch",
    }


# ── REMOTE NOC L2 TICKET ──────────────────────────────────────────────────────

def _build_noc_ticket(fault_type, fault_node, blast_radius,
                      confidence, syslog, scenario):
    """
    Build a remote NOC L2 engineer ticket for L2/L3 software/policy faults.
    Contains CLI commands and config snippets for remote resolution.
    """
    priority  = _determine_priority(fault_type, blast_radius, confidence)
    long_term = scenario.get("long_term_action", "Plan capacity upgrade.")

    # Full remediation action (not truncated)
    action_map = {
        "Traffic Congestion": (
            "Relieve QoS congestion on Block Ring / Agg Router uplink. "
            "Identify over-policed traffic class: 'show policy-map interface GigabitEthernet0/0'. "
            "Temporarily increase CIR for DSCP-EF (VoIP) and DSCP-AF41 (video) classes. "
            "Apply WRED on best-effort class to reduce TCP tail-drop. "
            "Coordinate with CSC ISP for CIR upgrade if sustained > 48 hours. "
            "Plan 100G → 400G block-ring upgrade in next maintenance window."
        ),
        "Legacy Device Bottleneck": (
            "Relieve OLT/switch MAC address table overflow. "
            "Immediate: SSH to device and 'clear mac-address-table dynamic'. "
            "Verify CPU drops below 70% after clear. "
            "Set aging timer: 'mac-address-table aging-time 150'. "
            "Investigate broadcast source: check 'show spanning-tree detail' for TC storms. "
            "Long-term: replace legacy OLT/switch with hardware supporting > 32K MAC entries."
        ),
    }

    action = action_map.get(fault_type, f"Investigate software/policy fault at {fault_node} remotely.")

    # CLI commands
    cli_map = {
        "Traffic Congestion": [
            "show policy-map interface GigabitEthernet0/0",
            "show interfaces GigabitEthernet0/0 | include rate",
            "show queue GigabitEthernet0/0",
            "config t",
            "  policy-map GPON-HQ-REVISED",
            "    class DSCP-EF",
            "      priority 600000",
            "    class DSCP-AF41",
            "      bandwidth 400000",
            "  interface GigabitEthernet0/0",
            "    service-policy output GPON-HQ-REVISED",
            "end",
            "show policy-map interface GigabitEthernet0/0",
        ],
        "Legacy Device Bottleneck": [
            "show mac-address-table count",
            "show processes cpu sorted | head 20",
            "show memory summary",
            "show platform tcam utilization",
            "clear mac-address-table dynamic",
            "config t",
            "  mac-address-table aging-time 150",
            "end",
            "show spanning-tree detail | include TC",
            "show mac-address-table count",
        ],
    }

    cli_commands = cli_map.get(fault_type, [
        "show interfaces summary",
        "show processes cpu sorted",
        "show log | tail 50",
    ])

    ticket_id  = f"TKT-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Infer device IP placeholder
    device_ip  = scenario.get("device_ip", f"<{fault_node}-mgmt-IP>")

    return {
        "ticket_id":          ticket_id,
        "status":             "OPEN",
        "type":               "remote_noc_l2",
        "priority":           priority,
        "assignment":         "NOC L2 Engineer",
        "team":               "TANFINET Network Operations Center",

        "fault_type":         fault_type,
        "fault_node":         fault_node,
        "hardware_at_node":   _node_hardware_label(fault_node),
        "osi_layer":          scenario.get("osi_layer", 3),
        "osi_name":           scenario.get("osi_name", "Network"),

        "blast_radius_gps":   blast_radius,
        "sla_breach_risk":    False,

        "device_ip":          device_ip,
        "access_method":      "SSH",

        "syslog_evidence":    syslog[:200] if syslog else "",
        "nlp_confidence":     f"{confidence:.0%}",

        "cli_commands":       cli_commands,

        "action_required":    action,
        "long_term_action":   long_term,

        "created_at":         created_at,
        "created_by":         "NetFaultAI AutoDispatch",
    }


# ── MAIN ROUTER ───────────────────────────────────────────────────────────────

class TicketRouter:
    """
    Generates the correct ticket type based on OSI root layer.

    L1 faults  → field_dispatch ticket (GPS, tools, physical checklist)
    L2/L3 faults → remote_noc_l2 ticket (CLI commands, config)
    """

    def generate(self, fault_type, fault_node, coordinates=None,
                 blast_radius=0, confidence=0.90, syslog="", scenario=None):
        """
        Generate an auto-routed ticket.

        Args:
            fault_type   : One of the 6 TANFINET fault type strings
            fault_node   : Node name (e.g. 'BHQ-KARAIKAL')
            coordinates  : (lat, lon) tuple or None
            blast_radius : Number of downstream GPs affected
            confidence   : Float 0–1 from fusion engine
            syslog       : Syslog message string (evidence)
            scenario     : Full scenario dict from fault_scenarios.py

        Returns:
            dict: Full ticket with all fields populated
        """
        scenario = scenario or {}

        # L1 physical faults → field dispatch
        field_faults = {
            "Voltage Issue",
            "Hardware Defect",
            "Latency Degradation",
            "Connection Issue",
        }

        if fault_type in field_faults:
            return _build_field_ticket(
                fault_type, fault_node, coordinates,
                blast_radius, confidence, syslog, scenario
            )
        else:
            return _build_noc_ticket(
                fault_type, fault_node, blast_radius,
                confidence, syslog, scenario
            )


# ── Quick test ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    router = TicketRouter()

    print("=== Field Dispatch Ticket (Voltage Issue) ===")
    t1 = router.generate(
        fault_type   = "Voltage Issue",
        fault_node   = "BHQ-KARAIKAL",
        coordinates  = (10.91299, 79.84756),
        blast_radius = 28,
        confidence   = 0.96,
        syslog       = "%POWER-0-BATTERY_LOW: BHQ-KARAIKAL UPS critically low",
        scenario     = {
            "location": "BSNL Exchange Karaikal",
            "osi_layer": 1,
            "osi_name": "Physical",
            "tools_required": ["UPS battery pack", "Multimeter", "Generator"],
            "long_term_action": "Install redundant PSU + extended battery bank.",
        }
    )
    for k, v in t1.items():
        print(f"  {k:<22}: {v}")

    print("\n=== NOC Remote Ticket (Traffic Congestion) ===")
    t2 = router.generate(
        fault_type   = "Traffic Congestion",
        fault_node   = "BHQ-VILLIANUR-1",
        blast_radius = 17,
        confidence   = 0.91,
        syslog       = "%QOS-3-POLICER_DROP: Policy exceeded 1Gbps on GigabitEthernet0/0",
        scenario     = {
            "osi_layer": 3,
            "osi_name": "Network",
            "long_term_action": "Upgrade block ring uplink from 1G to 10G.",
        }
    )
    for k, v in t2.items():
        if k != "cli_commands":
            print(f"  {k:<22}: {v}")
    print(f"  {'cli_commands':<22}: {len(t2['cli_commands'])} commands")

    print("\n✓ Ticket Router test complete — no ETA field present")
    assert "estimated_eta_minutes" not in t1, "ETA should be removed"
    assert "estimated_eta_minutes" not in t2, "ETA should be removed"
    print("✓ ETA removal confirmed")