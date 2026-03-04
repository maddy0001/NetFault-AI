"""
engines/nlp_engine.py

NLP Syslog Classifier — 6 Fault Types.

PRIMARY:  distilBERT fine-tuned model (loads from models/distilbert_finetuned/)
FALLBACK: Rule-based regex classifier (instant, no model needed)

FAULT TYPES (6 classes):
    0  Voltage Issue           — Battery/UPS warnings + 0 bandwidth
    1  Hardware Defect         — SFP/laser/transceiver failures
    2  Traffic Congestion      — QoS drops, buffer exhaustion, saturation
    3  Latency Degradation     — RTT spikes, micro-bending, fiber dispersion
    4  Connection Issue        — BGP/OSPF drops, fiber cut, LOS alarms
    5  Legacy Device Bottleneck — 99% CPU/Memory with near-zero throughput

OSI LAYER MAPPING:
    Voltage Issue           → Layer 1 (Physical — power)
    Hardware Defect         → Layer 1 (Physical — optical hardware)
    Traffic Congestion      → Layer 2/3 (Data Link / Network)
    Latency Degradation     → Layer 1/2 (Physical fiber + Data Link timing)
    Connection Issue        → Layer 1/3 (Fiber cut / BGP routing)
    Legacy Device Bottleneck → Layer 2 (Data Link — switching plane)

USAGE:
    engine = NLPEngine()
    result = engine.classify("syslog text here")
    print(result['label'])       # "Voltage Issue"
    print(result['confidence'])  # 0.96
    print(result['osi_layer'])   # 1
"""

import re
import os
import json
import sys
from pathlib import Path


# ── CONSTANTS ────────────────────────────────────────────────────────────────

FAULT_TYPES = [
    "Voltage Issue",
    "Hardware Defect",
    "Traffic Congestion",
    "Latency Degradation",
    "Connection Issue",
    "Legacy Device Bottleneck",
]

LABEL2ID = {ft: i for i, ft in enumerate(FAULT_TYPES)}
ID2LABEL = {i: ft for i, ft in enumerate(FAULT_TYPES)}

# OSI layer each fault maps to (primary layer)
OSI_LAYER = {
    "Voltage Issue":            1,   # Physical — power infrastructure
    "Hardware Defect":          1,   # Physical — optical components
    "Traffic Congestion":       3,   # Network — QoS / data plane
    "Latency Degradation":      1,   # Physical — fiber anomaly
    "Connection Issue":         3,   # Network — routing / fiber cut
    "Legacy Device Bottleneck": 2,   # Data Link — switching plane
}

# Human-readable OSI layer names
OSI_LAYER_NAMES = {
    1: "Physical",
    2: "Data Link",
    3: "Network",
    4: "Transport",
    5: "Session",
    6: "Presentation",
    7: "Application",
}

MODEL_DIR = "models/distilbert_finetuned"


# ═══════════════════════════════════════════════════════════════════════════════
# REGEX RULE-BASED CLASSIFIER (fallback)
# ═══════════════════════════════════════════════════════════════════════════════

# Each list contains regex patterns for that fault type.
# More specific patterns are listed first.
RULE_PATTERNS = {

    "Voltage Issue": [
        r"battery.{0,30}(critical|low|fail|discharg)",
        r"ups.{0,30}(fail|battery|runtime|activat)",
        r"power.{0,20}(supply|feed|module).{0,20}(fail|undervolt|degrad)",
        r"undervolt",
        r"voltage.{0,20}(drop|fluctuat|spike|brownout|surge)",
        r"dc.{0,10}(input|rail|voltage).{0,20}(low|degrad|unstable)",
        r"rectifier.{0,20}fail",
        r"generator.{0,20}(fuel|fail)",
        r"bandwidth.{0,10}(0%|0 mbps|0 kbps|utilization.*0)",
        r"mains.{0,20}(power|lost)",
        r"psu.{0,20}(fail|load|voltage)",
        r"battery.{0,10}\d+%",
        r"pwrfail|pwrspike|pwrredundancy",
    ],

    "Hardware Defect": [
        r"sfp.{0,30}(fail|fault|unsupported|remove|temp)",
        r"laser.{0,20}(fail|fault|shutdown|degrad)",
        r"transceiver.{0,20}(fail|remove|mismatch)",
        r"gbic.{0,20}(remove|fail)",
        r"tx.{0,10}(power|fault|bias)",
        r"rx.{0,10}power.{0,20}(degrad|low|threshold|dbm)",
        r"optical.{0,20}(amplifier|module).{0,20}fail",
        r"dom.{0,20}alert",
        r"asic.{0,20}(fail|unresponsive|error|parity)",
        r"line.{0,10}card.{0,20}(fail|hardware)",
        r"hardware.{0,20}(parity|fault|fatal|board|defect)",
        r"fan.{0,10}(fail|module)",
        r"flash.{0,10}(fail|bad sector|hardware)",
        r"optics.{0,20}(fail|defect|end.of.life)",
        r"gpon.{0,20}hwfail",
        r"port.{0,20}hardware.{0,20}fail",
        r"(-\d{1,2}\.\d|\bdBm\b).{0,20}(below|threshold|defect)",
    ],

    "Traffic Congestion": [
        r"qos.{0,20}(drop|policer|exceed|wred|shaper)",
        r"packet.{0,10}drop",
        r"tail.{0,5}drop",
        r"queue.{0,15}(full|exhaust|depth|starv)",
        r"buffer.{0,15}(exhaust|full|overflow|congestion)",
        r"utilization.{0,10}9[0-9]",
        r"nobuffer|no.buffer",
        r"fabric.{0,15}congestion",
        r"hol.blocking",
        r"burst.{0,20}(overflow|exceed)",
        r"policing.{0,20}(conform|exceed|non.conform)",
        r"bandwidth.{0,15}saturat",
        r"memcongestion",
        r"aggregate.{0,20}exceed",
        r"input.{0,10}queue.{0,10}(drop|full)",
        r"output.{0,10}queue.{0,10}(drop|full)",
        r"(90|91|92|93|94|95|96|97|98|99|100)%.{0,20}(utiliz|full|saturate)",
    ],

    "Latency Degradation": [
        r"rtt.{0,20}(spike|increase|degrad|elevat)",
        r"latency.{0,20}(spike|degrad|increase|sla|ms)",
        r"micro.?bend",
        r"macro.?bend",
        r"fiber.{0,20}(bend|attenuat|dispersion|temperature)",
        r"chromatic.{0,20}dispersion",
        r"polarization.{0,20}mode.{0,20}dispersion",
        r"raman.{0,20}scatter",
        r"splice.{0,20}loss",
        r"attenuat.{0,20}(increas|dB|degrad)",
        r"ip.{0,5}sla.{0,20}(fail|exceed|breach|violat)",
        r"jitter.{0,20}(ms|\d+)",
        r"ranging.{0,20}(fail|timeout|error|delay)",
        r"timing.{0,20}(sync|drift|phase.error)",
        r"gpon.{0,20}(dba|ranging|equalization)",
        r"serialization.{0,20}delay",
        r"queuing.{0,20}latency",
        r"propagation.{0,20}delay",
        r"\d{3,4}ms.{0,20}(latency|rtt|delay)",
    ],

    "Connection Issue": [
        r"bgp.{0,30}(adjchange|down|hold.timer|notification|cease|session)",
        r"ospf.{0,20}(adjchg|down|dead.interval|neighbor.down)",
        r"fiber.{0,10}(cut|break|discon)",
        r"los.{0,20}(alarm|signal|detected)",
        r"loss.{0,10}(of.signal|of.frame)",
        r"lof.{0,20}(detected|alarm)",
        r"onu.{0,20}(lost|offline|down)",
        r"gpon.{0,20}downstream.{0,20}(lost|fail)",
        r"fiber.{0,10}state.{0,10}change",
        r"third.party.{0,20}damage",
        r"rogue.{0,10}onu",
        r"otdr.{0,20}(fault|locat|km)",
        r"dig.up|dig up",
        r"hold.timer.expired",
        r"bgp.{0,20}notification.{0,20}sent",
        r"bgp.{0,20}maxprefix",
        r"link.{0,10}(down|fail|disconnect)",
        r"lineproto.{0,20}down",
        r"loss.{0,10}carrier",
        r"no.{0,10}keep.alive",
        r"tcp.{0,20}(reset|session.terminat)",
    ],

    "Legacy Device Bottleneck": [
        r"cpu.{0,20}(hog|utiliz|at\s+9[0-9]%|98%|99%|100%)",
        r"legacy.{0,30}(device|hardware|bottleneck|limit|perform)",
        r"sustained.{0,20}cpu.{0,20}(9[0-9]|100)%",
        r"watchdog.{0,20}(timer|expire)",
        r"mac.{0,20}(table.full|address.table|overflow)",
        r"cam.{0,20}(full|overflow|table)",
        r"tcam.{0,20}(full|overflow|exhaust)",
        r"arp.{0,20}(flood|storm|table)",
        r"lomem|low.memory|memory.{0,20}(critical|exhausted|lomem)",
        r"malloc.{0,15}fail",
        r"interrupt.{0,20}(rate|saturate|sec)",
        r"proc.{0,10}(hog|mem|memory)",
        r"forwarding.{0,20}(degrad|table.truncat|plane.offline)",
        r"software.{0,20}switching",
        r"memory.{0,15}\d+%.{0,15}(9[0-9]|100)%",
        r"throughput.{0,20}(\d{1,2}\s*mbps|mbps.*capac)",
        r"free.{0,10}memory.{0,20}(mb|kb).{0,20}(low|critical|\d+)",
        r"sched.{0,20}overload",
        r"firmware.{0,20}\d+.{0,10}year",
        r"cpu.{0,20}9[0-9]%.+throughput|throughput.+cpu.{0,20}9[0-9]%",
    ],
}


def _classify_regex(text):
    """
    Score each fault type by counting how many of its regex patterns match.
    Returns (best_label, confidence, scores_dict).

    Confidence: scaled from pattern match ratio to 0.75–0.97 range.
    """
    text_lower = text.lower()
    scores = {}

    for label, patterns in RULE_PATTERNS.items():
        score = 0
        matched = 0
        for pattern in patterns:
            if re.search(pattern, text_lower, re.IGNORECASE):
                score += 1
                matched += 1
        scores[label] = score

    best_label = max(scores, key=scores.get)
    best_score = scores[best_label]
    total      = sum(scores.values())

    if total == 0:
        # Nothing matched — default to Connection Issue (most common fallback)
        return "Connection Issue", 0.52, scores

    raw_ratio  = best_score / total
    confidence = round(0.75 + (raw_ratio * 0.22), 3)
    confidence = min(0.97, confidence)

    return best_label, confidence, scores


def _extract_interface(text):
    """Extract interface name from syslog message."""
    patterns = [
        r"(TenGigabitEthernet[\d/\.]+)",
        r"(GigabitEthernet[\d/\.]+)",
        r"(FastEthernet[\d/\.]+)",
        r"(Ethernet[\d/\.]+)",
        r"(Serial[\d/\.]+)",
        r"(gpon-olt[\s\d/\-]+)",
        r"(gpon[\s\d/\-]+)",
        r"(Te[\d/\.]+)",
        r"(Gi[\d/\.]+)",
        r"(Fa[\d/\.]+)",
        r"(eth[\d/\.]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()

    # Protocol sessions
    if re.search(r"bgp|ospf", text, re.IGNORECASE):
        return "BGP/Routing Session"
    if re.search(r"gpon|olt|onu", text, re.IGNORECASE):
        return "GPON Port"

    return "Unknown"


def _extract_device(text):
    """Try to extract the device name from syslog message."""
    patterns = [
        r"(BHQ-[\w\-]+)",
        r"(DHQ-[\w\-]+)",
        r"(SHQ-[\w\-]+)",
        r"(OLT-[\w\-]+)",
        r"(ROUTER-[\w\-]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1).upper()
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# DISTILBERT INFERENCE
# ═══════════════════════════════════════════════════════════════════════════════

class _ModelClassifier:
    """
    Unified model classifier — tries TF-IDF/SVM first, then distilBERT.

    Priority order:
      1. TF-IDF + LinearSVC  (tfidf_svm_model.pkl)   — trained offline, <1ms
      2. distilBERT           (tokenizer_config.json)  — if available
      3. Rule-based regex     (always available)        — automatic fallback

    This design means train_distilbert.py (which now trains TF-IDF/SVM)
    works seamlessly without any network access.
    """

    def __init__(self, model_dir):
        self.model_dir   = model_dir
        self._pipeline   = None   # distilBERT pipeline (if loaded)
        self._tfidf_svm  = None   # TF-IDF/SVM pipeline (if loaded)
        self._label_map  = None
        self._available  = False
        self._model_type = None   # "tfidf_svm" | "distilbert"

    def _try_load(self):
        """Try TF-IDF/SVM first, then distilBERT. Returns True if any loaded."""
        model_path = Path(self.model_dir)
        if not model_path.exists():
            return False

        # ── Option 1: TF-IDF + SVM ────────────────────────────────────────
        svm_pkl = model_path / "tfidf_svm_model.pkl"
        if svm_pkl.exists():
            try:
                import pickle
                with open(svm_pkl, "rb") as f:
                    self._tfidf_svm = pickle.load(f)
                lm_path = model_path / "label_map.json"
                if lm_path.exists():
                    with open(lm_path) as f:
                        self._label_map = json.load(f)
                self._available  = True
                self._model_type = "tfidf_svm"
                return True
            except Exception as e:
                print(f"  [NLPEngine] TF-IDF/SVM load failed: {e}")

        # ── Option 2: distilBERT ──────────────────────────────────────────
        required = ["config.json", "tokenizer_config.json"]
        if any((model_path / f).exists() for f in required):
            try:
                import torch
                from transformers import pipeline

                device = 0 if torch.cuda.is_available() else -1
                self._pipeline = pipeline(
                    "text-classification",
                    model=str(model_path),
                    tokenizer=str(model_path),
                    device=device,
                    return_all_scores=True,
                )
                lm_path = model_path / "label_map.json"
                if lm_path.exists():
                    with open(lm_path) as f:
                        self._label_map = json.load(f)
                self._available  = True
                self._model_type = "distilbert"
                return True
            except Exception as e:
                print(f"  [NLPEngine] distilBERT load failed: {e}")

        return False

    def classify(self, text):
        """
        Run inference. Returns (label, confidence, scores_dict) or None.
        """
        if not self._available:
            if not self._try_load():
                return None

        # ── TF-IDF/SVM inference ──────────────────────────────────────────
        if self._model_type == "tfidf_svm" and self._tfidf_svm is not None:
            try:
                pred_id  = int(self._tfidf_svm.predict([text])[0])
                probs    = self._tfidf_svm.predict_proba([text])[0]
                if self._label_map:
                    label = self._label_map["id2label"].get(str(pred_id), str(pred_id))
                    all_scores = {
                        self._label_map["id2label"].get(str(i), str(i)): round(float(p), 4)
                        for i, p in enumerate(probs)
                    }
                else:
                    label = ID2LABEL.get(pred_id, str(pred_id))
                    all_scores = {ID2LABEL.get(i, str(i)): round(float(p), 4)
                                  for i, p in enumerate(probs)}
                confidence = round(float(probs[pred_id]), 4)
                return label, confidence, all_scores
            except Exception as e:
                print(f"  [NLPEngine] TF-IDF/SVM inference error: {e}")
                return None

        # ── distilBERT inference ──────────────────────────────────────────
        if self._model_type == "distilbert" and self._pipeline is not None:
            try:
                result    = self._pipeline(text[:512])[0]
                best      = max(result, key=lambda x: x["score"])
                label_key = best["label"]
                if self._label_map:
                    idx   = int(label_key.split("_")[-1])
                    label = self._label_map["id2label"].get(str(idx), label_key)
                else:
                    label = label_key
                scores = {}
                for item in result:
                    idx = int(item["label"].split("_")[-1])
                    ft  = (self._label_map["id2label"].get(str(idx), item["label"])
                           if self._label_map else item["label"])
                    scores[ft] = round(item["score"], 4)
                return label, round(float(best["score"]), 4), scores
            except Exception as e:
                print(f"  [NLPEngine] distilBERT inference error: {e}")
                return None

        return None


# Keep _BERTClassifier as an alias for backward compatibility
_BERTClassifier = _ModelClassifier
# ═══════════════════════════════════════════════════════════════════════════════
# MAIN NLP ENGINE CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class NLPEngine:
    """
    6-class syslog fault classifier.

    Tries distilBERT first; falls back to rule-based regex if model
    is not available or not yet trained.

    USAGE:
        engine = NLPEngine()
        result = engine.classify("syslog text")

        result = {
            "label":      "Voltage Issue",
            "label_id":   0,
            "confidence": 0.97,
            "method":     "distilbert",          # or "rule_based" / "fallback"
            "osi_layer":  1,
            "osi_name":   "Physical",
            "interface":  "GigabitEthernet0/1",
            "device":     "BHQ-KARAIKAL",
            "syslog":     "truncated syslog...",
            "all_scores": {"Voltage Issue": 0.97, ...}   # all 6 class scores
        }
    """

    def __init__(self, model_dir=MODEL_DIR):
        self._bert = _ModelClassifier(model_dir)
        self._bert_attempted = False

        # Check immediately (non-blocking) whether any model exists
        model_path = Path(model_dir)
        svm_pkl    = model_path / "tfidf_svm_model.pkl"
        bert_cfg   = model_path / "tokenizer_config.json"

        self._model_exists = model_path.exists() and (svm_pkl.exists() or bert_cfg.exists())

        if self._model_exists:
            loaded = self._bert._try_load()
            if loaded:
                mtype = self._bert._model_type
                print(f"NLP Engine: ✓ {mtype} model ready")
            else:
                print("NLP Engine: ⚠ Model load failed — using rule-based fallback")
        else:
            print("NLP Engine: No trained model found — using rule-based fallback")
            print(f"  (Train model: python training/train_distilbert.py)")

    @property
    def using_bert(self):
        """True if any ML model (TF-IDF/SVM or distilBERT) is loaded."""
        return self._bert._available

    @property
    def model_type(self):
        """Returns 'tfidf_svm', 'distilbert', or 'rule_based'."""
        if self._bert._available:
            return self._bert._model_type
        return "rule_based"

    def classify(self, syslog_text, fault_node=None):
        """
        Classify a syslog message into one of 6 fault types.

        Priority: TF-IDF/SVM → distilBERT → rule-based regex

        Args:
            syslog_text: Raw syslog string
            fault_node:  Optional node name for context (display only)

        Returns:
            dict with full classification result
        """
        # ── Try ML model first (TF-IDF/SVM or distilBERT) ─────────────────
        ml_result = None
        if self._bert._available:
            ml_result = self._bert.classify(syslog_text)

        # ── Build result ───────────────────────────────────────────────────
        if ml_result is not None:
            label, confidence, all_scores = ml_result
            method = self._bert._model_type or "ml_model"
        else:
            # Regex fallback
            label, confidence, score_dict = _classify_regex(syslog_text)
            total = sum(score_dict.values()) or 1
            all_scores = {k: round(v / total, 4) for k, v in score_dict.items()}
            method = "rule_based" if confidence > 0.52 else "fallback"

        # ── Extract context ────────────────────────────────────────────────
        interface = _extract_interface(syslog_text)
        device    = fault_node or _extract_device(syslog_text) or "Unknown"
        osi       = OSI_LAYER.get(label, 1)

        return {
            "label":      label,
            "label_id":   LABEL2ID.get(label, -1),
            "confidence": confidence,
            "method":     method,
            "osi_layer":  osi,
            "osi_name":   OSI_LAYER_NAMES.get(osi, "Unknown"),
            "interface":  interface,
            "device":     device,
            "fault_node": fault_node,
            "syslog":     syslog_text[:120] + "..." if len(syslog_text) > 120 else syslog_text,
            "all_scores": all_scores,
        }

    def classify_batch(self, syslog_list):
        """
        Classify multiple syslog messages.

        Args:
            syslog_list: list of syslog strings

        Returns:
            list of result dicts
        """
        return [self.classify(s) for s in syslog_list]

    def get_fault_types(self):
        """Return the list of all 6 fault type labels."""
        return FAULT_TYPES

    def get_osi_layer(self, label):
        """Return OSI layer number for a given fault label."""
        return OSI_LAYER.get(label, 1)


# ── Standalone test ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "="*60)
    print("  NLP Engine — Self Test (6 Fault Types)")
    print("="*60 + "\n")

    engine = NLPEngine()
    print(f"\nUsing: {'distilBERT' if engine.using_bert else 'rule-based fallback'}\n")

    TEST_CASES = [
        (
            "%POWER-2-CRIT: Power supply on BHQ-KARAIKAL reporting undervoltage 11.5V DC. Bandwidth utilization: 0%.",
            "Voltage Issue",
        ),
        (
            "%OPTICS-3-SFP_FAIL: SFP module in GigabitEthernet0/1 on BHQ-ARIANKUPPAM has failed. Tx power: -35 dBm.",
            "Hardware Defect",
        ),
        (
            "%QOS-3-POLICER_DROP: Policy-map HQ on BHQ-VILLIANUR-1 GigabitEthernet0/0 exceeded 1Gbps. Packets dropped: 45000/sec.",
            "Traffic Congestion",
        ),
        (
            "%OLT-3-RTT_SPIKE: RTT spike detected on BHQ-VILLIANUR-2 — average latency increased from 3ms to 420ms. Micro-bending suspected.",
            "Latency Degradation",
        ),
        (
            "%BGP-5-ADJCHANGE: neighbor 10.0.0.2 on DHQ-PONDICHERRY Down — Hold Timer Expired. Session terminated.",
            "Connection Issue",
        ),
        (
            "%SYS-3-CPUHOG: BHQ-KARAIKAL CPU at 98% for 120 seconds. Throughput: 8 Mbps (device capacity: 1000 Mbps). Legacy device bottleneck.",
            "Legacy Device Bottleneck",
        ),
    ]

    passed = 0
    print(f"{'#':<3} {'Expected':<28} {'Got':<28} {'Conf':>6}  {'OSI':<12} {'Method'}")
    print("-" * 100)

    for i, (syslog, expected) in enumerate(TEST_CASES):
        result = engine.classify(syslog)
        got    = result["label"]
        conf   = result["confidence"]
        osi    = f"L{result['osi_layer']} {result['osi_name']}"
        method = result["method"]
        ok     = "✓" if got == expected else "✗"

        if got == expected:
            passed += 1

        print(f"{ok}{i+1:<3} {expected:<28} {got:<28} {conf:>5.0%}  {osi:<12} {method}")

    print("-" * 100)
    print(f"\nResults: {passed}/{len(TEST_CASES)} correct")
    print(f"Method: {'distilBERT' if engine.using_bert else 'rule-based'}")

    # Show full result for first test
    print(f"\nFull result for test 1:")
    r = engine.classify(TEST_CASES[0][0])
    for k, v in r.items():
        if k != "all_scores":
            print(f"  {k:<12} {v}")
    print(f"  {'all_scores':<12}")
    for ft, score in r["all_scores"].items():
        bar = "█" * int(score * 20)
        print(f"    {ft:<28} {score:.3f} {bar}")