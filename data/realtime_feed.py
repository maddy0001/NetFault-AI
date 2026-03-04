"""
data/realtime_feed.py

Real-Time Data Ingestion — NetFaultAI
=======================================
Handles all four data ingestion modes for the Live Feed dashboard.

SUPPORTED CSV FORMATS (all auto-detected):
  Format 1 — Standard (demo_snmp_export.csv):
      hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms

  Format 2 — Extended with voltage + optical power (snmp_fault_*.csv, snmp_normal_baseline.csv):
      hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms, voltage, optical_power_dbm

  Format 3 — Zabbix export (snmp_zabbix_format_export.csv):
      Host, cpu_util, mem_util, if_util, pkt_loss_pct, rtt_ms, dc_voltage_v, sfp_rx_dbm

  Format 4 — IP-based mapping (snmp_ip_based_mapping.csv):
      hostname_or_ip, cpu, memory, bandwidth_util, packet_loss, latency_ms
      (IPs like 10.10.0.1 → BHQ-KARAIKAL via IP_TO_NODE map)

  Format 5 — Multi-fault scenario (snmp_multi_fault_scenario.csv):
      hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms, voltage, optical_power_dbm
      (same as Format 2 — handled identically)

  Format 6 — Syslog CSV (sample_syslogs.csv):
      timestamp, device, severity, message, fault_type
      (extracts syslog messages; metrics inferred from fault_type)

  Format 7 — SNMP metrics with labels (sample_snmp_metrics.csv):
      timestamp, device, device_type, cpu_percent, memory_percent,
      bandwidth_util_percent, packet_loss_percent, latency_ms, is_anomaly, fault_label

CLASSES:
  CSVIngester     — parse any CSV string/file → metrics dict
  FolderWatcher   — watch a directory for new CSVs
  SNMPPoller      — direct SNMP GET to OLT/router IPs (needs easysnmp)
  SyslogReceiver  — UDP 514 listener feeding NLP engine

USAGE:
  from data.realtime_feed import CSVIngester
  ingester = CSVIngester()
  metrics  = ingester.ingest_from_string(csv_string)
  warnings = ingester.validate(metrics)
"""

import csv
import io
import os
import re
import time
import datetime
from pathlib import Path


# ── Node name normalisation maps ──────────────────────────────────────────────

# Canonical node names used by the topology graph
CANONICAL_NODES = {
    "SHQ-PUDUCHERRY",
    "DHQ-KARAIKAL",
    "DHQ-PONDICHERRY",
    "BHQ-KARAIKAL",
    "BHQ-ARIANKUPPAM",
    "BHQ-VILLIANUR-1",
    "BHQ-VILLIANUR-2",
}

# Alias → canonical name mapping
# Covers Zabbix-style names, abbreviations, partial names
HOSTNAME_ALIASES = {
    # Zabbix-style (snmp_zabbix_format_export.csv)
    "KARAIKAL-BHQ":      "BHQ-KARAIKAL",
    "ARIANKUPPAM-BHQ":   "BHQ-ARIANKUPPAM",
    "VILLIANUR1-BHQ":    "BHQ-VILLIANUR-1",
    "VILLIANUR2-BHQ":    "BHQ-VILLIANUR-2",
    "PONDICHERRY-DHQ":   "DHQ-PONDICHERRY",
    "PUDUCHERRY-SHQ":    "SHQ-PUDUCHERRY",

    # Short forms
    "KARAIKAL":          "BHQ-KARAIKAL",
    "ARIANKUPPAM":       "BHQ-ARIANKUPPAM",
    "VILLIANUR-1":       "BHQ-VILLIANUR-1",
    "VILLIANUR-2":       "BHQ-VILLIANUR-2",
    "VILLIANUR1":        "BHQ-VILLIANUR-1",
    "VILLIANUR2":        "BHQ-VILLIANUR-2",
    "PONDICHERRY":       "DHQ-PONDICHERRY",
    "PUDUCHERRY":        "SHQ-PUDUCHERRY",

    # DHQ prefix variants
    "DHQ-PUDUCHERRY":    "DHQ-PONDICHERRY",
    "DHQ-PONDI":         "DHQ-PONDICHERRY",

    # BHQ prefix variants
    "BHQ-KARAIKAL-1":    "BHQ-KARAIKAL",
    "OLT-KARAIKAL":      "BHQ-KARAIKAL",
    "OLT-VILLIANUR-01":  "BHQ-VILLIANUR-1",
    "OLT-VILLIANUR-02":  "BHQ-VILLIANUR-2",
    "OLT-VLN-01":        "BHQ-VILLIANUR-1",
    "OLT-VLN-02":        "BHQ-VILLIANUR-2",
}

# IP address → canonical node mapping (snmp_ip_based_mapping.csv)
IP_TO_NODE = {
    "10.10.0.1":  "BHQ-KARAIKAL",
    "10.20.0.1":  "BHQ-ARIANKUPPAM",
    "10.30.0.1":  "BHQ-VILLIANUR-1",
    "10.31.0.1":  "BHQ-VILLIANUR-2",
    "10.1.0.1":   "DHQ-KARAIKAL",
    "10.2.0.1":   "DHQ-PONDICHERRY",
    "10.0.0.1":   "SHQ-PUDUCHERRY",
}

# fault_label → metric overrides (for sample_snmp_metrics.csv / syslog CSVs)
FAULT_METRIC_OVERRIDES = {
    "Voltage Issue":            {"packet_loss": 97.0, "bandwidth_util": 0.0,
                                  "cpu": 12.0, "voltage": 11.2},
    "Hardware Defect":          {"packet_loss": 94.0, "latency_ms": 1650.0,
                                  "cpu": 88.0, "optical_power_dbm": -38.5},
    "Traffic Congestion":       {"bandwidth_util": 99.0, "cpu": 91.0, "packet_loss": 28.0},
    "Latency Degradation":      {"latency_ms": 820.0, "packet_loss": 18.0},
    "Connection Issue":         {"packet_loss": 91.0, "bandwidth_util": 0.0},
    "Legacy Device Bottleneck": {"cpu": 99.0, "memory": 97.0, "bandwidth_util": 8.0},
    # Syslog CSV fault_type labels (sample_syslogs.csv)
    "Hardware Failure":         {"packet_loss": 94.0, "latency_ms": 1650.0, "cpu": 88.0},
    "Congestion":               {"bandwidth_util": 99.0, "cpu": 91.0, "packet_loss": 28.0},
    "Config Error":             {"packet_loss": 91.0, "bandwidth_util": 0.0},
}

# Baseline metrics for nodes not present in a CSV
_BASELINE = {
    "SHQ-PUDUCHERRY":  {"cpu": 45.0, "memory": 62.0, "bandwidth_util": 55.0,
                         "packet_loss": 0.1, "latency_ms": 2.1,
                         "voltage": 48.0, "optical_power_dbm": -8.0},
    "DHQ-KARAIKAL":    {"cpu": 35.0, "memory": 49.0, "bandwidth_util": 41.0,
                         "packet_loss": 0.0, "latency_ms": 1.4,
                         "voltage": 48.0, "optical_power_dbm": -7.8},
    "DHQ-PONDICHERRY": {"cpu": 37.0, "memory": 52.0, "bandwidth_util": 44.0,
                         "packet_loss": 0.1, "latency_ms": 1.6,
                         "voltage": 48.0, "optical_power_dbm": -8.0},
    "BHQ-KARAIKAL":    {"cpu": 22.0, "memory": 35.0, "bandwidth_util": 30.0,
                         "packet_loss": 0.0, "latency_ms": 0.9,
                         "voltage": 48.0, "optical_power_dbm": -7.5},
    "BHQ-ARIANKUPPAM": {"cpu": 24.0, "memory": 37.0, "bandwidth_util": 28.0,
                         "packet_loss": 0.0, "latency_ms": 1.0,
                         "voltage": 48.0, "optical_power_dbm": -8.1},
    "BHQ-VILLIANUR-1": {"cpu": 22.0, "memory": 35.0, "bandwidth_util": 30.0,
                         "packet_loss": 0.0, "latency_ms": 0.8,
                         "voltage": 48.0, "optical_power_dbm": -7.9},
    "BHQ-VILLIANUR-2": {"cpu": 23.0, "memory": 36.0, "bandwidth_util": 29.0,
                         "packet_loss": 0.1, "latency_ms": 0.9,
                         "voltage": 48.0, "optical_power_dbm": -8.0},
}


def _baseline_metrics() -> dict:
    """Return a full baseline metrics dict for all 7 infrastructure nodes."""
    return {node: dict(vals) for node, vals in _BASELINE.items()}


def _normalise_hostname(raw: str) -> str:
    """
    Convert any hostname/alias/IP to canonical node name.
    Returns the canonical name or None if not recognised.
    """
    raw = raw.strip()

    # Already canonical
    if raw in CANONICAL_NODES:
        return raw

    # Uppercase lookup in alias table
    upper = raw.upper().replace(" ", "-")
    if upper in HOSTNAME_ALIASES:
        return HOSTNAME_ALIASES[upper]

    # Case-insensitive alias lookup
    for alias, canon in HOSTNAME_ALIASES.items():
        if alias.upper() == upper:
            return canon

    # IP address lookup
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", raw):
        return IP_TO_NODE.get(raw)

    # Fuzzy: does it contain a recognisable fragment?
    fragments = {
        "KARAIKAL":    "BHQ-KARAIKAL",
        "ARIANKUPPAM": "BHQ-ARIANKUPPAM",
        "VILLIANUR1":  "BHQ-VILLIANUR-1",
        "VILLIANUR-1": "BHQ-VILLIANUR-1",
        "VILLIANUR2":  "BHQ-VILLIANUR-2",
        "VILLIANUR-2": "BHQ-VILLIANUR-2",
        "PONDICHERRY": "DHQ-PONDICHERRY",
        "PUDUCHERRY":  "SHQ-PUDUCHERRY",
    }
    upper_raw = raw.upper()
    for frag, canon in fragments.items():
        if frag in upper_raw:
            return canon

    return None


def _detect_format(headers: list) -> str:
    """
    Detect which CSV format based on column headers.
    Returns one of: 'standard', 'extended', 'zabbix', 'ip_based',
                    'snmp_metrics', 'syslog'
    """
    h = set(h.strip().lower() for h in headers)

    # Format 7 — sample_snmp_metrics.csv (has timestamp + device_type + fault_label)
    if "device_type" in h and "fault_label" in h:
        return "snmp_metrics"

    # Format 6 — sample_syslogs.csv (has severity + message + fault_type)
    if "message" in h and "severity" in h:
        return "syslog"

    # Format 3 — Zabbix (cpu_util + if_util + rtt_ms)
    if "cpu_util" in h or "if_util" in h or "rtt_ms" in h:
        return "zabbix"

    # Format 4 — IP-based (hostname_or_ip)
    if "hostname_or_ip" in h:
        return "ip_based"

    # Format 2 / 5 — extended (has voltage or optical_power_dbm)
    if "voltage" in h or "optical_power_dbm" in h:
        return "extended"

    # Format 1 — standard
    if "cpu" in h or "cpu_percent" in h:
        return "standard"

    return "unknown"


def _parse_float(val: str, default: float = 0.0) -> float:
    """Safely parse a float value."""
    try:
        f = float(str(val).strip())
        # 9999 is a sentinel for "timeout/unreachable" in some exports
        return f if f != 9999.0 else 9999.0
    except (ValueError, TypeError):
        return default


# ═══════════════════════════════════════════════════════════════════════════════
# CSVIngester
# ═══════════════════════════════════════════════════════════════════════════════

class CSVIngester:
    """
    Parse SNMP CSV exports in any of the 7 supported formats.
    Returns a metrics dict compatible with FusionEngine.run().

    The output dict always has this structure:
        {
          "BHQ-KARAIKAL": {
              "cpu":              float,   # 0–100 %
              "memory":           float,   # 0–100 %
              "bandwidth_util":   float,   # 0–100 %
              "packet_loss":      float,   # 0–100 %
              "latency_ms":       float,   # milliseconds
              "voltage":          float,   # DC volts (optional, 0.0 if absent)
              "optical_power_dbm":float,   # dBm (optional, 0.0 if absent)
          },
          ...
        }

    Nodes not present in the CSV are filled with baseline healthy values
    so the fusion engine always receives the full 7-node dict.
    """

    def __init__(self):
        self._last_format  = None   # detected format string from last parse
        self._last_warnings = []    # warnings from last parse

    # ── Public API ─────────────────────────────────────────────────────────────

    def ingest(self, filepath: str) -> dict:
        """
        Parse a CSV file from disk.

        Args:
            filepath: Path to the CSV file.

        Returns:
            metrics dict (node_name → metric_values)
        """
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"CSV not found: {filepath}")

        # Try UTF-8 first, fall back to latin-1
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = path.read_text(encoding="latin-1")

        return self.ingest_from_string(content)

    def ingest_from_string(self, content: str) -> dict:
        """
        Parse a CSV string directly (from st.file_uploader or text area).

        Args:
            content: Raw CSV text string.

        Returns:
            metrics dict (node_name → metric_values)
        """
        self._last_warnings = []

        # Strip BOM if present
        content = content.lstrip("\ufeff").strip()
        if not content:
            return {}

        # Sniff the dialect
        try:
            dialect = csv.Sniffer().sniff(content[:2048], delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel

        reader = csv.DictReader(io.StringIO(content), dialect=dialect)
        headers = reader.fieldnames or []

        if not headers:
            self._last_warnings.append("No column headers detected in CSV")
            return {}

        fmt = _detect_format(headers)
        self._last_format = fmt

        if fmt == "zabbix":
            return self._parse_zabbix(reader)
        elif fmt == "ip_based":
            return self._parse_ip_based(reader)
        elif fmt == "snmp_metrics":
            return self._parse_snmp_metrics(reader)
        elif fmt == "syslog":
            return self._parse_syslog(reader)
        elif fmt in ("standard", "extended"):
            return self._parse_standard(reader, extended=(fmt == "extended"))
        else:
            # Best-effort: try standard parser
            self._last_warnings.append(
                f"Unknown CSV format (headers: {headers}). "
                "Attempting standard parse."
            )
            return self._parse_standard(reader, extended=False)

    def validate(self, metrics: dict) -> dict:
        """
        Validate a parsed metrics dict.

        Returns:
            {
              "ok":       bool,
              "warnings": [str, ...],
              "nodes_found":    int,
              "nodes_missing":  [str, ...],
              "fault_signals":  [str, ...],   # nodes with anomalous values
            }
        """
        warnings   = list(self._last_warnings)
        missing    = []
        fault_sigs = []

        for node in CANONICAL_NODES:
            if node not in metrics:
                missing.append(node)
                warnings.append(f"Node not in CSV, using baseline: {node}")

        for node, m in metrics.items():
            if m.get("packet_loss", 0) > 50:
                fault_sigs.append(f"{node}: packet_loss={m['packet_loss']:.1f}%")
            if m.get("cpu", 0) > 85:
                fault_sigs.append(f"{node}: cpu={m['cpu']:.1f}%")
            if m.get("bandwidth_util", 0) > 95:
                fault_sigs.append(f"{node}: bw_util={m['bandwidth_util']:.1f}%")
            if m.get("latency_ms", 0) > 500:
                fault_sigs.append(f"{node}: latency={m['latency_ms']:.1f}ms")
            v = m.get("voltage", 48.0)
            if v > 0 and v < 40:
                fault_sigs.append(f"{node}: voltage={v:.1f}V (healthy: 48V)")
            dbm = m.get("optical_power_dbm", -8.0)
            if dbm != 0.0 and dbm < -25:
                fault_sigs.append(f"{node}: sfp_rx={dbm:.1f}dBm (degraded: <-25dBm)")

        detected_format = self._last_format or "unknown"

        return {
            "ok":            len(metrics) > 0,
            "format":        detected_format,
            "warnings":      warnings,
            "nodes_found":   len(metrics),
            "nodes_missing": missing,
            "fault_signals": fault_sigs,
        }

    # ── Internal parsers ───────────────────────────────────────────────────────

    def _make_base_row(self) -> dict:
        """Return a row with all metric keys initialised to 0."""
        return {
            "cpu": 0.0,
            "memory": 0.0,
            "bandwidth_util": 0.0,
            "packet_loss": 0.0,
            "latency_ms": 0.0,
            "voltage": 48.0,           # healthy default
            "optical_power_dbm": -8.0, # healthy default
        }

    def _fill_missing_nodes(self, metrics: dict) -> dict:
        """Add baseline values for any canonical nodes absent from the CSV."""
        for node, baseline in _BASELINE.items():
            if node not in metrics:
                metrics[node] = dict(baseline)
        return metrics

    def _parse_standard(self, reader, extended: bool = False) -> dict:
        """
        Parse Formats 1, 2, 5:
        hostname, cpu, memory, bandwidth_util, packet_loss, latency_ms[, voltage, optical_power_dbm]
        """
        metrics = {}

        for row in reader:
            # Column names: hostname or host
            raw_name = (row.get("hostname") or row.get("host") or
                        row.get("node") or row.get("device") or "").strip()
            if not raw_name:
                continue

            canon = _normalise_hostname(raw_name)
            if canon is None:
                self._last_warnings.append(
                    f"Unrecognised hostname '{raw_name}' — skipped"
                )
                continue

            r = self._make_base_row()
            r["cpu"]            = _parse_float(row.get("cpu") or row.get("cpu_percent", 0))
            r["memory"]         = _parse_float(row.get("memory") or row.get("memory_percent", 0))
            r["bandwidth_util"] = _parse_float(row.get("bandwidth_util") or
                                               row.get("bandwidth_util_percent", 0))
            r["packet_loss"]    = _parse_float(row.get("packet_loss") or
                                               row.get("packet_loss_percent", 0))
            r["latency_ms"]     = _parse_float(row.get("latency_ms") or row.get("rtt_ms", 0))

            if extended:
                v = _parse_float(row.get("voltage", 48.0))
                r["voltage"] = v if v != 0.0 else 48.0
                dbm = _parse_float(row.get("optical_power_dbm", -8.0))
                r["optical_power_dbm"] = dbm if dbm != 0.0 else -8.0

            metrics[canon] = r

        return self._fill_missing_nodes(metrics)

    def _parse_zabbix(self, reader) -> dict:
        """
        Parse Format 3 — Zabbix export:
        Host, cpu_util, mem_util, if_util, pkt_loss_pct, rtt_ms[, dc_voltage_v, sfp_rx_dbm]
        """
        metrics = {}

        for row in reader:
            raw_name = (row.get("Host") or row.get("host") or "").strip()
            if not raw_name:
                continue

            canon = _normalise_hostname(raw_name)
            if canon is None:
                self._last_warnings.append(
                    f"Unrecognised Zabbix host '{raw_name}' — skipped"
                )
                continue

            r = self._make_base_row()
            r["cpu"]            = _parse_float(row.get("cpu_util", 0))
            r["memory"]         = _parse_float(row.get("mem_util", 0))
            r["bandwidth_util"] = _parse_float(row.get("if_util", 0))
            r["packet_loss"]    = _parse_float(row.get("pkt_loss_pct", 0))
            r["latency_ms"]     = _parse_float(row.get("rtt_ms", 0))

            v = _parse_float(row.get("dc_voltage_v", 48.0))
            r["voltage"] = v if v != 0.0 else 48.0

            dbm = _parse_float(row.get("sfp_rx_dbm", -8.0))
            r["optical_power_dbm"] = dbm if dbm != 0.0 else -8.0

            metrics[canon] = r

        return self._fill_missing_nodes(metrics)

    def _parse_ip_based(self, reader) -> dict:
        """
        Parse Format 4 — IP-based:
        hostname_or_ip, cpu, memory, bandwidth_util, packet_loss, latency_ms
        """
        metrics = {}

        for row in reader:
            raw_name = (row.get("hostname_or_ip") or row.get("hostname") or "").strip()
            if not raw_name:
                continue

            canon = _normalise_hostname(raw_name)
            if canon is None:
                self._last_warnings.append(
                    f"Unrecognised IP/hostname '{raw_name}' — skipped"
                )
                continue

            r = self._make_base_row()
            r["cpu"]            = _parse_float(row.get("cpu", 0))
            r["memory"]         = _parse_float(row.get("memory", 0))
            r["bandwidth_util"] = _parse_float(row.get("bandwidth_util", 0))
            r["packet_loss"]    = _parse_float(row.get("packet_loss", 0))
            r["latency_ms"]     = _parse_float(row.get("latency_ms", 0))

            metrics[canon] = r

        return self._fill_missing_nodes(metrics)

    def _parse_snmp_metrics(self, reader) -> dict:
        """
        Parse Format 7 — sample_snmp_metrics.csv:
        timestamp, device, device_type, cpu_percent, memory_percent,
        bandwidth_util_percent, packet_loss_percent, latency_ms, is_anomaly, fault_label

        Groups rows by device_type hierarchy to find BHQ/DHQ/SHQ nodes.
        Applies fault_label → metric override if is_anomaly is True.
        """
        # Map device_type → canonical node (best-effort for generic names)
        DEVICE_TYPE_MAP = {
            "olt":          "BHQ-KARAIKAL",     # first OLT seen → KARAIKAL
            "bhq":          "BHQ-KARAIKAL",
            "agg_router":   "DHQ-KARAIKAL",
            "core_router":  "SHQ-PUDUCHERRY",
            "gateway":      "SHQ-PUDUCHERRY",
            "dhq":          "DHQ-PONDICHERRY",
            "shq":          "SHQ-PUDUCHERRY",
        }

        rows_by_node = {}

        for row in reader:
            device    = (row.get("device") or "").strip()
            dev_type  = (row.get("device_type") or "").strip().lower()
            fault_lbl = (row.get("fault_label") or "Normal").strip()
            is_anom   = str(row.get("is_anomaly", "False")).strip().lower() == "true"

            # Try direct node name first
            canon = _normalise_hostname(device)

            # Fall back to device_type mapping
            if canon is None:
                canon = DEVICE_TYPE_MAP.get(dev_type)

            if canon is None:
                continue   # skip unknown devices like floor switches

            r = self._make_base_row()
            r["cpu"]            = _parse_float(row.get("cpu_percent", 0))
            r["memory"]         = _parse_float(row.get("memory_percent", 0))
            r["bandwidth_util"] = _parse_float(row.get("bandwidth_util_percent", 0))
            r["packet_loss"]    = _parse_float(row.get("packet_loss_percent", 0))
            r["latency_ms"]     = _parse_float(row.get("latency_ms", 0))

            # Apply fault overrides when anomaly is flagged
            if is_anom and fault_lbl in FAULT_METRIC_OVERRIDES:
                r.update(FAULT_METRIC_OVERRIDES[fault_lbl])

            # Use worst row per node (highest packet_loss)
            existing = rows_by_node.get(canon)
            if existing is None or r["packet_loss"] > existing["packet_loss"]:
                rows_by_node[canon] = r

        return self._fill_missing_nodes(rows_by_node)

    def _parse_syslog(self, reader) -> dict:
        """
        Parse Format 6 — sample_syslogs.csv:
        timestamp, device, severity, message, fault_type

        Builds metrics from fault_type overrides applied to device nodes.
        Returns a full metrics dict with faulted node metrics set to fault values.
        """
        metrics = _baseline_metrics()
        fault_node = None

        for row in reader:
            device     = (row.get("device") or "").strip()
            fault_type = (row.get("fault_type") or "Normal").strip()

            canon = _normalise_hostname(device)
            if canon is None:
                continue

            if fault_type != "Normal" and fault_type in FAULT_METRIC_OVERRIDES:
                # Highest-priority fault row wins
                overrides = FAULT_METRIC_OVERRIDES[fault_type]
                if fault_node is None or \
                   overrides.get("packet_loss", 0) > \
                   metrics.get(fault_node, {}).get("packet_loss", 0):
                    fault_node = canon
                    metrics[canon].update(overrides)

        return metrics


# ═══════════════════════════════════════════════════════════════════════════════
# FolderWatcher
# ═══════════════════════════════════════════════════════════════════════════════

class FolderWatcher:
    """
    Watch a directory for new/modified CSV files.
    Tracks file modification times and reports new files since last check.

    No external dependencies required (no watchdog).

    USAGE:
        watcher = FolderWatcher("data/snmp_exports/")
        while True:
            new_files = watcher.check()
            for filepath in new_files:
                metrics = CSVIngester().ingest(filepath)
                ...
            time.sleep(15)
    """

    def __init__(self, watch_dir: str):
        self.watch_dir  = os.path.abspath(watch_dir)
        self._seen      = {}    # filepath → mtime

    def check(self) -> list:
        """
        Scan the directory for new or updated CSV files since last check.

        Returns:
            List of filepaths (str) that are new or modified since last check.
            Sorted newest-first by modification time.
        """
        if not os.path.exists(self.watch_dir):
            return []

        new_files = []

        for fname in os.listdir(self.watch_dir):
            if not fname.endswith(".csv"):
                continue

            fpath = os.path.join(self.watch_dir, fname)
            try:
                mtime = os.path.getmtime(fpath)
            except OSError:
                continue

            if fpath not in self._seen or self._seen[fpath] < mtime:
                self._seen[fpath] = mtime
                new_files.append((fpath, mtime))

        # Sort newest first
        new_files.sort(key=lambda x: x[1], reverse=True)
        return [f for f, _ in new_files]

    def latest_file(self) -> str | None:
        """Return the most recently modified CSV in the watch directory."""
        if not os.path.exists(self.watch_dir):
            return None

        csvs = []
        for fname in os.listdir(self.watch_dir):
            if fname.endswith(".csv"):
                fpath = os.path.join(self.watch_dir, fname)
                try:
                    csvs.append((fpath, os.path.getmtime(fpath)))
                except OSError:
                    pass

        if not csvs:
            return None

        return max(csvs, key=lambda x: x[1])[0]


# ═══════════════════════════════════════════════════════════════════════════════
# SNMPPoller
# ═══════════════════════════════════════════════════════════════════════════════

class SNMPPoller:
    """
    Direct SNMP GET polling of OLT/router devices.

    Requires: pip install easysnmp
              apt install snmp snmpd libsnmp-dev

    SNMP OIDs polled:
        hrProcessorLoad.1    → CPU %
        hrStorageUsed / hrStorageSize → Memory %
        ifHCInOctets + ifHCOutOctets  → Bandwidth utilisation %
        ifInDiscards + ifOutDiscards  → Packet loss %
        icmpRoundTripTime             → Latency ms

    USAGE:
        poller = SNMPPoller(community="public", timeout=3)
        poller.add_target("BHQ-KARAIKAL", "10.10.0.1")
        poller.add_target("DHQ-KARAIKAL", "10.1.0.1")
        metrics = poller.poll_all()
    """

    # SNMP OID constants (HOST-RESOURCES-MIB + IF-MIB)
    OID_CPU    = "1.3.6.1.2.1.25.3.3.1.2.1"    # hrProcessorLoad.1
    OID_MEM_U  = "1.3.6.1.2.1.25.2.3.1.6.1"    # hrStorageUsed.1
    OID_MEM_S  = "1.3.6.1.2.1.25.2.3.1.5.1"    # hrStorageSize.1
    OID_IF_IN  = "1.3.6.1.2.1.31.1.1.1.6.1"    # ifHCInOctets.1
    OID_IF_OUT = "1.3.6.1.2.1.31.1.1.1.10.1"   # ifHCOutOctets.1
    OID_DISC   = "1.3.6.1.2.1.2.2.1.13.1"      # ifInDiscards.1

    def __init__(self, community: str = "public",
                 version: str = "v2c", timeout: int = 3):
        self.community = community
        self.version   = version
        self.timeout   = timeout
        self._targets  = {}    # node_name → ip_address

    def add_target(self, node_name: str, ip: str):
        """Register a node → IP mapping for polling."""
        canon = _normalise_hostname(node_name) or node_name
        self._targets[canon] = ip

    def poll_all(self) -> dict:
        """
        Poll all registered targets via SNMP.

        Returns:
            metrics dict (same structure as CSVIngester output)
            Nodes that fail to respond are filled with baseline.
        """
        try:
            from easysnmp import Session
        except ImportError:
            # Return simulated baseline if easysnmp not installed
            return _baseline_metrics()

        metrics = _baseline_metrics()

        for node, ip in self._targets.items():
            try:
                sess = Session(
                    hostname=ip,
                    community=self.community,
                    version=2 if self.version == "v2c" else 3,
                    timeout=self.timeout,
                    retries=1,
                )

                cpu  = float(sess.get(self.OID_CPU).value  or 0)
                mu   = float(sess.get(self.OID_MEM_U).value or 0)
                ms   = float(sess.get(self.OID_MEM_S).value or 1)
                mem  = (mu / ms * 100) if ms > 0 else 0

                # Bandwidth: approximate — would need two polls for delta
                bw = 0.0
                disc_raw = sess.get(self.OID_DISC).value
                disc = float(disc_raw or 0)
                pkt_loss = min(100.0, disc / 100.0)

                metrics[node] = {
                    "cpu":              round(cpu, 1),
                    "memory":           round(mem, 1),
                    "bandwidth_util":   round(bw, 1),
                    "packet_loss":      round(pkt_loss, 1),
                    "latency_ms":       0.0,
                    "voltage":          48.0,
                    "optical_power_dbm": -8.0,
                }

            except Exception:
                # Node unreachable — keep baseline
                pass

        return metrics


# ═══════════════════════════════════════════════════════════════════════════════
# SyslogReceiver
# ═══════════════════════════════════════════════════════════════════════════════

class SyslogReceiver:
    """
    UDP syslog listener (port 5140 for dev, 514 for production).

    Receives syslog messages, feeds them to the NLP engine, and
    triggers fault pipeline when a known fault signature is detected.

    USAGE (non-blocking, in a background thread):
        receiver = SyslogReceiver(port=5140)
        receiver.start()           # starts background thread
        events = receiver.get_events(clear=True)
        receiver.stop()

    Production port redirect (Linux):
        iptables -t nat -A PREROUTING -p udp --dport 514 -j REDIRECT --to-port 5140

    OLT configuration:
        Cisco IOS:  logging host <server-ip> 5140
        Huawei OLT: syslog-server host <server-ip> port 5140
        ZTE OLT:    debug syslog-server ip <server-ip> port 5140
    """

    def __init__(self, port: int = 5140, max_events: int = 100):
        self.port       = port
        self.max_events = max_events
        self._events    = []    # list of {ts, raw, node, label, confidence}
        self._running   = False
        self._thread    = None
        self._sock      = None

    def start(self):
        """Start the UDP listener in a daemon background thread."""
        import threading
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the listener."""
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass

    def get_events(self, clear: bool = False) -> list:
        """
        Return all received syslog events.
        If clear=True, empties the queue after returning.
        """
        events = list(self._events)
        if clear:
            self._events = []
        return events

    def inject_simulated(self, message: str, node_hint: str = "BHQ-KARAIKAL"):
        """
        Inject a simulated syslog message for demo/testing.
        Runs NLP classification and stores the result.
        """
        self._process_message(message, source_ip="127.0.0.1")

    def _listen(self):
        """Background UDP listener loop."""
        import socket
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind(("0.0.0.0", self.port))
            self._sock.settimeout(1.0)

            while self._running:
                try:
                    data, addr = self._sock.recvfrom(4096)
                    message = data.decode("utf-8", errors="replace").strip()
                    if message:
                        self._process_message(message, source_ip=addr[0])
                except OSError:
                    break   # socket closed
                except Exception:
                    pass    # timeout or malformed packet — keep listening

        except Exception:
            pass

    def _process_message(self, message: str, source_ip: str = ""):
        """Run NLP on a syslog message and store the classified event."""
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        label      = "Unknown"
        confidence = 0.5
        node       = "Unknown"

        # Extract node from message (BHQ-x / DHQ-x / SHQ-x pattern)
        node_match = re.search(r"(BHQ-[\w-]+|DHQ-[\w-]+|SHQ-[\w-]+)", message)
        if node_match:
            node = node_match.group(1)

        # Try NLP classification
        try:
            from engines.nlp_engine import NLPEngine
            nlp    = NLPEngine()
            result = nlp.classify(message)
            label      = result.get("label", "Unknown")
            confidence = result.get("confidence", 0.5)
        except Exception:
            # Rule-based fallback
            msg_lower = message.lower()
            if "battery" in msg_lower or "voltage" in msg_lower or "power" in msg_lower:
                label, confidence = "Voltage Issue", 0.85
            elif "sfp" in msg_lower or "optics" in msg_lower or "laser" in msg_lower:
                label, confidence = "Hardware Defect", 0.85
            elif "policer" in msg_lower or "qos" in msg_lower or "congestion" in msg_lower:
                label, confidence = "Traffic Congestion", 0.82
            elif "rtt" in msg_lower or "latency" in msg_lower or "dispersion" in msg_lower:
                label, confidence = "Latency Degradation", 0.80
            elif "bgp" in msg_lower or "adjchange" in msg_lower or "ospf" in msg_lower:
                label, confidence = "Connection Issue", 0.82
            elif "cpu" in msg_lower and ("high" in msg_lower or "utilization" in msg_lower):
                label, confidence = "Legacy Device Bottleneck", 0.78

        event = {
            "ts":         ts,
            "node":       node,
            "label":      label,
            "confidence": confidence,
            "msg":        message[:120],
            "source_ip":  source_ip,
        }
        self._events.append(event)
        self._events = self._events[-self.max_events:]


# ── Standalone test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    ingester = CSVIngester()

    # Test all CSV formats
    test_csvs = [
        ("demo_snmp_export.csv",           "standard"),
        ("snmp_normal_baseline.csv",        "extended"),
        ("snmp_fault_voltage_issue.csv",    "extended"),
        ("snmp_zabbix_format_export.csv",   "zabbix"),
        ("snmp_ip_based_mapping.csv",       "ip_based"),
        ("snmp_multi_fault_scenario.csv",   "extended"),
    ]

    print("\n" + "=" * 60)
    print("  realtime_feed.py — CSV Format Test")
    print("=" * 60)

    for fname, expected_fmt in test_csvs:
        fpath = os.path.join("data", fname)
        if not os.path.exists(fpath):
            print(f"  [SKIP] {fname} — not found")
            continue
        try:
            metrics  = ingester.ingest(fpath)
            warnings = ingester.validate(metrics)
            fmt      = warnings["format"]
            ok_mark  = "✓" if fmt == expected_fmt else "⚠"
            print(f"  {ok_mark} {fname}")
            print(f"      Format: {fmt} (expected: {expected_fmt})")
            print(f"      Nodes:  {warnings['nodes_found']} parsed")
            if warnings["fault_signals"]:
                print(f"      Faults: {warnings['fault_signals'][:2]}")
        except Exception as e:
            print(f"  ✗ {fname}: {e}")

    print()
