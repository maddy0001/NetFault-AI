#!/usr/bin/env python3
"""
mininet_topology.py
====================
NetFaultAI — Live Digital Twin Integration  (Phase 3 Enterprise)
-----------------------------------------------------------------
Virtualises the Puducherry BharatNet 4-tier hierarchy inside Mininet.

ARCHITECTURE MAPPED:
    SHQ-PUDUCHERRY  (Core switch, 1 node)
        ├── DHQ-KARAIKAL     (Aggregation, 100 Mbps uplink from BHQs)
        │     └── BHQ-KARAIKAL   (Distribution OLT)
        │               ├── gp_kar1  (GP host – Ambagarathur)
        │               └── gp_kar2  (GP host – Edatheru)
        └── DHQ-PONDICHERRY  (Aggregation)
              ├── BHQ-ARIANKUPPAM (Distribution OLT)
              │         ├── gp_ari1  (GP host – Nallalapuram)
              │         └── gp_ari2  (GP host – Periyapattinam)
              └── BHQ-VILLIANUR1  (Distribution OLT)
                        ├── gp_vil1  (GP host – Sethur)
                        └── gp_vil2  (GP host – Vailankanni)

LINK BANDWIDTHS:
    SHQ → DHQ       : 1000 Mbps  (10 Gbps backbone, capped at 1G for Mininet)
    DHQ → BHQ       :  100 Mbps
    BHQ → GP host   :  100 Mbps  (GPON last-mile)

HOW TO RUN (inside WSL Ubuntu as root):
    sudo python3 mininet_topology.py

COMPANION SERVICES (run in separate terminals after topology starts):
    python3 telemetry_agent.py    # Scrapes live metrics → CSV
    python3 fault_controller.py   # Injects fault signatures interactively

CLEANUP:
    The script drops into Mininet CLI. Type 'exit' or Ctrl-D to clean up.
    Emergency cleanup if crashed: sudo mn -c
"""

import os
import sys
import signal
import atexit
import time

# ── Mininet imports ───────────────────────────────────────────────────────────
try:
    from mininet.net       import Mininet
    from mininet.node      import OVSKernelSwitch, Controller, RemoteController
    from mininet.link      import TCLink
    from mininet.topo      import Topo
    from mininet.log       import setLogLevel, info, error
    from mininet.cli       import CLI
    from mininet.util      import dumpNodeConnections, quietRun
    from mininet.clean     import cleanup
except ImportError as e:
    print(f"\n[ERROR] Mininet not installed or not running inside WSL/Linux.\n"
          f"  Install: sudo apt-get install mininet\n"
          f"  Detail : {e}\n")
    sys.exit(1)


# ═══════════════════════════════════════════════════════════════════════════════
#  TOPOLOGY CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class PuducherryBharatNetTopo(Topo):
    """
    Custom Mininet topology replicating the Puducherry BharatNet 4-tier hierarchy.

    Tier mapping:
        SHQ → OVSKernelSwitch (core)
        DHQ → OVSKernelSwitch (aggregation)
        BHQ → OVSKernelSwitch (distribution / OLT emulation)
        GP  → Mininet Host    (customer ONT emulation)
    """

    def build(self):
        """Declare all switches, hosts, and links with real-world BW parameters."""

        # ── TIER 1: SHQ — Core ───────────────────────────────────────────────
        # One core switch representing State HQ at Puducherry
        shq = self.addSwitch(
            "shq1",                     # Mininet name (no hyphens allowed in switch names)
            cls=OVSKernelSwitch,
            protocols="OpenFlow13",
            dpid="0000000000000001",
        )

        # ── TIER 2: DHQ — Aggregation ─────────────────────────────────────────
        dhq_kar = self.addSwitch(
            "dhqkar",
            cls=OVSKernelSwitch,
            protocols="OpenFlow13",
            dpid="0000000000000002",
        )
        dhq_pon = self.addSwitch(
            "dhqpon",
            cls=OVSKernelSwitch,
            protocols="OpenFlow13",
            dpid="0000000000000003",
        )

        # ── TIER 3: BHQ — Distribution / OLT ─────────────────────────────────
        bhq_kar = self.addSwitch(
            "bhqkar",
            cls=OVSKernelSwitch,
            protocols="OpenFlow13",
            dpid="0000000000000004",
        )
        bhq_ari = self.addSwitch(
            "bhqari",
            cls=OVSKernelSwitch,
            protocols="OpenFlow13",
            dpid="0000000000000005",
        )
        bhq_vil = self.addSwitch(
            "bhqvil",
            cls=OVSKernelSwitch,
            protocols="OpenFlow13",
            dpid="0000000000000006",
        )

        # ── TIER 4: GP Hosts — Customer ONT emulation ─────────────────────────
        # BHQ-KARAIKAL GPs: Ambagarathur + Edatheru
        gp_kar1 = self.addHost("gpkar1", ip="10.1.1.1/24", defaultRoute="via 10.1.1.254")
        gp_kar2 = self.addHost("gpkar2", ip="10.1.1.2/24", defaultRoute="via 10.1.1.254")

        # BHQ-ARIANKUPPAM GPs: Nallalapuram + Periyapattinam
        gp_ari1 = self.addHost("gpari1", ip="10.1.2.1/24", defaultRoute="via 10.1.2.254")
        gp_ari2 = self.addHost("gpari2", ip="10.1.2.2/24", defaultRoute="via 10.1.2.254")

        # BHQ-VILLIANUR-1 GPs: Sethur + Vailankanni
        gp_vil1 = self.addHost("gpvil1", ip="10.1.3.1/24", defaultRoute="via 10.1.3.254")
        gp_vil2 = self.addHost("gpvil2", ip="10.1.3.2/24", defaultRoute="via 10.1.3.254")

        # ── BACKBONE LINKS: SHQ ↔ DHQ — 1000 Mbps ────────────────────────────
        # BharatNet backbone: 10 Gbps physically, emulated at 1 Gbps
        backbone_opts = dict(
            cls=TCLink,
            bw=100,         # Mbps — capped at 100 to avoid HTB quantum warning in WSL kernel
            delay="1ms",
            loss=0,
            max_queue_size=100,
        )
        self.addLink(shq, dhq_kar, **backbone_opts)
        self.addLink(shq, dhq_pon, **backbone_opts)

        # ── AGGREGATION LINKS: DHQ ↔ BHQ — 100 Mbps ─────────────────────────
        agg_opts = dict(
            cls=TCLink,
            bw=100,         # Mbps — distribution uplink
            delay="2ms",
            loss=0,
            max_queue_size=100,
        )
        self.addLink(dhq_kar, bhq_kar, **agg_opts)
        self.addLink(dhq_pon, bhq_ari, **agg_opts)
        self.addLink(dhq_pon, bhq_vil, **agg_opts)

        # ── ACCESS LINKS: BHQ ↔ GP — 100 Mbps (GPON last-mile) ──────────────
        access_opts = dict(
            cls=TCLink,
            bw=10,          # Mbps — GPON last mile emulation (lower avoids HTB quantum warnings)
            delay="3ms",
            loss=0,
            max_queue_size=100,
        )
        self.addLink(bhq_kar, gp_kar1, **access_opts)
        self.addLink(bhq_kar, gp_kar2, **access_opts)
        self.addLink(bhq_ari, gp_ari1, **access_opts)
        self.addLink(bhq_ari, gp_ari2, **access_opts)
        self.addLink(bhq_vil, gp_vil1, **access_opts)
        self.addLink(bhq_vil, gp_vil2, **access_opts)


# ═══════════════════════════════════════════════════════════════════════════════
#  NODE NAME → NETFAULTAI HOSTNAME MAPPING
# ═══════════════════════════════════════════════════════════════════════════════

# Maps Mininet short names → NetFaultAI canonical hostnames
# These MUST match the node names in network_hierarchy.json exactly
NODE_MAP = {
    "shq1"   : "SHQ-PUDUCHERRY",
    "dhqkar" : "DHQ-KARAIKAL",
    "dhqpon" : "DHQ-PONDICHERRY",
    "bhqkar" : "BHQ-KARAIKAL",
    "bhqari" : "BHQ-ARIANKUPPAM",
    "bhqvil" : "BHQ-VILLIANUR-1",
    "gpkar1" : "GP-Ambagarathur",
    "gpkar2" : "GP-Edatheru",
    "gpari1" : "GP-Nallalapuram",
    "gpari2" : "GP-Periyapattinam",
    "gpvil1" : "GP-Sethur",
    "gpvil2" : "GP-Vailankanni",
}

# Reverse map for lookups by canonical name
REVERSE_NODE_MAP = {v: k for k, v in NODE_MAP.items()}


# ═══════════════════════════════════════════════════════════════════════════════
#  TOPOLOGY RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

# Global reference for safe cleanup from signal handlers
_net = None


def _emergency_cleanup(signum=None, frame=None):
    """Signal handler — ensure Mininet always cleans up kernel state."""
    global _net
    if _net:
        info("\n[CLEANUP] Signal received — stopping Mininet gracefully...\n")
        try:
            _net.stop()
        except Exception:
            pass
        _net = None
    cleanup()   # Remove stale OVS bridges / iptables rules
    sys.exit(0)


def write_topology_manifest(net):
    """
    Write a JSON manifest of running node names → interface names.
    The telemetry_agent.py and fault_controller.py use this to discover
    which Linux interfaces to monitor/modify without hardcoding.
    """
    import json

    manifest = {}
    for node_name, canonical in NODE_MAP.items():
        try:
            node = net.get(node_name)
            intfs = [str(i) for i in node.intfList() if str(i) != "lo"]
            manifest[canonical] = {
                "mininet_name" : node_name,
                "interfaces"   : intfs,
                "type"         : "host" if node_name.startswith("gp") else "switch",
            }
        except KeyError:
            pass

    manifest_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "live_export",
        "topology_manifest.json",
    )
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    info(f"[TOPOLOGY] Manifest written → {manifest_path}\n")


def run_topology():
    """Build and start the Puducherry BharatNet virtual network."""
    global _net

    setLogLevel("info")

    # Register cleanup handlers
    signal.signal(signal.SIGINT,  _emergency_cleanup)
    signal.signal(signal.SIGTERM, _emergency_cleanup)
    atexit.register(_emergency_cleanup)

    # Pre-clean any leftover state from previous runs
    info("[TOPOLOGY] Pre-cleaning stale Mininet state...\n")
    cleanup()

    info("[TOPOLOGY] Building Puducherry BharatNet virtual topology...\n")
    topo = PuducherryBharatNetTopo()

    # controller=None + standalone mode: OVS switches forward independently.
    # No external binary (controller / ovs-controller) is required.
    # This is the correct approach for WSL2 / Ubuntu without SDN tools.
    _net = Mininet(
        topo          = topo,
        controller    = None,       # No SDN controller binary needed
        link          = TCLink,
        switch        = OVSKernelSwitch,
        autoSetMacs   = True,
        autoStaticArp = True,
    )

    info("[TOPOLOGY] Starting network...\n")
    _net.start()

    # Set every OVS switch to standalone/failsafe mode.
    # In this mode each switch acts as a self-learning L2 bridge
    # with no controller connection required.
    info("[TOPOLOGY] Setting OVS switches to standalone mode...\n")
    for sw in _net.switches:
        sw.cmd(f"ovs-vsctl set-fail-mode {sw.name} standalone")
    info("[TOPOLOGY] All switches ready \u2713\n")


    # Verify all links are up
    info("[TOPOLOGY] Testing connectivity (ping SHQ → all nodes)...\n")
    loss = _net.ping(timeout="2")
    if loss > 0:
        info(f"[TOPOLOGY] Warning: {loss:.0f}% ping loss detected — check links\n")
    else:
        info("[TOPOLOGY] All nodes reachable ✓\n")

    # Dump connections for verification
    dumpNodeConnections(_net.hosts)

    # Write the interface manifest for companion services
    write_topology_manifest(_net)

    info("\n" + "="*60 + "\n")
    info("  NetFaultAI Digital Twin is RUNNING\n")
    info("  Topology: Puducherry BharatNet Phase-I\n")
    info(f"  Nodes   : {len(_net.switches)} switches + {len(_net.hosts)} GP hosts\n")
    info("\n  In NEW terminals, run:\n")
    info("    sudo python3 telemetry_agent.py     (scrapes live metrics)\n")
    info("    sudo python3 fault_controller.py    (injects faults)\n")
    info("\n  Type 'exit' or Ctrl-D to stop and clean up.\n")
    info("="*60 + "\n\n")

    # Drop into interactive CLI
    # Operators can run: pingall, iperf, sh ifconfig, etc.
    CLI(_net)

    # Reached when operator types 'exit' in CLI
    info("[TOPOLOGY] CLI exited — stopping network cleanly...\n")
    _net.stop()
    _net = None
    cleanup()
    info("[TOPOLOGY] Cleanup complete ✓\n")


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if os.geteuid() != 0:
        print("\n[ERROR] Mininet requires root privileges.")
        print("  Run: sudo python3 mininet_topology.py\n")
        sys.exit(1)

    run_topology()