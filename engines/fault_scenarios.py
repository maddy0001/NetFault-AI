"""
engines/fault_scenarios.py

6 Pre-scripted Demo Scenarios — one per fault type.
Uses real BharatNet node names from the Puducherry topology.

SCENARIOS:
    1. Voltage Issue           → BHQ-KARAIKAL (BSNL Exchange, Karaikal)
    2. Hardware Defect         → BHQ-ARIANKUPPAM (BSNL Exchange, Thavalakuppam)
    3. Traffic Congestion      → BHQ-VILLIANUR-1 (Kodathur BSNL Exchange)
    4. Latency Degradation     → BHQ-VILLIANUR-2 (Villianur BSNL Exchange)
    5. Connection Issue        → DHQ-PONDICHERRY (District HQ, fibre cut)
    6. Legacy Device Bottleneck→ DHQ-KARAIKAL (Aging aggregation router)

SNMP METRICS SIGNATURE PER FAULT:
    Voltage Issue:           bandwidth_util=0, packet_loss≈0, latency≈normal
    Hardware Defect:         packet_loss≈95%, latency very high, bandwidth=0
    Traffic Congestion:      bandwidth_util≈99%, packet_loss≈30%, cpu≈95%
    Latency Degradation:     latency_ms very high, packet_loss moderate
    Connection Issue:        packet_loss≈90%, bandwidth=0, latency=9999
    Legacy Bottleneck:       cpu≈99%, memory≈97%, bandwidth low despite capacity

USAGE:
    from engines.fault_scenarios import SCENARIOS, inject_fault, get_scenario_names

    names = get_scenario_names()            # ['Voltage Issue', ...]
    metrics, scenario = inject_fault('Voltage Issue', G, current_metrics)
    print(scenario['fault_node'])           # 'BHQ-KARAIKAL'
"""


# ═══════════════════════════════════════════════════════════════════════════════
# SCENARIO DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════════

SCENARIOS = {

    # ── 1. VOLTAGE ISSUE ──────────────────────────────────────────────────────
    "Voltage Issue": {
        "fault_node":    "BHQ-KARAIKAL",
        "fault_type":    "Voltage Issue",
        "osi_layer":     1,
        "osi_name":      "Physical",
        "location":      "BSNL Exchange of Karaikal, Karaikal District",
        "coordinates":   (10.91299069, 79.84756205),
        "description":   "UPS battery failure at Karaikal OLT — mains power lost, battery at 8% capacity",

        # Real syslog message this device would generate
        "syslog": (
            "%POWER-0-BATTERY_LOW: BHQ-KARAIKAL UPS battery critically low at 8%. "
            "Mains power failure detected. Estimated 12 minutes to shutdown. "
            "DC input voltage: 11.2V (threshold 12V). "
            "Interface GigabitEthernet0/0 bandwidth utilization: 0%."
        ),

        # SNMP metric overrides for the fault node
        # Voltage fault: everything looks normal EXCEPT bandwidth=0 (power cut)
        "metrics_override": {
            "cpu":            22.0,   # CPU normal — power issue, not processing
            "memory":         35.0,   # Memory normal
            "bandwidth_util":  0.0,   # KEY SIGNATURE: zero traffic (power cut)
            "packet_loss":     0.5,   # Minimal loss during graceful shutdown
            "latency_ms":      2.1,   # Latency still fine before full cutoff
        },

        # Field dispatch ticket specifics
        "ticket_type":   "field_dispatch",
        "priority":      "CRITICAL",
        "tools_required": ["UPS battery pack", "AC power cable", "Multimeter", "Generator"],
        "estimated_resolution_hours": 2,
    },


    # ── 2. HARDWARE DEFECT ────────────────────────────────────────────────────
    "Hardware Defect": {
        "fault_node":    "BHQ-ARIANKUPPAM",
        "fault_type":    "Hardware Defect",
        "osi_layer":     1,
        "osi_name":      "Physical",
        "location":      "BSNL Exchange Thavalakuppam, Ariyankuppam Block",
        "coordinates":   (11.862479, 79.791688),
        "description":   "SFP laser module failure on GPON uplink — Tx power -38 dBm (threshold -8 dBm)",

        "syslog": (
            "%OPTICS-3-SFP_FAIL: SFP module in GigabitEthernet0/1 on BHQ-ARIANKUPPAM "
            "has failed. Tx power: -38.5 dBm (operational threshold: -8 dBm). "
            "Laser module defect confirmed by DOM monitoring. "
            "GPON downstream link offline. Interface changed state to down."
        ),

        # Hardware fault: link is physically dead
        "metrics_override": {
            "cpu":            14.0,   # CPU normal — hardware issue, not processing
            "memory":         28.0,
            "bandwidth_util":  0.0,   # Link physically down
            "packet_loss":    95.2,   # Near-total loss
            "latency_ms":   1900.0,   # Max out — unreachable
        },

        "ticket_type":   "field_dispatch",
        "priority":      "CRITICAL",
        "tools_required": ["SFP module (1.25G GPON)", "Fiber patch cord", "OTDR", "DOM meter"],
        "estimated_resolution_hours": 1,
    },


    # ── 3. TRAFFIC CONGESTION ─────────────────────────────────────────────────
    "Traffic Congestion": {
        "fault_node":    "BHQ-VILLIANUR-1",
        "fault_type":    "Traffic Congestion",
        "osi_layer":     3,
        "osi_name":      "Network",
        "location":      "Kodathur BSNL Exchange, Villianur Block",
        "coordinates":   (11.992917, 79.639916),
        "description":   "Uplink saturation on GPON OLT — QoS policer dropping 35% of downstream traffic",

        "syslog": (
            "%QOS-3-POLICER_DROP: Policy-map GPON-HQ on BHQ-VILLIANUR-1 "
            "GigabitEthernet0/0 exceeded 1Gbps contracted bandwidth. "
            "Packets dropped: 52340/sec. Queue depth: 99%. "
            "DSCP re-marking: 38% of traffic. Tail-drop active."
        ),

        # Congestion: high CPU, saturated bandwidth, partial packet loss
        "metrics_override": {
            "cpu":            92.1,   # High — QoS processing overhead
            "memory":         74.3,   # Elevated buffer usage
            "bandwidth_util": 99.6,   # KEY: link completely saturated
            "packet_loss":    35.1,   # Partial loss — QoS dropping low-priority
            "latency_ms":    390.0,   # High due to queue buildup
        },

        "ticket_type":   "remote_noc_l2",
        "priority":      "HIGH",
        "cli_commands": [
            "show interfaces GigabitEthernet0/0 | include rate",
            "show policy-map interface GigabitEthernet0/0",
            "show queue GigabitEthernet0/0",
            "config t",
            "  interface GigabitEthernet0/0",
            "  service-policy output GPON-HQ-REVISED",
            "end",
            "show policy-map interface GigabitEthernet0/0",
        ],
        "estimated_resolution_hours": 0.5,
    },


    # ── 4. LATENCY DEGRADATION ────────────────────────────────────────────────
    "Latency Degradation": {
        "fault_node":    "BHQ-VILLIANUR-2",
        "fault_type":    "Latency Degradation",
        "osi_layer":     1,
        "osi_name":      "Physical",
        "location":      "Villianur BSNL Exchange, Villianur Block",
        "coordinates":   (11.912416, 79.753183),
        "description":   "Fiber micro-bending on GPON feeder cable — attenuation +6dB, RTT 480ms",

        "syslog": (
            "%OPTICS-3-MICROBEND: Micro-bending detected on fiber segment "
            "gpon-olt 0/1 of BHQ-VILLIANUR-2. "
            "Attenuation increased by 6.2 dB over baseline (new total: 14.8 dB). "
            "RTT increased from 3ms to 482ms. "
            "IP SLA probe 4 failed: consecutive violations 7. SLA breach."
        ),

        # Latency fault: RTT is the key anomaly, bandwidth degraded but not zero
        "metrics_override": {
            "cpu":            28.0,   # CPU normal
            "memory":         38.0,
            "bandwidth_util": 42.0,   # Reduced but not zero
            "packet_loss":    18.5,   # Moderate loss from attenuation
            "latency_ms":    482.0,   # KEY SIGNATURE: extreme latency
        },

        "ticket_type":   "field_dispatch",
        "priority":      "HIGH",
        "tools_required": ["OTDR", "Optical power meter", "Fusion splicer", "Cable tracer"],
        "estimated_resolution_hours": 4,
    },


    # ── 5. CONNECTION ISSUE ───────────────────────────────────────────────────
    "Connection Issue": {
        "fault_node":    "DHQ-PONDICHERRY",
        "fault_type":    "Connection Issue",
        "osi_layer":     3,
        "osi_name":      "Network",
        "location":      "District HQ Pondicherry — IP-MPLS aggregation",
        "coordinates":   (11.922604, 79.72826233333333),
        "description":   "BGP session down + fiber cut on feeder — OTDR locates break at 4.3 km",

        "syslog": (
            "%OLT-1-FIBER_CUT: Fiber cut detected on DHQ-PONDICHERRY — "
            "OTDR fault location 4.3 km from node on link to BHQ-ARIANKUPPAM. "
            "Loss of Signal on GigabitEthernet0/1. "
            "%BGP-5-ADJCHANGE: neighbor 172.16.0.2 Down Hold Timer Expired. "
            "71 GPs affected. LOS alarm asserted."
        ),

        # Connection issue: complete loss — bandwidth 0, packet loss near 100%
        "metrics_override": {
            "cpu":            45.0,   # Elevated from BGP reconvergence
            "memory":         52.0,
            "bandwidth_util":  0.0,   # Link severed
            "packet_loss":    91.8,   # Almost total loss
            "latency_ms":   9999.0,   # Unreachable
        },

        "ticket_type":   "field_dispatch",
        "priority":      "CRITICAL",
        "tools_required": ["OTDR (40km range)", "Fusion splicer", "Fiber cable (reserve)", "GPS locator"],
        "estimated_resolution_hours": 6,
    },


    # ── 6. LEGACY DEVICE BOTTLENECK ───────────────────────────────────────────
    "Legacy Device Bottleneck": {
        "fault_node":    "DHQ-KARAIKAL",
        "fault_type":    "Legacy Device Bottleneck",
        "osi_layer":     2,
        "osi_name":      "Data Link",
        "location":      "District HQ Karaikal — Aggregation Router (12yr old device)",
        "coordinates":   (10.91299069, 79.84756205),
        "description":   "CPU 98% / Memory 96% — legacy 100Mbps router delivering only 9 Mbps to downstream BHQs",

        "syslog": (
            "%SYS-3-CPUHOG: DHQ-KARAIKAL CPU at 98% for 180 seconds. "
            "Process 'routing' consuming 91% CPU. "
            "Available memory: 3.2 MB (total 128 MB — legacy device). "
            "MAC address table full: 7,892 entries. "
            "CAM table overflow — software switching active. "
            "Throughput: 9 Mbps (device capacity: 100 Mbps). Legacy hardware bottleneck."
        ),

        # Legacy bottleneck: CPU/memory maxed, bandwidth paradoxically LOW
        "metrics_override": {
            "cpu":            98.1,   # KEY SIGNATURE: extreme CPU
            "memory":         96.4,   # KEY SIGNATURE: extreme memory
            "bandwidth_util":  9.0,   # Paradox: low throughput despite full CPU
            "packet_loss":    22.3,   # Moderate — software switching drops
            "latency_ms":    380.0,   # High from forwarding delays
        },

        "ticket_type":   "remote_noc_l2",
        "priority":      "HIGH",
        "cli_commands": [
            "show processes cpu sorted",
            "show memory summary",
            "show mac address-table count",
            "show version",
            "clear mac address-table dynamic",
            "show ip route summary",
            "show processes cpu history",
        ],
        "estimated_resolution_hours": 1,
        "long_term_action": "Hardware replacement recommended — device > 10 years old",
    },

}


# ═══════════════════════════════════════════════════════════════════════════════
# API FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def get_scenario_names():
    """Returns list of all 6 scenario names (for UI dropdown)."""
    return list(SCENARIOS.keys())


def get_scenario(name):
    """Return the full scenario dict by name."""
    return SCENARIOS.get(name, {})


def inject_fault(scenario_name, G, metrics):
    """
    Apply fault-state SNMP metrics to the target node.

    HOW:
        1. Looks up the fault node from the scenario
        2. Overwrites that node's normal metrics with the fault signature
        3. Returns updated metrics + scenario dict

    Args:
        scenario_name: One of the 6 scenario names
        G:             NetworkX graph (used to validate node exists)
        metrics:       dict {node_name: {metric: value}} for all nodes

    Returns:
        (updated_metrics, scenario_dict)

    Raises:
        ValueError: if scenario_name is not recognised
        KeyError:   if fault_node is not in the graph
    """
    if scenario_name not in SCENARIOS:
        raise ValueError(
            f"Unknown scenario: '{scenario_name}'. "
            f"Valid options: {list(SCENARIOS.keys())}"
        )

    scenario   = SCENARIOS[scenario_name]
    fault_node = scenario["fault_node"]

    # Validate node exists in current topology
    if fault_node not in G:
        raise KeyError(
            f"Fault node '{fault_node}' not found in topology graph. "
            f"Check graph/topology_builder.py node names."
        )

    # Apply the fault-state metrics
    if fault_node in metrics:
        metrics[fault_node].update(scenario["metrics_override"])
    else:
        metrics[fault_node] = dict(scenario["metrics_override"])

    return metrics, scenario


def get_fault_signature(scenario_name):
    """
    Return a human-readable summary of what makes this fault detectable.

    Returns dict with:
        - primary_signal: the strongest anomaly signal
        - secondary_signal: supporting evidence
        - normal_signals: what is NOT anomalous (helps differentiate)
    """
    signatures = {
        "Voltage Issue": {
            "primary_signal":   "bandwidth_util = 0% (power cut, no traffic)",
            "secondary_signal": "Syslog: battery/UPS alarm, voltage drop",
            "normal_signals":   "CPU normal, memory normal, latency normal",
        },
        "Hardware Defect": {
            "primary_signal":   "packet_loss ≈ 95% (physical link dead)",
            "secondary_signal": "Syslog: SFP/laser failure, Tx power -38 dBm",
            "normal_signals":   "CPU normal, memory normal",
        },
        "Traffic Congestion": {
            "primary_signal":   "bandwidth_util ≈ 99% (link saturated)",
            "secondary_signal": "cpu ≈ 92%, packet_loss ≈ 35% (QoS drops)",
            "normal_signals":   "Physical hardware intact",
        },
        "Latency Degradation": {
            "primary_signal":   "latency_ms ≈ 482ms (normal: 1ms)",
            "secondary_signal": "Syslog: micro-bending, attenuation +6 dB",
            "normal_signals":   "CPU normal, bandwidth partially available",
        },
        "Connection Issue": {
            "primary_signal":   "packet_loss ≈ 92%, latency = 9999ms",
            "secondary_signal": "Syslog: fiber cut at 4.3 km + BGP drop",
            "normal_signals":   "Individual device hardware intact",
        },
        "Legacy Device Bottleneck": {
            "primary_signal":   "cpu = 98% + memory = 96% + bandwidth ONLY 9%",
            "secondary_signal": "Syslog: CAM table full, software switching",
            "normal_signals":   "Physical fiber intact, no hardware defect",
        },
    }
    return signatures.get(scenario_name, {})


def reset_metrics(G, metrics):
    """
    Restore all nodes to normal baseline metrics.
    Used when the demo Reset button is clicked.
    """
    from graph.topology_builder import get_node_metrics
    return get_node_metrics(G)


# ── Standalone display ─────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("  NetFaultAI — 6 Demo Scenarios")
    print("=" * 70)

    for name, scenario in SCENARIOS.items():
        print(f"\n{'─' * 70}")
        print(f"Scenario:    {name}")
        print(f"Fault Node:  {scenario['fault_node']}")
        print(f"OSI Layer:   L{scenario['osi_layer']} ({scenario['osi_name']})")
        print(f"Location:    {scenario['location']}")
        print(f"Priority:    {scenario['priority']}")
        print(f"Ticket Type: {scenario['ticket_type']}")
        print(f"Description: {scenario['description']}")
        print(f"Syslog:      {scenario['syslog'][:80]}...")

        print("\nSNMP Fault Signature:")
        for metric, value in scenario["metrics_override"].items():
            bar  = "█" * int(value / 5)
            unit = "ms" if metric == "latency_ms" else "%"
            val  = f"{value}{unit}"
            print(f"  {metric:<20} {val:>10}  {bar}")

        sig = get_fault_signature(name)
        if sig:
            print(f"\n  Primary signal:   {sig['primary_signal']}")
            print(f"  Secondary signal: {sig['secondary_signal']}")

    print("\n" + "=" * 70)
    print(f"Total scenarios: {len(SCENARIOS)}")
    print("All use real BharatNet / Puducherry node names.")