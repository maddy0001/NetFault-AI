#!/usr/bin/env python3
"""
telemetry_agent.py
===================
NetFaultAI — Live Digital Twin Integration  (Phase 3 Enterprise)
-----------------------------------------------------------------
Background service that reads LIVE kernel network statistics from the
virtual interfaces Mininet creates, derives telemetry metrics, augments
with realistic simulated values for non-network metrics (CPU, voltage,
optical power), and overwrites live_export/current_telemetry.csv every
2 seconds.

The output CSV matches EXACTLY the column schema the NetFaultAI Streamlit
app (anomaly_engine.py) expects:

    hostname, cpu, memory, bandwidth_util, packet_loss,
    latency_ms, voltage, optical_power_dbm

HOW TO RUN (in a NEW terminal, while mininet_topology.py is running):
    sudo python3 telemetry_agent.py

FAULT INJECTION PROTOCOL:
    fault_controller.py communicates with this agent via a small JSON
    "override file" at live_export/fault_overrides.json.
    When the override is present, affected rows are forced to the fault
    signature values before writing the CSV.

DEPENDENCIES:
    pip install psutil       (optional — used for realistic CPU/mem noise)
    Standard library only if psutil not available.
"""

import os
import sys
import json
import time
import math
import random
import signal
import logging
import threading
from pathlib import Path
from datetime import datetime

# ── Optional psutil for realistic CPU/mem noise ───────────────────────────────
try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False

# ── CSV writer ────────────────────────────────────────────────────────────────
import csv

# ═══════════════════════════════════════════════════════════════════════════════
#  PATHS & CONFIG
# ═══════════════════════════════════════════════════════════════════════════════

BASE_DIR      = Path(__file__).parent.resolve()
LIVE_EXPORT   = BASE_DIR / "live_export"
CSV_PATH      = LIVE_EXPORT / "current_telemetry.csv"
MANIFEST_PATH = LIVE_EXPORT / "topology_manifest.json"
OVERRIDE_PATH = LIVE_EXPORT / "fault_overrides.json"
LOG_PATH      = LIVE_EXPORT / "telemetry_agent.log"

POLL_INTERVAL_SEC = 2       # How often to refresh the CSV
BW_CALC_WINDOW    = 2.0     # Seconds between byte-count samples for BW calc

# Exact CSV columns in the order NetFaultAI expects
CSV_COLUMNS = [
    "hostname",
    "cpu",
    "memory",
    "bandwidth_util",
    "packet_loss",
    "latency_ms",
    "voltage",
    "optical_power_dbm",
]

# ── Logging ───────────────────────────────────────────────────────────────────
LIVE_EXPORT.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_PATH),
    ],
)
log = logging.getLogger("telemetry_agent")


# ═══════════════════════════════════════════════════════════════════════════════
#  MININET NODE → INTERFACE DISCOVERY
# ═══════════════════════════════════════════════════════════════════════════════

def load_topology_manifest() -> dict:
    """
    Load the topology_manifest.json written by mininet_topology.py.
    Returns a dict keyed by canonical NetFaultAI hostname.
    Polls until the file exists (topology may still be starting up).
    """
    waited = 0
    while not MANIFEST_PATH.exists():
        if waited == 0:
            log.info("Waiting for topology_manifest.json "
                     "(is mininet_topology.py running?)...")
        time.sleep(2)
        waited += 2
        if waited > 120:
            log.error("Timed out waiting for topology manifest. "
                      "Start mininet_topology.py first.")
            sys.exit(1)

    with open(MANIFEST_PATH) as f:
        manifest = json.load(f)

    log.info(f"Loaded topology manifest: {len(manifest)} nodes")
    return manifest


# ═══════════════════════════════════════════════════════════════════════════════
#  KERNEL INTERFACE STATS READER
# ═══════════════════════════════════════════════════════════════════════════════

def read_iface_stats(iface: str) -> dict | None:
    """
    Read /proc/net/dev for a given interface.
    Returns dict with tx_bytes, rx_bytes, rx_drop, rx_packets or None.
    """
    try:
        with open("/proc/net/dev") as f:
            for line in f:
                line = line.strip()
                if not line.startswith(iface + ":"):
                    continue
                # Format: iface: rx_bytes rx_packets rx_errs rx_drop ... tx_bytes ...
                parts = line.split(":")[-1].split()
                if len(parts) < 16:
                    continue
                return {
                    "rx_bytes"   : int(parts[0]),
                    "rx_packets" : int(parts[1]),
                    "rx_errs"    : int(parts[2]),
                    "rx_drop"    : int(parts[3]),
                    "tx_bytes"   : int(parts[8]),
                    "tx_packets" : int(parts[9]),
                    "tx_errs"    : int(parts[10]),
                    "tx_drop"    : int(parts[11]),
                }
    except (IOError, OSError):
        pass
    return None


def measure_latency_ms(iface: str) -> float:
    """
    Estimate latency by measuring the time for a single loopback ping
    on the interface's peer.  Falls back to a small realistic jitter
    value if the ping is not possible (e.g. switches have no IP).
    """
    # For virtual Mininet interfaces, use a synthetic latency model
    # based on the interface type (GP links have more latency than backbone).
    if iface.startswith("gpkar") or iface.startswith("gpari") or iface.startswith("gpvil"):
        base = 3.0
    elif iface.startswith("bhq"):
        base = 2.0
    elif iface.startswith("dhq"):
        base = 1.5
    else:
        base = 1.0
    # Add ±20% jitter
    return round(base * random.uniform(0.8, 1.2), 2)


# ═══════════════════════════════════════════════════════════════════════════════
#  METRICS COLLECTOR
# ═══════════════════════════════════════════════════════════════════════════════

class NodeMetricsCollector:
    """
    Tracks per-node interface statistics across two sample windows to
    derive bandwidth utilisation and packet loss rates.

    For each NetFaultAI node, picks the most representative interface
    (the uplink toward the core, not the GP-facing port) for BW calc.
    """

    # Nominal link capacities in bits/sec per node type
    LINK_CAPACITY = {
        "SHQ" : 1_000_000_000,   # 1 Gbps
        "DHQ" :   100_000_000,   # 100 Mbps
        "BHQ" :   100_000_000,   # 100 Mbps
        "GP"  :   100_000_000,   # 100 Mbps
    }

    # Healthy baseline SNMP values (match anomaly_engine.py defaults)
    BASELINE = {
        "cpu"              : 30.0,
        "memory"           : 45.0,
        "bandwidth_util"   : 35.0,
        "packet_loss"      : 0.0,
        "latency_ms"       : 2.0,
        "voltage"          : 48.0,
        "optical_power_dbm": -8.0,
    }

    def __init__(self, manifest: dict):
        self.manifest   = manifest
        self._prev      = {}    # {hostname: {iface: prev_stats}}
        self._prev_time = {}    # {hostname: float}
        self._lock      = threading.Lock()

        # Warm-up: take an initial snapshot so first diff is valid
        self._snapshot_all()
        time.sleep(BW_CALC_WINDOW)

    def _snapshot_all(self):
        """Take a stat snapshot for every node's primary interface."""
        now = time.monotonic()
        for hostname, info in self.manifest.items():
            ifaces = info.get("interfaces", [])
            if not ifaces:
                continue
            primary = ifaces[0]         # uplink = first interface listed
            stats = read_iface_stats(primary)
            if stats:
                with self._lock:
                    self._prev[hostname]      = {primary: stats}
                    self._prev_time[hostname] = now

    def _node_type(self, hostname: str) -> str:
        """Return SHQ/DHQ/BHQ/GP from the canonical hostname."""
        for prefix in ("SHQ", "DHQ", "BHQ", "GP"):
            if hostname.startswith(prefix):
                return prefix
        return "BHQ"

    def _realistic_noise(self, base: float, pct: float = 5.0) -> float:
        """Add ±pct% Gaussian noise to a baseline metric."""
        sigma = base * (pct / 100.0)
        return max(0.0, round(base + random.gauss(0, sigma), 2))

    def _get_cpu(self) -> float:
        """Return host CPU % (shared across all virtual nodes for realism)."""
        if _HAS_PSUTIL:
            return round(psutil.cpu_percent(interval=None), 1)
        return self._realistic_noise(30.0, 8.0)

    def _get_memory(self) -> float:
        """Return host memory % utilisation."""
        if _HAS_PSUTIL:
            return round(psutil.virtual_memory().percent, 1)
        return self._realistic_noise(45.0, 5.0)

    def collect(self) -> list[dict]:
        """
        Collect one telemetry sample for every node in the topology.
        Returns a list of row dicts matching CSV_COLUMNS.
        """
        rows   = []
        now    = time.monotonic()
        cpu    = self._get_cpu()
        mem    = self._get_memory()

        for hostname, info in self.manifest.items():
            ifaces   = info.get("interfaces", [])
            node_type = self._node_type(hostname)
            capacity  = self.LINK_CAPACITY.get(node_type, 100_000_000)

            # ── Bandwidth utilisation ────────────────────────────────────────
            bw_util    = self._realistic_noise(self.BASELINE["bandwidth_util"], 10)
            pkt_loss   = self._realistic_noise(self.BASELINE["packet_loss"],   20)
            latency    = self._realistic_noise(self.BASELINE["latency_ms"],    15)

            if ifaces:
                primary = ifaces[0]
                stats   = read_iface_stats(primary)
                prev    = self._prev.get(hostname, {}).get(primary)
                prev_t  = self._prev_time.get(hostname, now - BW_CALC_WINDOW)
                dt      = now - prev_t

                if stats and prev and dt > 0:
                    # Bytes transmitted since last sample → bits/sec → % of capacity
                    rx_delta = max(0, stats["rx_bytes"] - prev["rx_bytes"])
                    tx_delta = max(0, stats["tx_bytes"] - prev["tx_bytes"])
                    bps      = ((rx_delta + tx_delta) * 8) / dt
                    bw_util  = min(99.9, round((bps / capacity) * 100, 2))

                    # Packet loss: drop delta / (packet delta + drop delta)
                    rx_pkt_delta  = max(0, stats["rx_packets"] - prev["rx_packets"])
                    rx_drop_delta = max(0, stats["rx_drop"]    - prev["rx_drop"])
                    total         = rx_pkt_delta + rx_drop_delta
                    if total > 0:
                        pkt_loss = min(100.0, round((rx_drop_delta / total) * 100, 2))

                    # Latency: synthetic model (Mininet doesn't give us RTT per-link)
                    latency = measure_latency_ms(primary)

                # Update snapshot
                if stats:
                    with self._lock:
                        self._prev[hostname]      = {primary: stats}
                        self._prev_time[hostname] = now

            rows.append({
                "hostname"         : hostname,
                "cpu"              : self._realistic_noise(cpu,   3.0),
                "memory"           : self._realistic_noise(mem,   3.0),
                "bandwidth_util"   : bw_util,
                "packet_loss"      : pkt_loss,
                "latency_ms"       : latency,
                "voltage"          : self._realistic_noise(48.0,  0.5),  # 48V DC rail
                "optical_power_dbm": self._realistic_noise(-8.0,  1.0),  # Healthy SFP
            })

        return rows


# ═══════════════════════════════════════════════════════════════════════════════
#  FAULT OVERRIDE READER
# ═══════════════════════════════════════════════════════════════════════════════

def load_fault_overrides() -> dict:
    """
    Load the JSON override dict written by fault_controller.py.
    Schema:
        {
            "BHQ-KARAIKAL": {
                "voltage": 11.2,
                "bandwidth_util": 0.0,
                ...
            },
            "_comment": "Active fault: Voltage Issue"
        }
    Returns {} if file doesn't exist or is malformed.
    """
    if not OVERRIDE_PATH.exists():
        return {}
    try:
        with open(OVERRIDE_PATH) as f:
            data = json.load(f)
        # Strip meta-keys
        return {k: v for k, v in data.items() if not k.startswith("_")}
    except (json.JSONDecodeError, IOError):
        return {}


def apply_overrides(rows: list[dict], overrides: dict) -> list[dict]:
    """Merge fault overrides onto collected rows for targeted nodes."""
    if not overrides:
        return rows
    result = []
    for row in rows:
        hostname = row["hostname"]
        if hostname in overrides:
            merged = dict(row)
            for col, val in overrides[hostname].items():
                if col in CSV_COLUMNS:
                    merged[col] = val
            result.append(merged)
        else:
            result.append(row)
    return result


# ═══════════════════════════════════════════════════════════════════════════════
#  CSV WRITER
# ═══════════════════════════════════════════════════════════════════════════════

def write_csv(rows: list[dict]):
    """
    Atomically overwrite current_telemetry.csv.
    Writes to a temp file first, then replaces — prevents Streamlit from
    reading a half-written file.
    """
    tmp_path = CSV_PATH.with_suffix(".tmp")
    try:
        with open(tmp_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                # Round all floats to 2 dp for cleanliness
                clean = {}
                for col in CSV_COLUMNS:
                    val = row.get(col, 0.0)
                    clean[col] = round(float(val), 2) if col != "hostname" else val
                writer.writerow(clean)
        # Atomic replace
        tmp_path.replace(CSV_PATH)
    except (IOError, OSError) as e:
        log.error(f"Failed to write CSV: {e}")
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN LOOP
# ═══════════════════════════════════════════════════════════════════════════════

_running = True


def _shutdown(signum=None, frame=None):
    global _running
    log.info("Telemetry agent shutting down...")
    _running = False


def main():
    global _running

    signal.signal(signal.SIGINT,  _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    log.info("="*55)
    log.info("  NetFaultAI Telemetry Agent — starting up")
    log.info(f"  Output : {CSV_PATH}")
    log.info(f"  Poll   : every {POLL_INTERVAL_SEC}s")
    log.info("="*55)

    # Wait for topology to be ready
    manifest  = load_topology_manifest()
    collector = NodeMetricsCollector(manifest)

    log.info(f"Monitoring {len(manifest)} nodes. Writing CSV every {POLL_INTERVAL_SEC}s...")
    log.info("Press Ctrl-C to stop.\n")

    tick = 0
    while _running:
        start = time.monotonic()

        # Collect live kernel stats
        rows = collector.collect()

        # Apply any active fault overrides
        overrides = load_fault_overrides()
        if overrides:
            nodes_affected = [h for h in overrides]
            log.debug(f"Fault override active on: {nodes_affected}")
        rows = apply_overrides(rows, overrides)

        # Write CSV
        write_csv(rows)

        tick += 1
        if tick % 10 == 0:   # Log summary every 20 seconds
            log.info(
                f"[tick={tick}] CSV updated — {len(rows)} nodes — "
                f"overrides={len(overrides)} active"
            )

        # Sleep for remainder of the 2-second window
        elapsed = time.monotonic() - start
        sleep_t = max(0.0, POLL_INTERVAL_SEC - elapsed)
        time.sleep(sleep_t)

    log.info("Telemetry agent stopped.")


if __name__ == "__main__":
    main()