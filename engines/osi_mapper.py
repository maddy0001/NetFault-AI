"""
engines/osi_mapper.py

Maps fault types to OSI layers and provides DETAILED, network-engineer-level
diagnostic context based on TANFINET/BharatNet real architecture:

REAL TANFINET ARCHITECTURE (from Phase-I diagram):
    Customer ONT  ──LCO Fiber──►  OLT (BHQ)  ──GP Ring 10G──►  Agg Router  
    ──Block Ring 100G──►  MPLS CSC Lease BW  ──►  S-NOC (Internet)

HARDWARE AT EACH LAYER:
    Customer Premises : ONT (Optical Network Terminal), STB, Phone, PC
    Access Layer      : OLT (Optical Line Terminal) at BHQ
    Aggregation Ring  : GP Ring Switches (10G) — green switches on diagram
    Block Ring        : Block Ring Routers (100G) — blue routers on diagram
    Core / Backhaul   : Aggregation Router → MPLS CSC Lease BW → Internet
    Management        : S-NOC (State Network Operations Centre)

OSI LAYER ASSIGNMENTS:
    Voltage Issue            → Layer 1  Physical    (power/UPS at OLT site)
    Hardware Defect          → Layer 1  Physical    (SFP/laser at OLT)
    Latency Degradation      → Layer 1  Physical    (fiber micro-bend / splice loss)
    Connection Issue         → Layer 1/3 Physical+Network (LCO fiber cut + BGP)
    Legacy Device Bottleneck → Layer 2  Data Link   (OLT/switch MAC-table overflow)
    Traffic Congestion       → Layer 3  Network     (Agg Router QoS / block-ring saturation)
"""


# ═══════════════════════════════════════════════════════════════════════════════
# OSI LAYER DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════════

OSI_LAYERS = {
    1: {
        "name":        "Physical",
        "description": "Fiber, SFP/SFP+, OLT optical ports, UPS, power rails, LCO cables",
        "protocols":   ["GPON (ITU G.984)", "DWDM", "Ethernet PHY", "Power/UPS", "LCO Fiber"],
        "symptoms":    [
            "OLT port link-down alarm",
            "Rx power below threshold (< -27 dBm GPON Class B+)",
            "SFP DOM alarm: Tx/Rx degraded",
            "UPS battery critical / mains failure",
            "ONT registration lost (ONU deactivated)",
            "OTDR event at splice/connector point",
        ],
        "tanfinet_hardware": [
            "OLT (BHQ) — GPON uplink port",
            "LCO Fiber cable (customer last-mile)",
            "ONT at customer premises",
            "UPS / Generator at OLT exchange",
            "SFP+ module on GP Ring switch",
        ],
        "color": "#FF4444",
    },
    2: {
        "name":        "Data Link",
        "description": "Ethernet framing, MAC table, VLAN tagging (802.1Q), STP, GPON TC layer",
        "protocols":   ["Ethernet II", "802.1Q VLAN", "GPON TC", "STP/RSTP", "LACP", "LLDP"],
        "symptoms":    [
            "OLT MAC address table 100% full",
            "CAM/TCAM overflow → software switching activated",
            "VLAN mismatch between OLT and Agg Router",
            "STP topology change causing loop",
            "CRC error rate > 0.01% on GP Ring interface",
            "LACP PDU timeout on trunk",
        ],
        "tanfinet_hardware": [
            "OLT (BHQ) — switching ASIC",
            "GP Ring 10G Switches (green nodes on block ring)",
            "Block Ring 100G Routers — L2 trunk interfaces",
            "Aggregation Router — access VLAN boundary",
        ],
        "color": "#FF8C00",
    },
    3: {
        "name":        "Network",
        "description": "IP forwarding, BGP/OSPF, MPLS label switching, QoS policy, block-ring routing",
        "protocols":   ["IPv4/IPv6", "BGP-4", "OSPF v2/v3", "MPLS", "LDP", "IS-IS"],
        "symptoms":    [
            "BGP session to MPLS CSC provider flapping",
            "OSPF adjacency lost on block ring",
            "Block Ring 100G link saturated → QoS policer dropping packets",
            "MPLS label stack corruption",
            "IP SLA RTT breach (> 50ms intra-block)",
            "Routing table convergence delay",
        ],
        "tanfinet_hardware": [
            "Aggregation Router (connects to MPLS CSC Lease BW clouds)",
            "Block Ring 100G Routers (blue nodes)",
            "MPLS CSC Provider Edge — Chennai / Trichy exit nodes",
            "S-NOC Monitoring System",
        ],
        "color": "#FFD700",
    },
    4: {
        "name":        "Transport",
        "description": "End-to-end TCP reliability, flow control, retransmissions across MPLS network",
        "protocols":   ["TCP", "UDP", "SCTP", "MPTCP"],
        "symptoms":    [
            "TCP retransmission rate > 2% (customer service degradation)",
            "BBR/CUBIC congestion window collapse",
            "UDP jitter > 30ms (VoIP impacted)",
            "TCP connection establishment timeout from ONT to server",
        ],
        "tanfinet_hardware": [
            "Customer ONT TCP/IP stack",
            "BRAS / CGNAT (if deployed at S-NOC upstream)",
            "Internet Lease BW gateway",
        ],
        "color": "#90EE90",
    },
    5: {
        "name":        "Session",
        "description": "PPPoE sessions, RADIUS auth, SSH management sessions, keepalives",
        "protocols":   ["PPPoE", "RADIUS", "TACACS+", "SSH", "NetFlow", "SNMP"],
        "symptoms":    [
            "PPPoE session drops from ONT",
            "RADIUS authentication timeout at OLT",
            "SSH management sessions to OLT/router unreachable",
            "SNMP trap storm due to repeated session failures",
        ],
        "tanfinet_hardware": [
            "OLT RADIUS client → AAA server",
            "S-NOC management plane",
            "Network element SSH/NETCONF interfaces",
        ],
        "color": "#87CEEB",
    },
    6: {
        "name":        "Presentation",
        "description": "TLS encryption for management plane, certificate validation, data encoding",
        "protocols":   ["TLS 1.3", "HTTPS", "YANG/NETCONF encoding", "SNMP MIB encoding"],
        "symptoms":    [
            "TLS certificate expired on NMS/S-NOC",
            "NETCONF encoding error during config push",
            "SNMP MIB decode failure",
        ],
        "tanfinet_hardware": [
            "S-NOC NMS server TLS layer",
            "NETCONF/RESTCONF management interfaces",
        ],
        "color": "#9370DB",
    },
    7: {
        "name":        "Application",
        "description": "End-user broadband services: HTTP, DNS, IPTV, VoIP — all cascaded from lower layers",
        "protocols":   ["HTTP/HTTPS", "DNS", "SIP/VoIP", "IPTV (IGMP)", "SNMP", "Syslog"],
        "symptoms":    [
            "Customer reports: no internet / buffering",
            "DNS resolution failures from ONT DHCP clients",
            "VoIP (STB phone) one-way audio / call drops",
            "IPTV STB freezing / pixelation",
            "S-NOC dashboard shows GP node unreachable (ICMP loss)",
        ],
        "tanfinet_hardware": [
            "Customer STB, PC, Phone (connected to ONT LAN ports)",
            "IPTV multicast stream from content server",
            "S-NOC Syslog/SNMP collector",
        ],
        "color": "#20B2AA",
    },
}


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE → OSI MAPPING  (with full network-engineer diagnosis)
# ═══════════════════════════════════════════════════════════════════════════════

FAULT_OSI_MAP = {

    # ── 1. VOLTAGE ISSUE ──────────────────────────────────────────────────────
    "Voltage Issue": {
        "primary_layer":    1,
        "affected_layers":  [1],
        "cascade_layers":   [2, 3, 4, 5, 6, 7],
        "root_layer":       1,
        "remediation_team": "field_engineer",

        "diagnosis": (
            "ROOT CAUSE — Layer 1 Physical: Power infrastructure failure at OLT (BHQ) site.\n\n"
            "TANFINET IMPACT PATH:\n"
            "  Mains AC lost / UPS exhausted\n"
            "  → OLT powers down (all GPON ports deactivated)\n"
            "  → All ONTs in the GP cluster lose ONU registration\n"
            "  → GP Ring 10G switch loses uplink from OLT\n"
            "  → Block Ring 100G router loses downstream segment\n"
            "  → MPLS Agg Router sees route withdrawal for GP subnet\n"
            "  → S-NOC receives SNMP trap: 'ifOperStatus: down' for all OLT interfaces\n\n"
            "SNMP SIGNATURE:\n"
            "  bandwidth_util = 0% (no traffic — OLT completely offline)\n"
            "  CPU / Memory = NORMAL (last polled values before outage)\n"
            "  SNMP poll timeout after OLT powers down\n\n"
            "LAYER CASCADE:\n"
            "  L1 dead → L2 no frames → L3 no routing → L4–L7 all services down\n"
            "  All ONTs report 'LOS (Loss of Signal)' alarm"
        ),

        "checklist": [
            "1. Verify mains AC availability at OLT exchange — check MCB/fuse board",
            "2. Measure UPS output DC rail: expected 48V DC (telecom standard) ± 5%",
            "3. Check UPS battery health: capacity < 20% → immediate replacement",
            "4. Connect portable generator: 5 kVA minimum for OLT + cooling",
            "5. After power restore: confirm all GPON ports re-initialize (LED green)",
            "6. Verify ONT ONU registration on all downstream GPs via OLT CLI: 'show gpon onu status'",
            "7. Confirm IP SLA probes passing to all GPs from Agg Router",
            "8. Notify S-NOC: power restored, auto-clear alarm",
        ],

        "noc_commands": [
            "ping <OLT-mgmt-IP> repeat 5              # Verify OLT reachability after restore",
            "show interfaces GigabitEthernet0/0        # Confirm uplink back up",
            "show gpon onu status all                  # All ONTs re-registered?",
            "show ip route <GP-subnet>                 # Route restored in Agg Router?",
            "clear arp-cache                           # Flush stale ARP entries",
        ],
    },

    # ── 2. HARDWARE DEFECT ────────────────────────────────────────────────────
    "Hardware Defect": {
        "primary_layer":    1,
        "affected_layers":  [1],
        "cascade_layers":   [2, 3, 4, 5, 6, 7],
        "root_layer":       1,
        "remediation_team": "field_engineer",

        "diagnosis": (
            "ROOT CAUSE — Layer 1 Physical: SFP/SFP+ transceiver or GPON laser module failure.\n\n"
            "TANFINET IMPACT PATH:\n"
            "  OLT GPON uplink SFP laser degraded / failed\n"
            "  → Tx power drops below GPON sensitivity threshold (< -8 dBm)\n"
            "  → ONTs cannot lock onto optical signal → LOS alarm\n"
            "  → GP Ring 10G switch loses OLT uplink — STP recalculates\n"
            "  → Block Ring router loses GP segment route\n"
            "  → Agg Router: BGP prefix for GP subnet withdrawn\n"
            "  → S-NOC: DOM alert 'SFP Tx Power out of range'\n\n"
            "SNMP / DOM SIGNATURE:\n"
            "  packet_loss ≈ 95–100%\n"
            "  latency_ms = very high (> 1500ms — timeout-based)\n"
            "  bandwidth_util = 0% (no physical signal)\n"
            "  OLT DOM: Tx power = -38 to -40 dBm (healthy: -3 to -8 dBm)\n\n"
            "LAYER CASCADE:\n"
            "  L1 no optical signal → L2 no Ethernet frames on GPON port\n"
            "  → L3 routing adjacency lost → all customer services fail\n"
            "  Adjacent GP Ring ports may still pass — fault is port-specific"
        ),

        "checklist": [
            "1. Use OLT CLI to read DOM: 'show interface gpon-olt 1/0/X transceiver detail'",
            "2. Tx Power healthy range: -3 dBm to -8 dBm (GPON Class B+)",
            "3. Rx Power healthy range: -8 dBm to -27 dBm",
            "4. If Tx < -20 dBm → SFP laser degraded → replace SFP module",
            "5. Clean fiber connectors with optical cleaner before inserting new SFP",
            "6. Use OTDR to rule out fiber as root cause (expect flat trace if SFP issue)",
            "7. Insert replacement SFP — verify DOM Tx power immediately",
            "8. Confirm all ONTs re-register: 'show gpon onu status gpon-olt 1/0/X'",
            "9. Check GP Ring switch uplink LED — should turn green within 30 seconds",
        ],

        "noc_commands": [
            "show interface gpon-olt 1/0/X transceiver  # Read SFP DOM Tx/Rx power",
            "show gpon onu status gpon-olt 1/0/X        # ONT registration state",
            "show log | include SFP                     # SFP event history",
            "ping <first-GP-IP> source <OLT-mgmt>       # Test reachability post-replace",
        ],
    },

    # ── 3. LATENCY DEGRADATION ────────────────────────────────────────────────
    "Latency Degradation": {
        "primary_layer":    1,
        "affected_layers":  [1, 2],
        "cascade_layers":   [3, 4, 5, 6, 7],
        "root_layer":       1,
        "remediation_team": "field_engineer",

        "diagnosis": (
            "ROOT CAUSE — Layer 1 Physical: Fiber anomaly causing excess optical attenuation.\n\n"
            "TANFINET IMPACT PATH:\n"
            "  LCO fiber or feeder fiber develops micro-bend / macro-bend / splice degradation\n"
            "  → Optical loss increases (measured by OTDR as reflective/non-reflective event)\n"
            "  → GPON Rx power margin shrinks → BER (Bit Error Rate) increases\n"
            "  → L2 GPON TC layer detects CRC errors → triggers retransmissions\n"
            "  → L2 retransmissions increase effective RTT seen at L3/L4\n"
            "  → TCP sees high RTT → CWND reduction → throughput collapse\n"
            "  → Customer experiences: slow browsing, VoIP jitter, video buffering\n"
            "  → S-NOC: IP SLA RTT probe to GP exceeds 50ms threshold alarm\n\n"
            "SNMP SIGNATURE:\n"
            "  latency_ms = 300–800ms (high but not timeout-level)\n"
            "  packet_loss = 10–20% (intermittent, not total)\n"
            "  bandwidth_util = 30–60% (traffic flowing but degraded)\n"
            "  OLT DOM: Rx power dropping slowly over time (trending alert)\n\n"
            "LAYER CASCADE:\n"
            "  L1 high BER → L2 frame retransmissions → L3 RTT SLA breach\n"
            "  → L4 TCP throughput degraded → L7 customer service degraded\n"
            "  KEY: Link does NOT go down completely — intermittent, hard to detect"
        ),

        "checklist": [
            "1. Run OTDR from OLT toward GP direction — identify reflective event location",
            "2. Event > 0.5 dB loss at splice → splice degraded, re-splice required",
            "3. Event at connector → clean with optical cleaner, re-test",
            "4. Check for physical stress: cable bend radius < 30mm is a micro-bend risk",
            "5. Check for rodent damage on aerial fiber sections",
            "6. Measure end-to-end optical power budget: loss must be < 28 dB (GPON B+)",
            "7. Locate splice point using OTDR distance readout → GPS to site → re-splice",
            "8. Re-test with OTDR post-repair: event should disappear",
            "9. Verify OLT DOM Rx power back within healthy range",
            "10. Confirm latency: ping from Agg Router to GP <10ms after repair",
        ],

        "noc_commands": [
            "ping <GP-subnet-gateway> repeat 100 size 1400  # Measure live RTT + loss",
            "show ip sla statistics                          # SLA probe RTT history",
            "show interface gpon-olt 1/0/X counters          # CRC/FCS error counters",
            "show gpon onu detail gpon-olt 1/0/X onu X       # Per-ONT Rx power level",
            "traceroute <GP-IP>                              # Locate latency hop",
        ],
    },

    # ── 4. CONNECTION ISSUE ───────────────────────────────────────────────────
    "Connection Issue": {
        "primary_layer":    1,
        "affected_layers":  [1, 3],
        "cascade_layers":   [2, 4, 5, 6, 7],
        "root_layer":       1,
        "remediation_team": "field_engineer",

        "diagnosis": (
            "ROOT CAUSE — Layer 1/3 Combined: Physical fiber cut triggering BGP session loss.\n\n"
            "TANFINET IMPACT PATH:\n"
            "  LCO fiber or block-ring fiber cable physically severed (dig-up / construction)\n"
            "  → OLT loses all optical Rx signal → all ONTs in affected GP cluster: LOS alarm\n"
            "  → GP Ring 10G switch loses OLT uplink → STP ports transition\n"
            "  → Block Ring 100G router loses GP ring segment\n"
            "  → BGP session between Agg Router and MPLS CSC cloud drops\n"
            "    (BGP Hold Timer expires when keepalives stop)\n"
            "  → MPLS LSP path for GP subnet torn down\n"
            "  → S-NOC alarm: 'BGP Neighbor Down' + 'ifOperStatus: down'\n"
            "  → All 28–37 downstream ONTs completely offline\n\n"
            "SNMP SIGNATURE:\n"
            "  packet_loss ≈ 90–100%\n"
            "  bandwidth_util = 0%\n"
            "  latency_ms = 9999 (SNMP timeout — device unreachable)\n"
            "  BGP: Neighbor state = Idle/Active (session down)\n\n"
            "LAYER CASCADE:\n"
            "  L1 fiber cut → L2 no frames → L3 BGP withdrawn (ALL routes lost)\n"
            "  → L4–L7 complete service blackout for all downstream GPs\n"
            "  CRITICAL: BGP reconvergence takes 90–180 seconds even after physical repair"
        ),

        "checklist": [
            "1. OTDR immediately from OLT: locate fiber break distance (shown in meters)",
            "2. GPS the break location using OTDR distance + known cable route map",
            "3. Dispatch fusion splicing team with 40km-range OTDR + splice kit",
            "4. Expose fiber duct at break point — avoid further damage to adjacent cables",
            "5. Perform fiber fusion splice: loss target < 0.1 dB per splice",
            "6. Re-OTDR after splice to confirm break eliminated",
            "7. Restore OLT optical signal — confirm ONTs re-register",
            "8. BGP reconvergence: wait 2–3 minutes for MPLS path to restore",
            "9. Verify with NOC: all GP IPs reachable, BGP routes back in table",
            "10. Document break cause (construction, rodent, flood) for asset record",
        ],

        "noc_commands": [
            "show bgp summary                              # BGP neighbor state",
            "show ip bgp neighbors <CSC-PE-IP>            # Detailed BGP session info",
            "show mpls ldp neighbor                        # LDP session status",
            "ping <GP-IP> repeat 5                        # Test reachability",
            "debug ip bgp <CSC-PE-IP> events              # BGP reconvergence trace",
            "show log | include 'LINK-3-UPDOWN'           # Physical link event log",
        ],
    },

    # ── 5. LEGACY DEVICE BOTTLENECK ───────────────────────────────────────────
    "Legacy Device Bottleneck": {
        "primary_layer":    2,
        "affected_layers":  [2, 3],
        "cascade_layers":   [4, 5, 6, 7],
        "root_layer":       2,
        "remediation_team": "noc_l2_engineer",

        "diagnosis": (
            "ROOT CAUSE — Layer 2 Data Link: OLT or GP Ring switch aging ASIC exhausted.\n\n"
            "TANFINET IMPACT PATH:\n"
            "  Legacy OLT switching ASIC: MAC address table capacity exceeded\n"
            "  → Hardware forwarding (TCAM) overflows → packets punted to CPU\n"
            "  → OLT CPU spikes to 95–99% handling software switching\n"
            "  → L2 frame forwarding rate collapses despite physical link up\n"
            "  → GP Ring 10G switch starts dropping frames (buffer overflow)\n"
            "  → Block Ring 100G router sees low utilization despite customer complaints\n"
            "    (contradiction: BW% low but services slow — classic L2 bottleneck)\n"
            "  → S-NOC: 'CAM table 99% full' alarm + CPU high alarm\n\n"
            "SNMP SIGNATURE:\n"
            "  CPU ≈ 97–99% (ASIC punting to software)\n"
            "  Memory ≈ 95–97% (MAC table + ARP cache overflow)\n"
            "  bandwidth_util = 10–20% ONLY (despite capable physical link)\n"
            "  packet_loss = 15–30% (random drops in software path)\n\n"
            "LAYER CASCADE:\n"
            "  L2 MAC overflow → L3 routing degraded (CPU too busy to process OSPF)\n"
            "  → L4 TCP sessions timing out → L7 customer services slow/disconnecting\n"
            "  IMPORTANT: Physical (L1) is healthy — link is UP, optical power normal"
        ),

        "checklist": [
            "1. This is a NOC remote fix — field visit NOT required initially",
            "2. SSH into OLT/switch: check CAM table — 'show mac-address-table count'",
            "3. Immediate workaround: 'clear mac-address-table dynamic' → CPU relief",
            "4. Reduce MAC aging timer: 'mac-address-table aging-time 150'",
            "5. Enable IP Source Guard or dynamic ARP inspection to reduce spurious MACs",
            "6. Check if any GP is broadcasting excessive traffic (STP TC storm?)",
            "7. If CPU stays > 90% after clear: schedule hardware replacement",
            "8. Long-term: replace with OLT supporting hardware TCAM > 32K MAC entries",
        ],

        "noc_commands": [
            "show mac-address-table count                   # TCAM utilization %",
            "show mac-address-table                        # Full MAC table dump",
            "clear mac-address-table dynamic               # Immediate CPU relief",
            "show processes cpu sorted | head 20           # Top CPU consumers",
            "show memory summary                           # Memory pressure",
            "show platform tcam utilization                # ASIC table fill level",
            "show spanning-tree detail | include TC        # Check for STP TC storm",
            "mac-address-table aging-time 150              # Reduce aging (config mode)",
        ],
    },

    # ── 6. TRAFFIC CONGESTION ─────────────────────────────────────────────────
    "Traffic Congestion": {
        "primary_layer":    3,
        "affected_layers":  [3],
        "cascade_layers":   [4, 5, 6, 7],
        "root_layer":       3,
        "remediation_team": "noc_l2_engineer",

        "diagnosis": (
            "ROOT CAUSE — Layer 3 Network: Block Ring 100G or Agg Router QoS policy saturation.\n\n"
            "TANFINET IMPACT PATH:\n"
            "  GP Ring 10G aggregate traffic exceeds contracted CIR on Block Ring uplink\n"
            "  → Agg Router QoS policer activates: drops non-conforming packets\n"
            "  → MPLS CSC leased bandwidth pipe saturated\n"
            "  → Internet-bound traffic from ONTs starts competing for same pipe\n"
            "  → QoS class EF (VoIP) deprioritized if policy misconfigured\n"
            "  → Block Ring 100G link: utilization 99–100%\n"
            "  → S-NOC: 'QoS policer drop rate > 30%' alarm\n"
            "  → Customers in all GPs under this OLT experience slow internet\n\n"
            "SNMP SIGNATURE:\n"
            "  bandwidth_util ≈ 98–100% (saturation)\n"
            "  CPU ≈ 90–95% (QoS processing load)\n"
            "  packet_loss ≈ 25–40% (policer drops, not fiber loss)\n"
            "  latency_ms = moderate (100–300ms — queuing delay)\n"
            "  PHYSICAL LAYER: Completely healthy — no optical alarms\n\n"
            "LAYER CASCADE:\n"
            "  L3 QoS congestion → L4 TCP CWND throttled (sees packet loss as congestion)\n"
            "  → L7 customer: slow page loads, video buffering, VoIP jitter\n"
            "  NOTE: This is a CAPACITY / POLICY issue, not a hardware failure"
        ),

        "checklist": [
            "1. Fully remediable remotely — no field dispatch needed",
            "2. Identify which class of traffic is being dropped (use 'show policy-map int')",
            "3. Temporarily increase CIR on QoS policy if upstream capacity allows",
            "4. Check if a GP is generating unexpected traffic burst (BitTorrent, DDoS source?)",
            "5. Apply WRED on non-critical classes to reduce tail-drop impact on TCP",
            "6. Coordinate with CSC ISP: request temporary CIR upgrade",
            "7. Long-term: plan capacity upgrade — block ring 100G may need 400G",
        ],

        "noc_commands": [
            "show policy-map interface GigabitEthernet0/0   # Class drop counters",
            "show interfaces GigabitEthernet0/0 | include rate  # Real-time BW",
            "show queue GigabitEthernet0/0                  # Queue depth",
            "show ip cef summary                            # CEF forwarding load",
            "# Temporary fix — increase CIR:",
            "policy-map GPON-HQ-REVISED",
            "  class DSCP-EF",
            "    priority 600000   ! Increase VoIP BW",
            "  class DSCP-AF41",
            "    bandwidth 400000  ! Increase video BW",
            "show policy-map interface GigabitEthernet0/0   # Verify new policy applied",
        ],
    },
}


# ═══════════════════════════════════════════════════════════════════════════════
# OSI MAPPER CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class OSIMapper:
    """
    Maps a fault type to its OSI layers and returns full diagnostic context
    tailored to TANFINET BharatNet architecture.
    """

    def map(self, fault_type: str) -> dict:
        """
        Map a fault type to OSI layer data.

        Args:
            fault_type: One of the 6 TANFINET fault types

        Returns:
            dict with:
                layer           - primary OSI layer number (1-7)
                layer_name      - layer name string
                affected_layers - list of directly affected layer numbers
                cascade_layers  - list of cascade-failing layer numbers
                remediation_team - 'field_engineer' or 'noc_l2_engineer'
                diagnosis       - detailed multi-line diagnostic text
                checklist - ordered list of remediation steps
                noc_commands    - CLI commands for remote fix
                osi_stack       - dict for dashboard rendering
        """
        mapping = FAULT_OSI_MAP.get(fault_type)

        if not mapping:
            # Default unknown fault to L1
            mapping = FAULT_OSI_MAP["Hardware Defect"]

        primary     = mapping["primary_layer"]
        affected    = mapping["affected_layers"]
        cascade     = mapping["cascade_layers"]
        team        = mapping["remediation_team"]

        # Build the 7-layer stack state dict for dashboard
        osi_stack = {}
        for ln in range(1, 8):
            layer_def = OSI_LAYERS[ln]
            if ln in affected:
                status = "fault"
            elif ln in cascade:
                status = "cascade"
            else:
                status = "ok"

            osi_stack[ln] = {
                "name":        layer_def["name"],
                "description": layer_def["description"],
                "protocols":   layer_def["protocols"],
                "symptoms":    layer_def["symptoms"],
                "status":      status,
                "color":       layer_def["color"],
                "tanfinet_hw": layer_def.get("tanfinet_hardware", []),
            }

        return {
            "layer":              primary,
            "layer_name":         OSI_LAYERS[primary]["name"],
            "affected_layers":    affected,
            "cascade_layers":     cascade,
            "remediation_team":   team,
            "diagnosis":          mapping["diagnosis"],
            "checklist":    mapping.get("checklist", []),
            "noc_commands":       mapping.get("noc_commands", []),
            "osi_stack":          osi_stack,
            "fault_type":         fault_type,
        }

    def get_stack_for_dashboard(self, fault_type: str) -> dict:
        """Shorthand for dashboard rendering — returns just the osi_stack."""
        return self.map(fault_type)["osi_stack"]

    def get_stack_state(self, fault_type: str) -> dict:
        """
        Alias for get_stack_for_dashboard() — called by fusion.py and test_all.py.
        Returns the 7-layer osi_stack dict keyed by layer number (1–7).
        """
        return self.map(fault_type)["osi_stack"]


# ── Quick test ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    mapper = OSIMapper()
    for ft in FAULT_OSI_MAP.keys():
        result = mapper.map(ft)
        print(f"\n{'='*60}")
        print(f"Fault: {ft}")
        print(f"  Primary Layer : L{result['layer']} {result['layer_name']}")
        print(f"  Affected      : {result['affected_layers']}")
        print(f"  Cascade       : {result['cascade_layers']}")
        print(f"  Team          : {result['remediation_team']}")
        print(f"  Checklist     : {len(result['checklist'])} steps")
        print(f"  NOC Commands  : {len(result['noc_commands'])} commands")
    print("\n✓ OSI Mapper test complete")