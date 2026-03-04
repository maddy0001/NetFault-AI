"""
engines/anomaly_engine.py

Isolation Forest Anomaly Detection Engine — NetFaultAI.

DETECTION STRATEGY
──────────────────
Two-mode operation (selected automatically):

  1. Model mode   — Isolation Forest trained on normal SNMP baseline data.
                    Scores each node; negative = anomalous.
                    Loaded from models/anomaly/ if PKL files exist.

  2. Threshold mode — Rule-based fallback when no trained model is found.
                      Uses per-metric thresholds aligned to BharatNet norms.
                      Auto-trains the model on first use so subsequent runs
                      use mode 1 (self-healing).

SNMP METRICS SUPPORTED
───────────────────────
  Core (always present from topology_builder):
      cpu, memory, bandwidth_util, packet_loss, latency_ms

  Extended (optional — present when real OLT SNMP is available):
      voltage              DC rail voltage (V)  — Voltage Issue signature
      optical_power_dbm    SFP Tx/Rx power dBm  — Hardware Defect signature

  The engine works correctly with 5-metric or 7-metric data.
  Missing extended metrics are filled with their "normal" default.

OUTPUT CONTRACT  (what fusion._run_anomaly() consumes)
───────────────────────────────────────────────────────
  detect(current_metrics) → {
      node_name: {
          "anomaly_score":  float,    # negative = anomalous; more negative = worse
          "is_anomaly":     bool,
          "severity":       str,      # "critical" | "warning" | "normal"
          "trigger_metric": str|None, # metric name most responsible for anomaly
          "metrics":        dict,     # original metrics dict (passthrough)
      }
  }

CROSS-VALIDATION
────────────────
  cross_validate_fault_type(fault_type, node_metrics)
      → float 0–1   (1.0 = SNMP signature perfectly matches NLP fault type)
  Used by fusion.py to penalise/boost unified_confidence.

SELF-TRAINING
─────────────
  If no model PKL exists, fit() is called automatically against the current
  graph the first time detect() is invoked.  This means:
    • First run: ~3 s training, then normal detection
    • All subsequent runs: instant model-mode detection

USAGE
─────
  from engines.anomaly_engine import AnomalyEngine

  engine = AnomalyEngine()                    # loads model if PKLs exist
  results = engine.detect(current_metrics)   # {node: {score, is_anomaly, ...}}

  # Cross-validate NLP prediction against SNMP signature:
  score = engine.cross_validate_fault_type("Voltage Issue", metrics["BHQ-KARAIKAL"])
  # score == 1.0 means SNMP perfectly matches the Voltage Issue signature
"""

import os
import pickle
import random
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


# ── METRIC DEFINITIONS ────────────────────────────────────────────────────────

# All features the model can use (ordered — order must be stable across fit/detect)
ALL_FEATURES = [
    "cpu",
    "memory",
    "bandwidth_util",
    "packet_loss",
    "latency_ms",
    "voltage",              # optional — 48 V DC rail
    "optical_power_dbm",    # optional — SFP Tx power
]

# Defaults for optional / missing metrics (normal operating values)
METRIC_DEFAULTS = {
    "cpu":               30.0,
    "memory":            45.0,
    "bandwidth_util":    35.0,
    "packet_loss":        0.0,
    "latency_ms":         2.0,
    "voltage":           48.0,   # Healthy 48 V DC rail
    "optical_power_dbm":  -8.0,  # Healthy SFP Tx power dBm
}

# Anomaly thresholds (threshold-mode fallback)
# For metrics marked "low" the trigger fires when value DROPS BELOW threshold.
THRESHOLDS = {
    "cpu":               85.0,    # %       — high is bad
    "memory":            85.0,    # %       — high is bad
    "bandwidth_util":    90.0,    # %       — high is bad (saturation)
    "packet_loss":       10.0,    # %       — high is bad
    "latency_ms":       300.0,    # ms      — high is bad
    "voltage":           43.0,    # V DC    — LOW is bad (battery dying)
    "optical_power_dbm": -30.0,   # dBm     — LOW is bad (SFP dying)
}

# Direction of alarm: "high" = bad if above threshold, "low" = bad if below
THRESHOLD_DIRECTION = {
    "cpu":               "high",
    "memory":            "high",
    "bandwidth_util":    "high",
    "packet_loss":       "high",
    "latency_ms":        "high",
    "voltage":           "low",
    "optical_power_dbm": "low",
}

# SNMP metric signatures per BharatNet fault type
# Used by cross_validate_fault_type()
FAULT_METRIC_SIGNATURE = {
    "Voltage Issue": {
        "voltage":        "low",    # DC rail drops when UPS drains
        "bandwidth_util": "zero",   # Link goes dark — power cut
    },
    "Hardware Defect": {
        "optical_power_dbm": "low", # SFP Tx power collapses
        "packet_loss":       "high",# Frames lost due to optical failure
    },
    "Traffic Congestion": {
        "bandwidth_util": "high",   # Link saturated
        "cpu":            "high",   # QoS processing overhead
    },
    "Latency Degradation": {
        "latency_ms":        "high", # RTT spikes from fiber attenuation
        "optical_power_dbm": "low",  # Micro-bending increases loss
    },
    "Connection Issue": {
        "packet_loss":    "high",   # Fiber cut — near-total loss
        "bandwidth_util": "zero",   # Link physically severed
    },
    "Legacy Device Bottleneck": {
        "cpu":    "high",           # Routing process spinning
        "memory": "high",           # MAC table overflow consuming RAM
    },
    # Alias (fault_scenarios.py uses "Legacy Device Bottleneck")
    "Legacy Bottleneck": {
        "cpu":    "high",
        "memory": "high",
    },
}

# Typical maximum values per metric — used to normalise deviation scoring
TYPICAL_MAX = {
    "cpu":               70.0,
    "memory":            75.0,
    "bandwidth_util":    80.0,
    "packet_loss":        2.0,
    "latency_ms":       100.0,
    "voltage":           52.0,    # upper rail (abnormally high voltage)
    "optical_power_dbm": -5.0,   # very strong signal
}

# Per-node-type SNMP baselines — mirrors topology_builder.py
# Used for DEVIATION-based scoring: each node is judged against its own type.
NODE_TYPE_BASELINES = {
    "shq": {"cpu": 45.0, "memory": 60.0, "bandwidth_util": 55.0,
            "packet_loss": 0.1,  "latency_ms": 2.0,
            "voltage": 48.0, "optical_power_dbm": -8.0},
    "dhq": {"cpu": 35.0, "memory": 50.0, "bandwidth_util": 40.0,
            "packet_loss": 0.0,  "latency_ms": 1.0,
            "voltage": 48.0, "optical_power_dbm": -8.0},
    "bhq": {"cpu": 25.0, "memory": 40.0, "bandwidth_util": 30.0,
            "packet_loss": 0.0,  "latency_ms": 1.0,
            "voltage": 48.0, "optical_power_dbm": -8.0},
    "gp":  {"cpu": 10.0, "memory": 20.0, "bandwidth_util": 15.0,
            "packet_loss": 0.0,  "latency_ms": 0.5,
            "voltage": 48.0, "optical_power_dbm": -8.0},
}
NODE_TYPE_COUNTS = {"shq": 1, "dhq": 2, "bhq": 4, "gp": 99}

# Per-feature noise ranges calibrated to MATCH get_node_metrics() production
# variance exactly. Training noise must equal production noise, otherwise
# normal production values look anomalous to the model.
#
# get_node_metrics() uses random.uniform(-3, 3) for cpu/memory/bandwidth_util
# and clips to >= 0, but packet_loss and latency_ms share the same ±3 noise
# even though their baselines are tiny (0.0 and 0.5 respectively). We mirror
# that same ±3 here so the training distribution matches production.
#
# voltage and optical_power_dbm are NOT produced by get_node_metrics() —
# those keys are absent from production dicts. _metrics_to_deviation_vector()
# substitutes baseline[feat] when a key is missing, yielding deviation=0,
# so we train with near-zero noise for those two features.
_FEATURE_NOISE = {
    "cpu":               3.0,   # matches get_node_metrics: random.uniform(-3, 3)
    "memory":            3.0,   # matches get_node_metrics
    "bandwidth_util":    3.0,   # matches get_node_metrics
    "packet_loss":       3.0,   # matches get_node_metrics (same ±3 applied)
    "latency_ms":        3.0,   # matches get_node_metrics (same ±3 applied)
    "voltage":           0.01,  # absent from production — train near zero deviation
    "optical_power_dbm": 0.01,  # absent from production — train near zero deviation
}

# Score thresholds — set to None at module level, calibrated per-instance
# from training percentiles so they stay valid for any data distribution.
_SCORE_CRITICAL = None
_SCORE_WARNING  = None


# ─────────────────────────────────────────────────────────────────────────────


class AnomalyEngine:
    """
    Isolation Forest anomaly detector for 104-node BharatNet SNMP data.

    Initialise once per session:
        engine = AnomalyEngine()

    Per fault-injection cycle:
        results = engine.detect(current_metrics)
    """

    def __init__(self, model_path="models/anomaly"):
        self.model_path      = model_path
        self.model           = None
        self.scaler          = StandardScaler()
        self.is_trained      = False
        self._G_ref          = None
        # Calibrated per-instance from training percentiles
        self._score_critical = -0.60   # safe placeholder until calibrated
        self._score_warning  = -0.55   # safe placeholder until calibrated

        self._try_load()

    # ── Public API ────────────────────────────────────────────────────────────

    def detect(self, current_metrics):
        """
        Score every node in current_metrics.

        Args:
            current_metrics: dict  {node_name: {metric: value, ...}}
                             Comes from graph.topology_builder.get_node_metrics()
                             or from fault_scenarios.inject_fault().

        Returns:
            dict  {node_name: {
                      "anomaly_score":  float,
                      "is_anomaly":     bool,
                      "severity":       "critical" | "warning" | "normal",
                      "trigger_metric": str | None,
                      "metrics":        dict,
                  }}
        """
        if not current_metrics:
            return {}

        # If no trained model yet — auto-train from topology (self-healing)
        if not self.is_trained:
            self._auto_train(current_metrics)

        results = {}
        for node, metrics in current_metrics.items():
            if   node.startswith("SHQ-"): ntype = "shq"
            elif node.startswith("DHQ-"): ntype = "dhq"
            elif node.startswith("BHQ-"): ntype = "bhq"
            else:                          ntype = "gp"

            if self.is_trained and self.model is not None:
                results[node] = self._model_detect(metrics, ntype)
            else:
                results[node] = self._threshold_detect(metrics)

        return results

    def fit(self, G=None, n_samples=600):
        """
        Train Isolation Forest using deviation-from-baseline vectors.

        Trains on (actual_value − node_type_baseline) so all node types share
        one model without cross-type false positives. Calibrates score
        thresholds from training percentiles, then saves everything to disk.
        """
        print("Training Isolation Forest on deviation-from-baseline vectors...")

        rows = self._build_training_rows(n_samples)
        X    = np.array(rows)
        Xs   = self.scaler.fit_transform(X)

        self.model = IsolationForest(
            n_estimators=150,
            contamination=0.05,
            random_state=42,
            n_jobs=-1,
            max_samples=min(256, len(Xs)),
        )
        self.model.fit(Xs)
        self.is_trained = True
        self._calibrate_thresholds(Xs)

        os.makedirs(self.model_path, exist_ok=True)
        with open(os.path.join(self.model_path, "iforest.pkl"), "wb") as f:
            pickle.dump(self.model, f)
        with open(os.path.join(self.model_path, "scaler.pkl"), "wb") as f:
            pickle.dump(self.scaler, f)
        with open(os.path.join(self.model_path, "thresholds.pkl"), "wb") as f:
            pickle.dump({"critical": self._score_critical, "warning": self._score_warning}, f)
        with open(os.path.join(self.model_path, "version.txt"), "w") as f:
            f.write(self._MODEL_VERSION)

        print(f"  ✓ Trained on {len(rows)} deviation vectors")
        print(f"  ✓ Thresholds: warning={self._score_warning:.4f}  critical={self._score_critical:.4f}")
        print(f"  ✓ Saved to {self.model_path}/ (v{self._MODEL_VERSION})")

    def cross_validate_fault_type(self, fault_type, node_metrics):
        """
        Cross-validate NLP fault_type prediction against SNMP metric signature.

        Returns:
            float 0.0 – 1.0
              1.0  = all signature metrics match the fault pattern
              0.0  = no signature metrics match
              0.5  = unknown fault type (neutral)
        """
        sig = FAULT_METRIC_SIGNATURE.get(fault_type, {})
        if not sig:
            return 0.5

        matches = 0
        for metric, direction in sig.items():
            val = node_metrics.get(metric, METRIC_DEFAULTS.get(metric, 0))
            thr = THRESHOLDS.get(metric, 50)

            if direction == "high" and val > thr:
                matches += 1
            elif direction == "low" and val < thr:
                matches += 1
            elif direction == "zero" and val < 5.0:
                matches += 1

        return round(matches / len(sig), 3)

    def get_top_anomalies(self, results, top_n=3):
        """
        Return the top-n most anomalous nodes from a detect() result.

        Returns:
            list of (node_name, result_dict) sorted worst-first
        """
        anomalous = [(n, d) for n, d in results.items() if d["is_anomaly"]]
        # Sort ascending by score (most negative = worst)
        anomalous.sort(key=lambda x: x[1]["anomaly_score"])
        return anomalous[:top_n]

    # ── Internal ──────────────────────────────────────────────────────────────

    # Bump this version string whenever the training approach changes.
    # If the saved model's version doesn't match, it is discarded.
    _MODEL_VERSION = "dev2"

    def _try_load(self):
        """Load saved model — only if it passes version + feature-count checks.

        Design principle: it is always safer to auto-retrain (~2 s) than to
        run with a stale model. Stale models cause 104/104 false positives
        (seen in testing). We therefore discard any saved model that does not
        carry the correct _MODEL_VERSION tag. The user can regenerate a
        persistent model by calling engine.fit() explicitly.
        """
        mf = os.path.join(self.model_path, "iforest.pkl")
        sf = os.path.join(self.model_path, "scaler.pkl")
        vf = os.path.join(self.model_path, "version.txt")
        tf = os.path.join(self.model_path, "thresholds.pkl")

        if not (os.path.exists(mf) and os.path.exists(sf)):
            print(f"  ⚠ No saved model at {self.model_path}/ — will auto-train")
            return

        # Version check — discard pre-fix models automatically
        saved_version = None
        if os.path.exists(vf):
            try:
                with open(vf) as f: saved_version = f.read().strip()
            except Exception: pass

        if saved_version != self._MODEL_VERSION:
            print(f"  ⚠ Saved model version '{saved_version}' != '{self._MODEL_VERSION}' "                  "— discarding stale model")
            self._delete_saved_model()
            return

        try:
            with open(mf, "rb") as f: model  = pickle.load(f)
            with open(sf, "rb") as f: scaler = pickle.load(f)

            if scaler.n_features_in_ != len(ALL_FEATURES):
                print(f"  ⚠ Feature count mismatch — discarding stale model")
                self._delete_saved_model()
                return

            if os.path.exists(tf):
                with open(tf, "rb") as f:
                    t = pickle.load(f)
                    self._score_critical = t["critical"]
                    self._score_warning  = t["warning"]

            self.model      = model
            self.scaler     = scaler
            self.is_trained = True
            print(f"  ✓ Anomaly model loaded (v{saved_version}, "                  f"{scaler.n_features_in_}-feature model)")

        except Exception as e:
            print(f"  ⚠ Model load failed ({e}) — will auto-train")
            self.model = None; self.is_trained = False

    def _auto_train(self, current_metrics=None):
        """Session-only auto-train using fixed NODE_TYPE_BASELINES.

        KEY DECISIONS vs old implementation:
        - Uses NODE_TYPE_BASELINES (NOT current_metrics) as training center.
          current_metrics may contain injected faults; training on them makes
          fault values the 'normal', so healthy nodes score as anomalous.
        - Trains on DEVIATION vectors (actual − baseline) so all node types
          centre at zero and share one model without cross-type false positives.
        - Does NOT save to disk — session only. Only fit() persists the model.
          This prevents a corrupted auto-trained model from surviving restarts.
        """
        print("  [AnomalyEngine] Auto-training (session only)...")

        rows = self._build_training_rows(n_samples=600)
        X    = np.array(rows)
        Xs   = self.scaler.fit_transform(X)

        self.model = IsolationForest(
            n_estimators=150,
            contamination=0.05,
            random_state=42,
            n_jobs=-1,
            max_samples=min(256, len(Xs)),
        )
        self.model.fit(Xs)
        self.is_trained = True
        self._calibrate_thresholds(Xs)

        print(f"  ✓ Auto-trained: warning={self._score_warning:.4f}  "              f"critical={self._score_critical:.4f} (in-memory only)")

    def _model_detect(self, metrics, ntype="gp"):
        """Score a single node using deviation-from-baseline Isolation Forest.

        Fixes vs original:
        - Scores DEVIATION vector (actual - baseline), not raw values.
          Prevents SHQ/DHQ/BHQ false positives from cross-type comparisons.
        - is_anomaly derived from score threshold, not model.predict().
          predict() uses training-time contamination boundary which diverges
          from our custom thresholds at high training volume.
        - Uses instance thresholds (self._score_*) calibrated at train time.
        """
        try:
            dev_vec = self._metrics_to_deviation_vector(metrics, ntype)
            Xs      = self.scaler.transform(np.array([dev_vec]))
            score   = float(self.model.score_samples(Xs)[0])

            severity = (
                "critical" if score < self._score_critical else
                "warning"  if score < self._score_warning  else
                "normal"
            )
            return {
                "anomaly_score":  round(score, 4),
                "is_anomaly":     severity != "normal",
                "severity":       severity,
                "trigger_metric": self._worst_metric(metrics, ntype),
                "metrics":        metrics,
            }
        except Exception:
            return self._threshold_detect(metrics)

    def _threshold_detect(self, metrics):
        """Score a single node using rule-based metric thresholds."""
        violations = []
        for metric, threshold in THRESHOLDS.items():
            val = metrics.get(metric, METRIC_DEFAULTS[metric])
            direction = THRESHOLD_DIRECTION[metric]

            if direction == "high" and val > threshold:
                violations.append(metric)
            elif direction == "low" and val < threshold:
                violations.append(metric)

        n = len(violations)
        severity = (
            "critical" if n >= 3 else
            "warning"  if n >= 1 else
            "normal"
        )

        return {
            "anomaly_score":  round(-n * 0.25, 4),
            "is_anomaly":     bool(violations),
            "severity":       severity,
            "trigger_metric": violations[0] if violations else None,
            "metrics":        metrics,
        }

    # ── Helper methods ────────────────────────────────────────────────────────

    def _build_training_rows(self, n_samples=600):
        """Generate deviation-from-baseline training rows.

        Noise per feature is calibrated to match get_node_metrics() variance
        so normal production values don't look anomalous to the model.
        """
        rows = []
        for _ in range(n_samples):
            for ntype, count in NODE_TYPE_COUNTS.items():
                base = NODE_TYPE_BASELINES[ntype]
                for _ in range(count):
                    deviation = []
                    for feat in ALL_FEATURES:
                        center      = base[feat]
                        noise_range = _FEATURE_NOISE.get(feat, 3.0)
                        noise       = random.uniform(-noise_range, noise_range)
                        if feat == "optical_power_dbm":
                            raw = center + noise          # dBm stays negative
                        else:
                            raw = max(0.0, center + noise)
                        deviation.append(raw - center)
                    rows.append(deviation)
        return rows

    def _calibrate_thresholds(self, Xs_train):
        """Calibrate score thresholds from training percentiles."""
        train_scores         = self.model.score_samples(Xs_train)
        self._score_warning  = float(np.percentile(train_scores, 3))
        self._score_critical = float(np.percentile(train_scores, 1))

    def _delete_saved_model(self):
        """Remove all saved model files (stale / corrupted)."""
        for fname in ("iforest.pkl", "scaler.pkl", "thresholds.pkl", "version.txt"):
            p = os.path.join(self.model_path, fname)
            try:
                if os.path.exists(p): os.remove(p)
            except Exception:
                pass

    def _metrics_to_deviation_vector(self, metrics, ntype="gp"):
        """Convert raw metrics to deviation from node-type baseline vector.

        When a metric key is absent from the production dict (e.g. voltage and
        optical_power_dbm are not emitted by get_node_metrics()), we return 0.0
        deviation — matching what the training rows do for those features.
        """
        base = NODE_TYPE_BASELINES.get(ntype, NODE_TYPE_BASELINES["gp"])
        vec = []
        for feat in ALL_FEATURES:
            if feat in metrics:
                vec.append(metrics[feat] - base[feat])
            else:
                vec.append(0.0)   # absent key → assume normal → zero deviation
        return vec

    def _metrics_to_vector(self, metrics):
        """Legacy: raw feature vector (kept for backward compat)."""
        return [metrics.get(feat, METRIC_DEFAULTS[feat]) for feat in ALL_FEATURES]

    def _worst_metric(self, metrics, ntype="gp"):
        """Metric deviating most from node-type baseline (the trigger metric)."""
        base        = NODE_TYPE_BASELINES.get(ntype, NODE_TYPE_BASELINES["gp"])
        worst_name  = None
        worst_ratio = 0.0
        for metric in ALL_FEATURES:
            val    = metrics.get(metric, base[metric])
            center = base[metric]
            if center == 0: continue
            ratio  = abs(val - center) / max(abs(center), 1.0)
            if ratio > worst_ratio:
                worst_ratio = ratio
                worst_name  = metric
        return worst_name


# ── Standalone test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    from graph.topology_builder import build_bharatnet_topology, get_node_metrics

    print("\n" + "=" * 70)
    print("  AnomalyEngine — Standalone Test")
    print("=" * 70)

    G = build_bharatnet_topology(data_dir="data")

    engine = AnomalyEngine()

    # Train if needed
    if not engine.is_trained:
        engine.fit(G, n_samples=300)

    # Test 1: Normal network — no faults
    print("\n[Test 1] Normal network — expect all 'normal'")
    normal_metrics = get_node_metrics(G)
    results = engine.detect(normal_metrics)

    anomalous = [n for n, d in results.items() if d["is_anomaly"]]
    print(f"  Nodes flagged anomalous: {len(anomalous)} / {len(results)}")
    assert len(anomalous) < 10, "Too many false positives on normal data"
    print("  ✓ PASS — false positive rate acceptable")

    # Test 2: Inject fault at BHQ-KARAIKAL
    print("\n[Test 2] Voltage Issue fault at BHQ-KARAIKAL — expect CRITICAL")
    fault_metrics = get_node_metrics(G)
    fault_node = "BHQ-KARAIKAL"

    # Apply Voltage Issue signature
    fault_metrics[fault_node].update({
        "cpu":            22.0,
        "memory":         35.0,
        "bandwidth_util":  0.0,    # power cut
        "packet_loss":     0.5,
        "latency_ms":      2.1,
        "voltage":        11.2,    # DC rail dying
        "optical_power_dbm": -8.0,
    })

    results2 = engine.detect(fault_metrics)
    fd = results2[fault_node]

    print(f"  {fault_node}")
    print(f"    anomaly_score  : {fd['anomaly_score']}")
    print(f"    is_anomaly     : {fd['is_anomaly']}")
    print(f"    severity       : {fd['severity']}")
    print(f"    trigger_metric : {fd['trigger_metric']}")

    assert fd["is_anomaly"],  "Fault node should be flagged anomalous"
    assert fd["severity"] in ("critical", "warning"), "Expected critical or warning"
    print("  ✓ PASS")

    # Test 3: Cross-validation
    print("\n[Test 3] Cross-validate fault_type against SNMP signature")
    cv = engine.cross_validate_fault_type("Voltage Issue", fault_metrics[fault_node])
    print(f"  Voltage Issue cross-validation score: {cv:.2f}")
    assert cv > 0.3, "Cross-validation should be > 0.3 for matching signature"
    print("  ✓ PASS")

    # Test 4: Top anomalies
    print("\n[Test 4] get_top_anomalies()")
    top = engine.get_top_anomalies(results2, top_n=3)
    print(f"  Top {len(top)} anomalies:")
    for node, data in top:
        print(f"    {node:30}  score={data['anomaly_score']:+.3f}  "
              f"severity={data['severity']}")

    print("\n" + "=" * 70)
    print("  All tests passed ✓")
    print("=" * 70)