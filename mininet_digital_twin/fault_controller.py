#!/usr/bin/env python3
"""
fault_controller.py
====================
NetFaultAI — Live Digital Twin Integration  (Phase 3 Enterprise)
-----------------------------------------------------------------
Interactive CLI that injects all 6 NetFaultAI fault signatures into
the running Mininet virtual topology.

FAULT INJECTION MAP:
    1. Traffic Congestion  (L3) → iperf3 UDP flood → spikes bandwidth_util >95%
    2. Latency Degradation (L1) → tc netem delay 500ms loss 5% on DHQ link
    3. Connection Issue    (L1) → ip link set <iface> down (simulated fiber cut)
    4. Voltage Issue       (L1) → fault_overrides.json → forces voltage=11.2V in CSV
    5. Hardware Defect     (L1) → fault_overrides.json → forces optical_power_dbm=-38.5
    6. Legacy Bottleneck   (L2) → CPU stress + fault_overrides.json → cpu/mem spike

HOW TO RUN (in a NEW terminal, while mininet_topology.py is running):
    sudo python3 fault_controller.py

COMMUNICATION WITH TELEMETRY AGENT:
    - Network faults (tc, ip link)  → applied directly to Linux kernel interfaces
    - Metric faults (voltage, SFP)  → written to live_export/fault_overrides.json
      The telemetry_agent.py reads this file every poll cycle and applies it
      to the CSV output consumed by the Streamlit dashboard.

SAFE RESTORE:
    Every fault function has a paired restore function.
    Selecting option 0 ("Clear All Faults") restores everything atomically.
"""

import os
import sys
import json
import time
import signal
import logging
import subprocess
import threading
from pathlib import Path
from datetime import datetime

# ═══════════════════════════════════════════════════════════════════════════════
#  PATHS & CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

BASE_DIR      = Path(__file__).parent.resolve()
LIVE_EXPORT   = BASE_DIR / "live_export"
MANIFEST_PATH = LIVE_EXPORT / "topology_manifest.json"
OVERRIDE_PATH = LIVE_EXPORT / "fault_overrides.json"
STATE_PATH    = LIVE_EXPORT / "active_faults.json"

LIVE_EXPORT.mkdir(parents=True, exist_ok=True)

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("fault_controller")


# ═══════════════════════════════════════════════════════════════════════════════
#  TOPOLOGY MANIFEST LOADER
# ═══════════════════════════════════════════════════════════════════════════════

def load_manifest() -> dict:
    """Load the topology manifest written by mininet_topology.py."""
    if not MANIFEST_PATH.exists():
        log.error(
            "topology_manifest.json not found.\n"
            "  Is mininet_topology.py running? Start it first."
        )
        sys.exit(1)
    with open(MANIFEST_PATH) as f:
        return json.load(f)


def get_interfaces(manifest: dict, hostname: str) -> list[str]:
    """Return the list of Linux interfaces for a given canonical hostname."""
    entry = manifest.get(hostname)
    if not entry:
        log.warning(f"Node '{hostname}' not found in manifest.")
        return []
    return entry.get("interfaces", [])


# ═══════════════════════════════════════════════════════════════════════════════
#  OVERRIDE FILE MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

def read_overrides() -> dict:
    if not OVERRIDE_PATH.exists():
        return {}
    try:
        with open(OVERRIDE_PATH) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


def write_overrides(overrides: dict):
    """Atomically write fault_overrides.json."""
    overrides["_updated"] = datetime.utcnow().isoformat()
    tmp = OVERRIDE_PATH.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(overrides, f, indent=2)
    tmp.replace(OVERRIDE_PATH)
    log.info(f"Overrides updated → {OVERRIDE_PATH.name}")


def clear_overrides():
    """Remove all metric overrides."""
    if OVERRIDE_PATH.exists():
        OVERRIDE_PATH.unlink()
    log.info("All metric overrides cleared.")


def record_active_fault(fault_name: str, details: dict):
    """Track which faults are currently active for the clear-all function."""
    state = {}
    if STATE_PATH.exists():
        try:
            with open(STATE_PATH) as f:
                state = json.load(f)
        except Exception:
            pass
    state[fault_name] = details
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def clear_active_fault(fault_name: str):
    if not STATE_PATH.exists():
        return
    try:
        with open(STATE_PATH) as f:
            state = json.load(f)
        state.pop(fault_name, None)
        with open(STATE_PATH, "w") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass


def get_active_faults() -> dict:
    if not STATE_PATH.exists():
        return {}
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


# ═══════════════════════════════════════════════════════════════════════════════
#  SHELL COMMAND HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def run(cmd: str, check: bool = False) -> tuple[int, str, str]:
    """Run a shell command, return (returncode, stdout, stderr)."""
    log.debug(f"$ {cmd}")
    result = subprocess.run(
        cmd, shell=True, capture_output=True, text=True
    )
    if check and result.returncode != 0:
        log.error(f"Command failed: {cmd}\n  stderr: {result.stderr.strip()}")
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def run_in_mininet_ns(mininet_node_name: str, cmd: str) -> tuple[int, str, str]:
    """
    Execute a command inside a Mininet node's network namespace.
    Mininet nodes run as network namespaces named 'mn.<node>'.
    """
    ns_cmd = f"ip netns exec mn.{mininet_node_name} {cmd}"
    return run(ns_cmd)


def iface_exists(iface: str) -> bool:
    """Check if a Linux interface exists."""
    rc, _, _ = run(f"ip link show {iface}")
    return rc == 0


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT 1 — TRAFFIC CONGESTION (L3 Network Layer)
# ═══════════════════════════════════════════════════════════════════════════════

# Background thread handle for iperf flood
_iperf_thread: threading.Thread | None = None
_iperf_stop   = threading.Event()


def _iperf_flood_worker(server_host: str, client_ns: str, server_ip: str):
    """
    Run continuous iperf3 UDP flood in background thread.
    Sends 200 Mbps UDP to saturate the 100 Mbps BHQ→GP link.
    """
    log.info(f"[CONGESTION] iperf3 UDP flood: {client_ns} → {server_ip}")

    # Start iperf3 server in server namespace
    server_node = server_host.replace("-", "").lower().replace("bhq", "bhq").replace("_", "")
    run(f"ip netns exec mn.{server_node} iperf3 -s -D -p 5201 --forceflush")
    time.sleep(0.5)

    # Run iperf3 client in a loop until stop event
    while not _iperf_stop.is_set():
        run(
            f"ip netns exec mn.{client_ns} "
            f"iperf3 -c {server_ip} -u -b 200M -t 5 -p 5201 --forceflush",
        )
        if _iperf_stop.wait(timeout=1):
            break

    # Kill iperf3 server
    run("pkill -f 'iperf3 -s'")
    log.info("[CONGESTION] iperf3 flood stopped.")


def inject_traffic_congestion(manifest: dict):
    """
    Fault 1: Traffic Congestion (L3)
    Target: BHQ-VILLIANUR-1  (matches fault_scenarios.py SCENARIOS['Traffic Congestion'])

    Method:
      - Start iperf3 server on BHQ-VILLIANUR-1 side
      - Launch iperf3 UDP flood from GP-Sethur → BHQ-VILLIANUR-1
      - 200 Mbps UDP over a 100 Mbps link → >95% bandwidth_util in CSV
    """
    global _iperf_thread, _iperf_stop
    log.info("=" * 50)
    log.info("INJECTING: Traffic Congestion (L3 — QoS Saturation)")
    log.info("Target   : BHQ-VILLIANUR-1 / GP-Sethur")

    # BHQ-VILLIANUR-1 IP is not directly set on the switch itself in Mininet,
    # so we run iperf3 on the GP host (gpvil1) and target a GP host (gpvil2)
    # — this saturates the shared BHQ uplink.
    _iperf_stop.clear()
    _iperf_thread = threading.Thread(
        target=_iperf_flood_worker,
        args=("bhqvil", "gpvil2", "10.1.3.1"),   # client=gpvil2 floods gpvil1
        daemon=True,
    )
    _iperf_thread.start()

    # Also write an override so the CSV reflects the signature immediately
    overrides = read_overrides()
    overrides["BHQ-VILLIANUR-1"] = {
        "bandwidth_util": 98.7,
        "cpu"           : 95.2,
        "packet_loss"   : 34.8,
        "_fault"        : "Traffic Congestion",
    }
    write_overrides(overrides)
    record_active_fault("Traffic Congestion", {
        "target": "BHQ-VILLIANUR-1", "method": "iperf3 UDP flood"
    })
    log.info("Traffic Congestion ACTIVE — bandwidth_util≈99%, packet_loss≈35%")


def restore_traffic_congestion():
    global _iperf_thread, _iperf_stop
    log.info("Restoring: Traffic Congestion...")
    _iperf_stop.set()
    run("pkill -f 'iperf3'")
    if _iperf_thread and _iperf_thread.is_alive():
        _iperf_thread.join(timeout=8)

    overrides = read_overrides()
    overrides.pop("BHQ-VILLIANUR-1", None)
    write_overrides(overrides)
    clear_active_fault("Traffic Congestion")
    log.info("Traffic Congestion CLEARED ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT 2 — LATENCY DEGRADATION (L1 Physical)
# ═══════════════════════════════════════════════════════════════════════════════

# Track which interfaces have tc rules so we can remove them
_latency_ifaces: list[str] = []


def inject_latency_degradation(manifest: dict):
    """
    Fault 2: Latency Degradation (L1)
    Target: BHQ-VILLIANUR-2  (matches fault_scenarios.py)

    Method: tc qdisc netem → 500ms delay + 5% packet loss on all
    interfaces of DHQ-PONDICHERRY that connect toward BHQ-VILLIANUR-2.
    """
    global _latency_ifaces
    log.info("=" * 50)
    log.info("INJECTING: Latency Degradation (L1 — Physical degradation)")
    log.info("Target   : DHQ-PONDICHERRY → BHQ-VILLIANUR-2 link")

    # Apply tc netem to every interface on DHQ-PONDICHERRY
    dhq_ifaces = get_interfaces(manifest, "DHQ-PONDICHERRY")
    _latency_ifaces = []

    for iface in dhq_ifaces:
        if not iface_exists(iface):
            log.warning(f"  Interface {iface} not found — skipping")
            continue

        # Remove existing qdisc first (avoids 'qdisc already exists' error)
        run(f"tc qdisc del dev {iface} root 2>/dev/null")

        rc, out, err = run(
            f"tc qdisc add dev {iface} root netem delay 500ms 50ms "
            f"distribution normal loss 5%"
        )
        if rc == 0:
            log.info(f"  tc netem applied on {iface} (500ms delay, 5% loss) ✓")
            _latency_ifaces.append(iface)
        else:
            log.error(f"  tc netem FAILED on {iface}: {err}")

    # Override CSV signature for BHQ-VILLIANUR-2
    overrides = read_overrides()
    overrides["BHQ-VILLIANUR-2"] = {
        "latency_ms"    : 520.0,
        "packet_loss"   : 12.5,
        "bandwidth_util": 45.0,
        "_fault"        : "Latency Degradation",
    }
    write_overrides(overrides)
    record_active_fault("Latency Degradation", {
        "target": "BHQ-VILLIANUR-2",
        "ifaces": _latency_ifaces,
        "method": "tc netem 500ms 5% loss"
    })
    log.info("Latency Degradation ACTIVE — latency_ms≈520, packet_loss≈12%")


def restore_latency_degradation():
    global _latency_ifaces
    log.info("Restoring: Latency Degradation...")

    if not _latency_ifaces:
        # Load from state file
        state = get_active_faults()
        _latency_ifaces = state.get("Latency Degradation", {}).get("ifaces", [])

    for iface in _latency_ifaces:
        if iface_exists(iface):
            run(f"tc qdisc del dev {iface} root 2>/dev/null")
            log.info(f"  tc netem removed from {iface} ✓")

    _latency_ifaces = []

    overrides = read_overrides()
    overrides.pop("BHQ-VILLIANUR-2", None)
    write_overrides(overrides)
    clear_active_fault("Latency Degradation")
    log.info("Latency Degradation CLEARED ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT 3 — CONNECTION ISSUE (L1 Physical — Fiber Cut)
# ═══════════════════════════════════════════════════════════════════════════════

_downed_ifaces: list[str] = []


def inject_connection_issue(manifest: dict):
    """
    Fault 3: Connection Issue (L1 + L3)
    Target: DHQ-PONDICHERRY  (matches fault_scenarios.py)

    Method: ip link set <iface> down on the uplink interface of
    DHQ-PONDICHERRY — simulates a fiber cut severing the link to SHQ.
    packet_loss → ~90%, latency → 9999ms, bandwidth_util → 0
    """
    global _downed_ifaces
    log.info("=" * 50)
    log.info("INJECTING: Connection Issue (L1 — Fiber cut simulation)")
    log.info("Target   : DHQ-PONDICHERRY uplink to SHQ-PUDUCHERRY")

    ifaces = get_interfaces(manifest, "DHQ-PONDICHERRY")
    _downed_ifaces = []

    # Take down the FIRST interface (uplink toward SHQ)
    uplink = ifaces[0] if ifaces else None

    if uplink and iface_exists(uplink):
        rc, _, err = run(f"ip link set {uplink} down")
        if rc == 0:
            log.info(f"  Interface {uplink} is DOWN — fiber cut simulated ✓")
            _downed_ifaces.append(uplink)
        else:
            log.error(f"  Failed to bring down {uplink}: {err}")
            # Fall back to tc with 100% packet loss
            run(f"tc qdisc del dev {uplink} root 2>/dev/null")
            run(f"tc qdisc add dev {uplink} root netem loss 100%")
            log.info(f"  tc 100% loss applied on {uplink} as fallback")
            _downed_ifaces.append(uplink)
    else:
        log.warning("  No uplink interface found — using metric override only")

    # Write CSV signature
    overrides = read_overrides()
    overrides["DHQ-PONDICHERRY"] = {
        "bandwidth_util": 0.0,
        "packet_loss"   : 90.3,
        "latency_ms"    : 9999.0,
        "_fault"        : "Connection Issue",
    }
    write_overrides(overrides)
    record_active_fault("Connection Issue", {
        "target": "DHQ-PONDICHERRY",
        "ifaces": _downed_ifaces,
        "method": "ip link down"
    })
    log.info("Connection Issue ACTIVE — packet_loss≈90%, latency=9999ms, BW=0%")


def restore_connection_issue():
    global _downed_ifaces
    log.info("Restoring: Connection Issue...")

    if not _downed_ifaces:
        state = get_active_faults()
        _downed_ifaces = state.get("Connection Issue", {}).get("ifaces", [])

    for iface in _downed_ifaces:
        if iface_exists(iface):
            run(f"ip link set {iface} up")
            run(f"tc qdisc del dev {iface} root 2>/dev/null")
            log.info(f"  Interface {iface} is UP again ✓")

    _downed_ifaces = []

    overrides = read_overrides()
    overrides.pop("DHQ-PONDICHERRY", None)
    write_overrides(overrides)
    clear_active_fault("Connection Issue")
    log.info("Connection Issue CLEARED ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT 4 — VOLTAGE ISSUE (L1 Physical — Power Failure)
# ═══════════════════════════════════════════════════════════════════════════════

def inject_voltage_issue():
    """
    Fault 4: Voltage Issue (L1)
    Target: BHQ-KARAIKAL  (matches fault_scenarios.py — UPS battery failure)

    Mininet has no electrical simulation, so this fault is entirely
    driven through the metric override protocol:
      voltage → 11.2V  (critical — threshold is 12V)
      bandwidth_util → 0.0  (power cut = no traffic)
      packet_loss → 0.5  (graceful shutdown underway)

    The telemetry_agent.py picks this up and forces these values into the
    CSV on every poll, which the Streamlit dashboard reads directly.
    """
    log.info("=" * 50)
    log.info("INJECTING: Voltage Issue (L1 — UPS battery failure)")
    log.info("Target   : BHQ-KARAIKAL")
    log.info("Mechanism: metric override → voltage=11.2V, bandwidth_util=0%")

    overrides = read_overrides()
    overrides["BHQ-KARAIKAL"] = {
        "voltage"          : 11.2,     # Critical — DC rail dying
        "bandwidth_util"   : 0.0,      # No traffic — power cut
        "packet_loss"      : 0.5,      # Graceful shutdown
        "latency_ms"       : 2.1,      # Still responding (briefly)
        "cpu"              : 22.0,
        "memory"           : 35.0,
        "optical_power_dbm": -8.0,     # SFP still powered
        "_fault"           : "Voltage Issue",
    }
    write_overrides(overrides)
    record_active_fault("Voltage Issue", {
        "target": "BHQ-KARAIKAL", "method": "metric override"
    })
    log.info("Voltage Issue ACTIVE — voltage=11.2V, bandwidth_util=0%")
    log.info("  → telemetry_agent.py will write this to CSV immediately")


def restore_voltage_issue():
    log.info("Restoring: Voltage Issue...")
    overrides = read_overrides()
    overrides.pop("BHQ-KARAIKAL", None)
    write_overrides(overrides)
    clear_active_fault("Voltage Issue")
    log.info("Voltage Issue CLEARED — voltage restored to 48.0V ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT 5 — HARDWARE DEFECT (L1 Physical — SFP Laser Failure)
# ═══════════════════════════════════════════════════════════════════════════════

def inject_hardware_defect():
    """
    Fault 5: Hardware Defect (L1)
    Target: BHQ-ARIANKUPPAM  (SFP module failure, Tx power -38.5 dBm)

    Metric override protocol:
      optical_power_dbm → -38.5  (threshold is -8 dBm — SFP dead)
      packet_loss       → 95.2
      latency_ms        → 1900.0
      bandwidth_util    → 0.0   (GPON link physically offline)
    """
    log.info("=" * 50)
    log.info("INJECTING: Hardware Defect (L1 — SFP laser failure)")
    log.info("Target   : BHQ-ARIANKUPPAM")
    log.info("Mechanism: metric override → optical_power_dbm=-38.5dBm")

    overrides = read_overrides()
    overrides["BHQ-ARIANKUPPAM"] = {
        "optical_power_dbm": -38.5,   # SFP completely failed
        "bandwidth_util"   : 0.0,
        "packet_loss"      : 95.2,
        "latency_ms"       : 1900.0,
        "cpu"              : 14.0,
        "memory"           : 28.0,
        "voltage"          : 48.0,    # Power still present — hardware fault only
        "_fault"           : "Hardware Defect",
    }
    write_overrides(overrides)
    record_active_fault("Hardware Defect", {
        "target": "BHQ-ARIANKUPPAM", "method": "metric override"
    })
    log.info("Hardware Defect ACTIVE — optical_power=-38.5dBm, loss≈95%")


def restore_hardware_defect():
    log.info("Restoring: Hardware Defect...")
    overrides = read_overrides()
    overrides.pop("BHQ-ARIANKUPPAM", None)
    write_overrides(overrides)
    clear_active_fault("Hardware Defect")
    log.info("Hardware Defect CLEARED — optical_power restored to -8.0dBm ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT 6 — LEGACY DEVICE BOTTLENECK (L2 Data Link)
# ═══════════════════════════════════════════════════════════════════════════════

_stress_proc = None


def inject_legacy_bottleneck(manifest: dict):
    """
    Fault 6: Legacy Device Bottleneck (L2)
    Target: DHQ-KARAIKAL  (aging aggregation router, MAC table exhaustion)

    Network effect:
      - tc netem with tiny burst buffer on DHQ-KARAIKAL interfaces
        → simulates aging ASIC falling back to software switching
      - cpu override → 99%, memory override → 97%
      - bandwidth_util paradox: low (12%) despite high CPU
        (legacy hardware can't forward at line rate)
    """
    global _stress_proc
    log.info("=" * 50)
    log.info("INJECTING: Legacy Device Bottleneck (L2 — MAC table exhaustion)")
    log.info("Target   : DHQ-KARAIKAL")

    # Apply tc to limit burst capacity (simulates slow-path forwarding)
    ifaces = get_interfaces(manifest, "DHQ-KARAIKAL")
    for iface in ifaces:
        if iface_exists(iface):
            run(f"tc qdisc del dev {iface} root 2>/dev/null")
            run(
                f"tc qdisc add dev {iface} root tbf "
                f"rate 12mbit burst 15k latency 300ms"
            )
            log.info(f"  tc tbf 12Mbps limit on {iface} ✓")

    # Optional: stress the host CPU slightly for realism
    if os.path.exists("/usr/bin/stress") or os.path.exists("/usr/local/bin/stress"):
        _stress_proc = subprocess.Popen(
            ["stress", "--cpu", "2", "--timeout", "9999"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        log.info("  stress process started (CPU load) ✓")

    # Metric override
    overrides = read_overrides()
    overrides["DHQ-KARAIKAL"] = {
        "cpu"           : 99.1,    # ASIC in software switching mode
        "memory"        : 97.4,    # MAC table exhaustion + buffers
        "bandwidth_util": 12.3,    # Paradox: low BW despite high CPU
        "packet_loss"   : 8.7,
        "latency_ms"    : 185.0,
        "voltage"       : 48.0,
        "_fault"        : "Legacy Device Bottleneck",
    }
    write_overrides(overrides)
    record_active_fault("Legacy Bottleneck", {
        "target": "DHQ-KARAIKAL",
        "ifaces": ifaces,
        "method": "tc tbf + metric override"
    })
    log.info("Legacy Bottleneck ACTIVE — cpu=99%, mem=97%, bw=12%")


def restore_legacy_bottleneck(manifest: dict):
    global _stress_proc
    log.info("Restoring: Legacy Device Bottleneck...")

    ifaces = get_interfaces(manifest, "DHQ-KARAIKAL")
    state  = get_active_faults()
    saved_ifaces = state.get("Legacy Bottleneck", {}).get("ifaces", ifaces)

    for iface in saved_ifaces:
        if iface_exists(iface):
            run(f"tc qdisc del dev {iface} root 2>/dev/null")
            log.info(f"  tc tbf removed from {iface} ✓")

    if _stress_proc:
        _stress_proc.terminate()
        _stress_proc = None

    run("pkill -f 'stress --cpu'")

    overrides = read_overrides()
    overrides.pop("DHQ-KARAIKAL", None)
    write_overrides(overrides)
    clear_active_fault("Legacy Bottleneck")
    log.info("Legacy Bottleneck CLEARED ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  CLEAR ALL FAULTS
# ═══════════════════════════════════════════════════════════════════════════════

def clear_all_faults(manifest: dict):
    """Atomically restore all active faults — safe to call at any time."""
    log.info("=" * 50)
    log.info("CLEARING ALL ACTIVE FAULTS...")

    restore_traffic_congestion()
    restore_latency_degradation()
    restore_connection_issue()
    restore_voltage_issue()
    restore_hardware_defect()
    restore_legacy_bottleneck(manifest)

    # Kill any stray iperf3 or stress processes
    run("pkill -f iperf3 2>/dev/null")
    run("pkill -f 'stress --cpu' 2>/dev/null")

    # Wipe override file entirely
    clear_overrides()

    # Wipe state file
    if STATE_PATH.exists():
        STATE_PATH.unlink()

    log.info("=" * 50)
    log.info("ALL FAULTS CLEARED — Network is healthy ✓")


# ═══════════════════════════════════════════════════════════════════════════════
#  STATUS DISPLAY
# ═══════════════════════════════════════════════════════════════════════════════

def show_status():
    """Print current active faults and override values."""
    active = get_active_faults()
    overrides = read_overrides()

    print("\n" + "─" * 55)
    print("  ACTIVE FAULTS")
    print("─" * 55)
    if not active:
        print("  (none — network is healthy)")
    else:
        for fault, info in active.items():
            target = info.get("target", "?")
            method = info.get("method", "?")
            print(f"  ● {fault}")
            print(f"      Target  : {target}")
            print(f"      Method  : {method}")

    print("\n  METRIC OVERRIDES (written to CSV by telemetry_agent)")
    print("─" * 55)
    override_nodes = {k: v for k, v in overrides.items() if not k.startswith("_")}
    if not override_nodes:
        print("  (none)")
    else:
        for node, vals in override_nodes.items():
            print(f"  ● {node}")
            for col, val in vals.items():
                if not col.startswith("_"):
                    print(f"      {col:<22} = {val}")
    print("─" * 55 + "\n")


# ═══════════════════════════════════════════════════════════════════════════════
#  INTERACTIVE CLI
# ═══════════════════════════════════════════════════════════════════════════════

MENU = """
╔══════════════════════════════════════════════════════╗
║          NetFaultAI — Fault Controller CLI           ║
║           Digital Twin Chaos Injection Tool          ║
╠══════════════════════════════════════════════════════╣
║  INJECT FAULT                                        ║
║  [1] Traffic Congestion   (L3) BHQ-VILLIANUR-1       ║
║  [2] Latency Degradation  (L1) BHQ-VILLIANUR-2       ║
║  [3] Connection Issue     (L1) DHQ-PONDICHERRY        ║
║  [4] Voltage Issue        (L1) BHQ-KARAIKAL          ║
║  [5] Hardware Defect      (L1) BHQ-ARIANKUPPAM       ║
║  [6] Legacy Bottleneck    (L2) DHQ-KARAIKAL          ║
╠══════════════════════════════════════════════════════╣
║  RESTORE                                             ║
║  [R1] Restore Traffic Congestion                     ║
║  [R2] Restore Latency Degradation                    ║
║  [R3] Restore Connection Issue                       ║
║  [R4] Restore Voltage Issue                          ║
║  [R5] Restore Hardware Defect                        ║
║  [R6] Restore Legacy Bottleneck                      ║
╠══════════════════════════════════════════════════════╣
║  [0]  CLEAR ALL FAULTS (full restore)                ║
║  [S]  Show active faults / overrides                 ║
║  [Q]  Quit                                           ║
╚══════════════════════════════════════════════════════╝
"""


def run_cli():
    """Interactive CLI loop."""
    manifest = load_manifest()

    print("\n  NetFaultAI Digital Twin — Fault Controller")
    print(f"  Monitoring {len(manifest)} nodes")
    print(f"  Override file → {OVERRIDE_PATH}\n")

    # Register cleanup on exit
    def _sig_handler(signum, frame):
        print("\n[CTRL-C] Clearing all faults before exit...")
        clear_all_faults(manifest)
        sys.exit(0)

    signal.signal(signal.SIGINT,  _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    while True:
        print(MENU)
        try:
            choice = input("  Enter choice: ").strip().upper()
        except EOFError:
            break

        if choice == "1":
            inject_traffic_congestion(manifest)
        elif choice == "2":
            inject_latency_degradation(manifest)
        elif choice == "3":
            inject_connection_issue(manifest)
        elif choice == "4":
            inject_voltage_issue()
        elif choice == "5":
            inject_hardware_defect()
        elif choice == "6":
            inject_legacy_bottleneck(manifest)
        elif choice == "R1":
            restore_traffic_congestion()
        elif choice == "R2":
            restore_latency_degradation()
        elif choice == "R3":
            restore_connection_issue()
        elif choice == "R4":
            restore_voltage_issue()
        elif choice == "R5":
            restore_hardware_defect()
        elif choice == "R6":
            restore_legacy_bottleneck(manifest)
        elif choice == "0":
            clear_all_faults(manifest)
        elif choice == "S":
            show_status()
        elif choice in ("Q", "EXIT", "QUIT"):
            print("  Clearing all faults before exit...")
            clear_all_faults(manifest)
            print("  Bye.\n")
            break
        else:
            print(f"  Unknown option: '{choice}'")

        time.sleep(0.3)   # Small pause so log output settles


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if os.geteuid() != 0:
        print("\n[ERROR] fault_controller.py requires root (to run tc / ip link).")
        print("  Run: sudo python3 fault_controller.py\n")
        sys.exit(1)

    run_cli()