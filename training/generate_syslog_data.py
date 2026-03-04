"""
training/generate_syslog_data.py

Generates 3,600 labelled syslog training samples for distilBERT fine-tuning.
600 samples per fault type × 6 fault types = 3,600 total.

FAULT TYPES:
    0  Voltage Issue           — Battery/power warnings + 0 bandwidth
    1  Hardware Defect         — SFP/laser module failures
    2  Traffic Congestion      — QoS drops, buffer exhaustion
    3  Latency Degradation     — RTT spikes, micro-bending fiber
    4  Connection Issue        — BGP flaps, fiber state changes, LOS alarms
    5  Legacy Device Bottleneck — 99% CPU/Memory with low throughput

OUTPUT:
    data/syslog_training_data.csv
    Columns: message, label, fault_type

USAGE:
    python training/generate_syslog_data.py
"""

import random
import csv
import os
from pathlib import Path

random.seed(42)

# ── LABEL MAP ────────────────────────────────────────────────────────────────
FAULT_TYPES = [
    "Voltage Issue",
    "Hardware Defect",
    "Traffic Congestion",
    "Latency Degradation",
    "Connection Issue",
    "Legacy Device Bottleneck",
]

LABEL_MAP = {name: idx for idx, name in enumerate(FAULT_TYPES)}

# ── SHARED VOCABULARY ────────────────────────────────────────────────────────
DEVICES = [
    "BHQ-KARAIKAL", "BHQ-ARIANKUPPAM", "BHQ-VILLIANUR-1", "BHQ-VILLIANUR-2",
    "DHQ-KARAIKAL", "DHQ-PONDICHERRY", "SHQ-PUDUCHERRY",
    "OLT-KRK-01", "OLT-ARK-01", "OLT-VLN-01", "OLT-VLN-02",
    "ROUTER-CORE-01", "ROUTER-AGG-01", "ROUTER-AGG-02",
]

INTERFACES = [
    "GigabitEthernet0/0", "GigabitEthernet0/1", "GigabitEthernet1/0",
    "GigabitEthernet1/1", "TenGigabitEthernet0/0", "TenGigabitEthernet0/1",
    "FastEthernet0/0", "Serial0/0/0", "gpon-olt 0/1", "gpon-olt 0/2",
    "gpon-olt 1/0", "gpon-olt 1/1", "eth0", "eth1",
]

IPS = [
    "10.0.0.1", "10.0.0.2", "192.168.1.1", "192.168.1.2",
    "172.16.0.1", "172.16.0.2", "10.10.10.1", "10.20.30.1",
]

SEVERITIES = ["CRIT", "ERR", "WARNING", "ALERT", "EMERG"]
FACILITIES  = ["%SYS", "%LINEPROTO", "%LINK", "%BGP", "%OSPF",
               "%QOS", "%OLT", "%POWER", "%HARDWARE", "%OPTICS"]


def rand(lst):
    return random.choice(lst)

def randint(a, b):
    return random.randint(a, b)

def randf(a, b, dp=1):
    return round(random.uniform(a, b), dp)


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE 0 — Voltage Issue
# Signature: battery/UPS alarms + power fluctuation + 0 bandwidth
# OSI Layer: 1 (Physical — power infrastructure)
# ═══════════════════════════════════════════════════════════════════════════════

VOLTAGE_TEMPLATES = [
    # Battery / UPS critical
    lambda: f"%POWER-{rand(SEVERITIES)}: Device {rand(DEVICES)} battery backup CRITICAL — voltage dropped to {randf(10.2, 11.8)}V (threshold 12V). Bandwidth utilization: 0%.",
    lambda: f"%SYS-0-EMERG: UPS failure on {rand(DEVICES)} — mains power lost, battery at {randint(2, 15)}% capacity. Interface {rand(INTERFACES)} shutdown.",
    lambda: f"%POWER-2-CRIT: Power supply unit PSU-{randint(1,2)} on {rand(DEVICES)} reporting undervoltage {randf(10.0, 11.9)}V DC. Traffic throughput dropped to 0 Mbps.",
    lambda: f"%SYS-3-ERR: Voltage fluctuation detected on {rand(DEVICES)}: DC input {randf(10.5, 11.9)}V, expected 12V ±5%. Link utilization: 0%.",
    lambda: f"%POWER-1-ALERT: {rand(DEVICES)} — battery backup engaged. Remaining runtime {randint(5, 25)} minutes. All interfaces reporting 0% utilization.",
    # Power module failures
    lambda: f"%HARDWARE-3-POWER_FAIL: Power module {randint(1,2)} failed on {rand(DEVICES)}. Redundant supply carrying full load. DC voltage: {randf(11.0, 11.8)}V.",
    lambda: f"%POWER-2-UNDERVOLT: {rand(DEVICES)} input voltage {randf(10.2, 11.5)}V below operational threshold. Interface {rand(INTERFACES)} disabled. Bandwidth: 0 Kbps.",
    lambda: f"%SYS-1-PWRFAIL: Critical: {rand(DEVICES)} power feed A failure. Operating on feed B only. Voltage nominal: {randf(10.8, 11.9)}V. Traffic suspended.",
    lambda: f"%POWER-0-BATTERY_LOW: {rand(DEVICES)} UPS battery critically low at {randint(3, 8)}%. Estimated {randint(2, 10)} minutes remaining. Bandwidth utilization 0%.",
    lambda: f"%OLT-3-POWER: OLT {rand(DEVICES)} power supply degraded — output {randf(11.0, 11.8)}V DC. GPON downstream bandwidth: 0 Mbps. Initiating graceful shutdown.",
    # Thermal / power interaction
    lambda: f"%POWER-2-OVERTEMP: {rand(DEVICES)} power supply temperature {randint(72, 89)}°C — throttling to prevent failure. Voltage output: {randf(11.2, 11.9)}V. Bandwidth: 0%.",
    lambda: f"%SYS-3-PWRREDUNDANCY: {rand(DEVICES)} lost power redundancy. Single PSU load: {randint(88, 99)}%. DC rail voltage: {randf(10.9, 11.8)}V. Throughput: 0 Kbps.",
    lambda: f"SNMP TRAP {rand(DEVICES)}: upsOutputVoltage={randf(10.1, 11.8)}V upsEstimatedRuntime={randint(3, 20)}min upsBandwidthUtil=0pct",
    lambda: f"%POWER-1-ALERT: {rand(DEVICES)} generator fuel low — {randint(10, 25)}% remaining. UPS online. Battery voltage: {randf(11.0, 11.9)}V. All traffic halted.",
    lambda: f"[{rand(DEVICES)}] ALARM: Site power outage. UPS activated. Battery {randint(5, 30)}% charged. DC voltage {randf(10.5, 11.8)}V. Interface bandwidth: 0 Mbps.",
    # Surge / spike events
    lambda: f"%POWER-3-SURGE: Voltage spike detected on {rand(DEVICES)} — peak {randf(13.5, 15.2)}V, duration {randint(50, 500)}ms. Interface {rand(INTERFACES)} protected. Traffic: 0%.",
    lambda: f"%SYS-2-PWRSPIKE: {rand(DEVICES)} input voltage spike to {randf(13.2, 14.8)}V. Surge suppressor activated. Bandwidth suspended during protection sequence.",
    lambda: f"%POWER-2-BROWNOUT: {rand(DEVICES)} experiencing brownout condition — voltage {randf(10.0, 11.5)}V. {rand(INTERFACES)} administratively shutdown. Utilization: 0%.",
    lambda: f"ALARM [{rand(DEVICES)}]: DC input unstable. Voltage range {randf(10.2, 11.0)}-{randf(11.5, 12.5)}V over last {randint(5, 30)} min. Bandwidth: 0 Mbps.",
    lambda: f"%POWER-1-CRIT: {rand(DEVICES)} rectifier failure. Battery discharging at {randint(3, 8)}A. Estimated {randint(10, 45)} minutes to shutdown. Traffic: 0 Kbps.",
]


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE 1 — Hardware Defect
# Signature: SFP/laser module, transceiver, optic failures
# OSI Layer: 1 (Physical — optical hardware)
# ═══════════════════════════════════════════════════════════════════════════════

HARDWARE_TEMPLATES = [
    # SFP / Transceiver failures
    lambda: f"%OPTICS-3-SFP_FAIL: SFP module in {rand(INTERFACES)} on {rand(DEVICES)} has failed. Tx power: {randf(-40, -15)} dBm (threshold: -8 dBm). Link down.",
    lambda: f"%HARDWARE-2-TRANSCEIVER: {rand(DEVICES)} {rand(INTERFACES)} — transceiver module removed or not responding. DOM monitoring lost.",
    lambda: f"%OPTICS-1-LASER_FAIL: Laser module failure on {rand(DEVICES)} port {rand(INTERFACES)}. Transmit power degraded to {randf(-35, -20)} dBm. GPON link offline.",
    lambda: f"%LINEPROTO-5-UPDOWN: Interface {rand(INTERFACES)} on {rand(DEVICES)} changed state to down — SFP hardware defect detected. Rx power: {randf(-38, -25)} dBm.",
    lambda: f"%HARDWARE-3-SFP_TEMP: SFP in {rand(DEVICES)} {rand(INTERFACES)} temperature {randint(80, 95)}°C exceeds maximum {randint(70, 80)}°C. Module shutting down.",
    # Optical / fiber hardware
    lambda: f"%OLT-2-OPTICS_FAIL: {rand(DEVICES)} optical module on {rand(INTERFACES)} reporting Rx power {randf(-45, -30)} dBm — below LOS threshold. Laser defect suspected.",
    lambda: f"%HARDWARE-2-PORT_FAIL: Physical port {rand(INTERFACES)} on {rand(DEVICES)} hardware failure — ASIC reported CRC errors {randint(10000, 99999)}/sec. Port disabled.",
    lambda: f"%OPTICS-0-LASER_SHUTDOWN: Emergency laser shutdown on {rand(DEVICES)} {rand(INTERFACES)} — Tx power exceeded safe limit {randf(4.0, 6.0)} dBm. Module defective.",
    lambda: f"%SFP-3-UNSUPPORTED: Unsupported SFP module in {rand(DEVICES)} {rand(INTERFACES)}. Vendor ID mismatch. Interface disabled for hardware safety.",
    lambda: f"%HARDWARE-1-GBIC_REMOVED: GBIC/SFP removed from {rand(DEVICES)} slot {rand(INTERFACES)}. Interface operationally down. Physical layer fault.",
    # Board / ASIC failures
    lambda: f"%HARDWARE-0-FATAL: {rand(DEVICES)} line card hardware failure — ASIC on slot {randint(0, 3)} unresponsive. {randint(4, 16)} ports offline.",
    lambda: f"%SYS-2-HARDWARE_ERR: {rand(DEVICES)} detected hardware parity error on forwarding ASIC. Packet processing halted on {rand(INTERFACES)}.",
    lambda: f"%HARDWARE-3-FAN_FAIL: Fan module {randint(1, 4)} failure on {rand(DEVICES)}. Temperature rising: {randint(65, 78)}°C. Hardware protection activated.",
    lambda: f"%OLT-2-GPON_HWFAIL: GPON hardware controller fault on {rand(DEVICES)} — PON port {rand(INTERFACES)} reporting uncorrectable hardware errors. Port disabled.",
    lambda: f"%HARDWARE-2-FLASH_ERR: {rand(DEVICES)} flash memory hardware failure — {randint(1, 10)} bad sectors detected. Boot image integrity compromised.",
    # DOM / diagnostic failures  
    lambda: f"%OPTICS-2-DOM_ALERT: {rand(DEVICES)} {rand(INTERFACES)} DOM: Tx Bias current {randf(80, 150)} mA (max 80 mA). Laser hardware degradation detected.",
    lambda: f"%HARDWARE-3-OPTICAL: {rand(DEVICES)} optical amplifier failure on {rand(INTERFACES)}. Signal loss: {randf(15, 30)} dB. Hardware replacement required.",
    lambda: f"%SFP-2-TX_FAULT: Transmit fault asserted on {rand(DEVICES)} {rand(INTERFACES)} SFP. Tx power: {randf(-40, -25)} dBm. Physical hardware defect.",
    lambda: f"%HARDWARE-2-BOARD: {rand(DEVICES)} supervisor board {randint(0,1)} hardware failure detected. Switchover initiated. Affected interfaces: {randint(4, 24)}.",
    lambda: f"%OLT-3-OPTICS: SFP laser module on {rand(DEVICES)} port {rand(INTERFACES)} end-of-life: Tx power declining {randf(0.5, 2.0)} dBm/week. Replacement advised.",
]


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE 2 — Traffic Congestion
# Signature: QoS drops, buffer exhaustion, bandwidth saturation
# OSI Layer: 2/3
# ═══════════════════════════════════════════════════════════════════════════════

CONGESTION_TEMPLATES = [
    lambda: f"%QOS-3-POLICER_DROP: Policy-map HQ on {rand(DEVICES)} {rand(INTERFACES)} — exceeded {randint(800, 1000)} Mbps. Packets dropped: {randint(10000, 99999)}/sec.",
    lambda: f"%SYS-3-QUEUE_FULL: {rand(DEVICES)} output queue on {rand(INTERFACES)} full ({randint(96, 100)}%). Tail-drop active. {randint(5000, 50000)} packets discarded.",
    lambda: f"%LINEPROTO-3-CONGESTION: {rand(DEVICES)} {rand(INTERFACES)} utilization {randf(95, 99.9)}%. Input queue drops: {randint(1000, 9999)}. Output queue drops: {randint(1000, 9999)}.",
    lambda: f"SNMP TRAP {rand(DEVICES)}: ifInDiscards={randint(5000, 50000)} ifOutDiscards={randint(5000, 50000)} ifInOctets=MAX ifOutOctets=MAX — bandwidth saturation.",
    lambda: f"%QOS-2-SHAPER_DROP: Traffic shaping buffer exhausted on {rand(DEVICES)} {rand(INTERFACES)}. Dropping {randint(20, 60)}% of traffic. CIR: {randint(100, 1000)} Mbps exceeded.",
    lambda: f"%SYS-4-NOBUFFER: {rand(DEVICES)} — no buffers available for packet processing. Input queue {randint(98, 100)}% full. Miss rate: {randint(1000, 9999)}/min.",
    lambda: f"%BGP-4-SLOW: {rand(DEVICES)} BGP update processing delayed {randint(5, 30)}s due to CPU overload from traffic congestion on {rand(INTERFACES)}.",
    lambda: f"%QOS-3-EXCEED: DSCP marking exceeded on {rand(DEVICES)} — {randint(30, 80)}% of traffic re-marked EF→AF. Congestion on {rand(INTERFACES)} at {randf(97, 100)}%.",
    lambda: f"%INTERFACE-3-THROTTLE: {rand(DEVICES)} {rand(INTERFACES)} auto-throttle activated. Inbound rate: {randint(900, 999)} Mbps. Dropping {randf(10, 40)}% of ingress traffic.",
    lambda: f"%SYS-3-BURST: Traffic burst on {rand(DEVICES)} — peak {randint(1100, 2000)} Mbps on {rand(INTERFACES)} (CIR {randint(800, 1000)} Mbps). Buffer overflow.",
    lambda: f"%QOS-2-WRED_DROP: WRED dropping packets on {rand(DEVICES)} {rand(INTERFACES)}. Queue depth: {randint(90, 100)}%. Avg drop prob: {randint(40, 80)}%.",
    lambda: f"%SYS-4-CONGESTION: {rand(DEVICES)} fabric congestion — crossbar utilization {randint(95, 100)}%. Affected interfaces: {rand(INTERFACES)}. HOL blocking active.",
    lambda: f"SNMP {rand(DEVICES)}: ifHCInOctets rate={randint(900, 999)}Mbps threshold=1Gbps QueueDrops={randint(5000, 99999)} — link saturation alert.",
    lambda: f"%QOS-3-POLICE_CONFORM: Non-conforming traffic on {rand(DEVICES)} {rand(INTERFACES)}: {randint(200, 500)} Mbps over contracted {randint(100, 500)} Mbps CIR.",
    lambda: f"%INTERFACE-2-OVERLOAD: {rand(DEVICES)} {rand(INTERFACES)} overloaded: rx_errors={randint(1000,9999)} tx_errors={randint(1000,9999)} drops={randint(10000,99999)}/sec.",
    lambda: f"%SYS-3-BUFFEREXHAUST: {rand(DEVICES)} packet buffer pool exhausted. Free buffers: {randint(0, 5)}%. Dropping {randint(50, 95)}% of transit traffic.",
    lambda: f"%QOS-4-MARKED_DOWN: {randint(20, 80)}% of traffic on {rand(DEVICES)} {rand(INTERFACES)} re-marked due to congestion. Peak utilization: {randf(97, 100)}%.",
    lambda: f"%SCHED-3-STARVE: Low-priority queue starvation on {rand(DEVICES)} {rand(INTERFACES)}. Strict PQ consuming {randint(90, 100)}% of bandwidth.",
    lambda: f"%SYS-2-MEMCONGESTION: {rand(DEVICES)} packet memory congestion. Allocated: {randint(95, 100)}%. Dropping GPON downstream frames for {randint(3, 20)} GPs.",
    lambda: f"%QOS-2-AGGREGATE_EXCEED: Aggregate policing threshold {randint(500, 900)} Mbps exceeded on {rand(DEVICES)}. {randint(10, 50)}% of traffic dropped.",
]


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE 3 — Latency Degradation
# Signature: RTT spikes, micro-bending, fiber attenuation
# OSI Layer: 1/2 (Physical fiber + Data Link timing)
# ═══════════════════════════════════════════════════════════════════════════════

LATENCY_TEMPLATES = [
    lambda: f"%OLT-3-RTT_SPIKE: RTT spike detected on {rand(DEVICES)} — average latency increased from {randint(2, 5)}ms to {randint(200, 800)}ms on {rand(INTERFACES)}.",
    lambda: f"SNMP TRAP {rand(DEVICES)}: rttMonLatestRttOperCompletionTime={randint(300, 1500)} threshold={randint(50, 100)} — latency SLA breach on {rand(INTERFACES)}.",
    lambda: f"%OPTICS-3-MICROBEND: Micro-bending detected on fiber segment {rand(INTERFACES)} of {rand(DEVICES)}. Attenuation increased {randf(1.5, 8.0)} dB. RTT: {randint(250, 900)}ms.",
    lambda: f"%OLT-2-FIBER_ATTENUATION: Optical power loss increased on {rand(DEVICES)} {rand(INTERFACES)}: {randf(8, 18)} dB (normal: {randf(3, 7)} dB). Latency: {randint(300, 1200)}ms.",
    lambda: f"%IP-4-LATENCY: IP SLA probe on {rand(DEVICES)} to {rand(IPS)} — jitter {randint(50, 400)}ms, packet loss {randf(5, 30)}%, RTT {randint(200, 900)}ms. SLA violated.",
    lambda: f"%SYS-3-DELAY: Processing delay spike on {rand(DEVICES)} — forwarding latency {randint(100, 800)}ms on {rand(INTERFACES)}. Cause: fiber dispersion anomaly.",
    lambda: f"%OPTICS-2-DISPERSION: Chromatic dispersion alarm on {rand(DEVICES)} {rand(INTERFACES)}: {randint(800, 2500)} ps/nm exceeds threshold {randint(500, 800)} ps/nm. RTT elevated.",
    lambda: f"%OLT-3-DBA: Dynamic bandwidth allocation delay on {rand(DEVICES)} GPON {rand(INTERFACES)}: T-cont grant cycle {randint(10, 50)}ms (normal <1ms). Latency degraded.",
    lambda: f"%FIBER-3-BEND: Physical fiber bend detected on {rand(DEVICES)} span — optical return loss {randf(30, 45)} dB. Downstream latency: {randint(400, 1500)}ms.",
    lambda: f"SNMP {rand(DEVICES)}: ifInErrors={randint(500, 5000)} jitter={randint(80, 500)}ms RTT={randint(200, 1200)}ms — latency degradation alarm.",
    lambda: f"%OLT-2-TIMING: Timing synchronization drift on {rand(DEVICES)} — phase error {randf(10, 100)} us. GPON ranging error causing {randint(50, 300)}ms latency on {rand(INTERFACES)}.",
    lambda: f"%OPTICS-3-SPLICE: Fiber splice loss anomaly on {rand(DEVICES)} link {rand(INTERFACES)}: {randf(1.0, 5.0)} dB excess loss. RTT increased to {randint(200, 800)}ms.",
    lambda: f"%SYS-4-BUFFER_LATENCY: {rand(DEVICES)} {rand(INTERFACES)} serialization delay {randint(50, 500)}ms — probable fiber micro-bending on upstream segment.",
    lambda: f"%OPTICS-2-PMD: Polarization mode dispersion on {rand(DEVICES)} {rand(INTERFACES)}: {randf(5, 40)} ps√km. BER: 10^-{randint(4, 7)}. Latency: {randint(200, 600)}ms.",
    lambda: f"%IP-3-SLA_FAIL: IP SLA {randint(1,10)} on {rand(DEVICES)} failed: RTT {randint(300, 2000)}ms exceeds threshold {randint(50, 150)}ms. Consecutive failures: {randint(3, 10)}.",
    lambda: f"%OLT-3-RANGING: GPON ranging failure on {rand(DEVICES)} {rand(INTERFACES)} — ONU equalization delay timeout {randint(200, 800)}ms. Fiber distance anomaly suspected.",
    lambda: f"%OPTICS-2-RAMAN: Raman scattering noise elevated on {rand(DEVICES)} fiber {rand(INTERFACES)}: OSNR {randf(8, 15)} dB (threshold 20 dB). RTT degraded {randint(100, 500)}ms.",
    lambda: f"ALARM {rand(DEVICES)}: Fiber temperature coefficient anomaly — expansion causing {randf(0.5, 3.0)} dB loss increase. Latency: {randint(150, 700)}ms on {rand(INTERFACES)}.",
    lambda: f"%SYS-3-QUEUEING: Queuing latency spike on {rand(DEVICES)} — packets spending {randint(100, 600)}ms in output queue of {rand(INTERFACES)}. Fiber loop suspected.",
    lambda: f"%OPTICS-3-MACROBEND: Macro-bend loss on {rand(DEVICES)} optical path {rand(INTERFACES)}: {randf(2.0, 10.0)} dB. RTT to downstream GPs: {randint(300, 900)}ms.",
]


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE 4 — Connection Issue
# Signature: BGP drops, fiber cut, LOS alarms, state changes
# OSI Layer: 1/3 (Physical cut + Network routing)
# ═══════════════════════════════════════════════════════════════════════════════

CONNECTION_TEMPLATES = [
    lambda: f"%BGP-5-ADJCHANGE: neighbor {rand(IPS)} on {rand(DEVICES)} Down — Hold Timer Expired. Session reset after {randint(90, 180)}s.",
    lambda: f"%BGP-3-NOTIFICATION: {rand(DEVICES)} received BGP NOTIFICATION from {rand(IPS)}: error/subcode 4/{randint(0, 8)} — Hold Timer Expired. Connection dropped.",
    lambda: f"%LINEPROTO-5-UPDOWN: Interface {rand(INTERFACES)} on {rand(DEVICES)} changed state to down. Fiber cut suspected — LOS alarm asserted.",
    lambda: f"%OLT-2-LOS: Loss of Signal on {rand(DEVICES)} GPON port {rand(INTERFACES)}. {randint(3, 28)} ONTs offline. Fiber cut at grid reference {randint(10, 99)}+{randint(100, 999)}.",
    lambda: f"%OSPF-5-ADJCHG: Process {randint(1,5)}: Neighbor {rand(IPS)} on {rand(INTERFACES)} of {rand(DEVICES)} from FULL to DOWN — Dead interval expired.",
    lambda: f"%LINK-3-UPDOWN: Interface {rand(INTERFACES)} on {rand(DEVICES)} changed state to down. Physical fiber disconnection detected.",
    lambda: f"%BGP-5-ADJCHANGE: {rand(DEVICES)} — neighbor {rand(IPS)} Down. Notification: cease/subcode {randint(1,8)}. Route withdrawal in progress.",
    lambda: f"%OLT-1-FIBER_CUT: Fiber cut detected on {rand(DEVICES)} — OTDR fault location {randf(0.5, 20.0)} km from OLT. {randint(5, 30)} GPs affected. LOS on {rand(INTERFACES)}.",
    lambda: f"%LINEPROTO-5-UPDOWN: {rand(DEVICES)} {rand(INTERFACES)} line protocol down — loss of carrier. Upstream fiber connectivity lost.",
    lambda: f"%BGP-4-MAXPREFIX: {rand(DEVICES)} neighbor {rand(IPS)} maximum prefix count {randint(100, 1000)} exceeded — BGP session terminated.",
    lambda: f"%OSPF-5-ADJCHG: {rand(DEVICES)} — OSPF neighbor {rand(IPS)} down on {rand(INTERFACES)}. Interface cost changed. Reconvergence started.",
    lambda: f"%OLT-2-ONU_LOST: {rand(DEVICES)} lost connectivity to {randint(3, 20)} ONUs on {rand(INTERFACES)}. LOS alarm. Probable dig-up of GPON feeder cable.",
    lambda: f"SNMP TRAP {rand(DEVICES)}: linkDown ifIndex={randint(1, 48)} ifDescr={rand(INTERFACES)} — interface operationally down. Fiber state change.",
    lambda: f"%BGP-5-ADJCHANGE: {rand(DEVICES)} — neighbor {rand(IPS)} Down. Error: Connection reset by peer. TCP session terminated on port 179.",
    lambda: f"%OLT-3-LOF: Loss of Frame on {rand(DEVICES)} {rand(INTERFACES)} — {randint(10, 50)} consecutive frames lost. Fiber break probable at {randf(1.0, 15.0)} km.",
    lambda: f"%LINEPROTO-5-UPDOWN: {rand(DEVICES)} {rand(INTERFACES)} state down — No keep-alives received for {randint(10, 40)}s. BGP peer unreachable.",
    lambda: f"%OLT-1-ROGUE_ONU: Rogue ONU detected on {rand(DEVICES)} {rand(INTERFACES)} — laser on during off-window causing LOS for {randint(2, 20)} legitimate ONUs.",
    lambda: f"%BGP-3-HOLD_TIMER: {rand(DEVICES)} BGP hold timer expired for neighbor {rand(IPS)}. Last message received {randint(91, 300)}s ago. Connection terminated.",
    lambda: f"%FIBER-1-BREAK: Physical fiber break on {rand(DEVICES)} link {rand(INTERFACES)}. OTDR reading: {randf(0.2, 25.0)} km. {randint(5, 99)} GPs without connectivity.",
    lambda: f"%OLT-2-DOWNSTREAM: {rand(DEVICES)} GPON downstream signal lost on {rand(INTERFACES)}. Optical fiber state change — probable third-party damage.",
]


# ═══════════════════════════════════════════════════════════════════════════════
# FAULT TYPE 5 — Legacy Device Bottleneck
# Signature: CPU/Memory at 99% but throughput near-zero (contradiction)
# OSI Layer: 2 (Data Link — MAC table, switching plane exhaustion)
# ═══════════════════════════════════════════════════════════════════════════════

LEGACY_TEMPLATES = [
    lambda: f"%SYS-3-CPUHOG: {rand(DEVICES)} CPU at {randint(96, 99)}% for {randint(60, 300)}s. Throughput: {randint(1, 15)} Mbps (capacity: {randint(100, 1000)} Mbps). Legacy device bottleneck.",
    lambda: f"SNMP {rand(DEVICES)}: cpmCPUTotal5min={randint(96, 99)} hrStorageUsed={randint(96, 99)}% ifSpeed={randint(100, 1000)}Mbps ifOctets={randint(100, 500)}Kbps — resource exhaustion.",
    lambda: f"%SYS-3-PROC_HOG: {rand(DEVICES)} process 'routing' consuming {randint(85, 95)}% CPU. Available memory: {randint(1, 8)} MB. Traffic throughput: {randint(2, 20)} Mbps.",
    lambda: f"%MEMORY-3-LOMEM: {rand(DEVICES)} free memory critically low: {randint(500, 2048)} KB. CPU {randint(94, 99)}%. Device unable to process traffic normally. Throughput: {randint(1, 10)} Mbps.",
    lambda: f"%SYS-4-WATCHDOG: {rand(DEVICES)} watchdog timer near-expire. CPU {randint(95, 99)}%, memory {randint(93, 99)}%. Packet forwarding severely degraded. Legacy hardware limit.",
    lambda: f"%CAM-3-TABLE_FULL: {rand(DEVICES)} MAC address table full — {randint(4000, 8000)} entries. Flooding all frames. CPU {randint(88, 99)}%. Effective throughput: {randint(2, 15)} Mbps.",
    lambda: f"%SYS-3-CPUUTIL: {rand(DEVICES)} sustained CPU utilization {randint(95, 99)}% for {randint(5, 30)} minutes. Legacy {randint(100, 1000)} Mbps device processing only {randint(5, 30)} Mbps.",
    lambda: f"%MEMORY-2-PROC_MEM: {rand(DEVICES)} process memory {randint(94, 99)}% allocated. Swap active. Forwarding table lookups delayed {randint(100, 800)}ms. Throughput: {randint(3, 20)} Mbps.",
    lambda: f"SNMP {rand(DEVICES)}: ssCpuUser={randint(94, 99)} ssCpuSystem={randint(1, 5)} memFree={randint(500, 4000)}KB ifOutOctets=NEAR_ZERO — legacy device resource exhaustion.",
    lambda: f"%SYS-3-SCHED: {rand(DEVICES)} scheduler overloaded — {randint(100, 500)} processes waiting. CPU {randint(92, 99)}%. {rand(INTERFACES)} effective bandwidth: {randint(1, 25)} Mbps.",
    lambda: f"%SYS-2-HIGHCPU: {rand(DEVICES)} HIGH CPU detected: {randint(93, 99)}% over {randint(60, 900)}s. Interrupts/sec: {randint(50000, 150000)}. Data plane throughput collapsed to {randint(2, 20)} Mbps.",
    lambda: f"%ARP-3-ARPFLOOD: {rand(DEVICES)} ARP table flooding — {randint(10000, 50000)} entries. CPU {randint(90, 99)}% processing ARP storms. Legacy device cannot handle scale.",
    lambda: f"%SYS-4-MALLOC_FAIL: {rand(DEVICES)} malloc() failed — memory {randint(95, 99)}% consumed. Packet buffer allocation impossible. Forwarding plane offline. CPU {randint(88, 99)}%.",
    lambda: f"%LEGACY-3-PERF: {rand(DEVICES)} — device firmware {randint(5, 15)} years old. CPU {randint(91, 99)}%, RAM {randint(90, 99)}% at {randint(5, 50)} concurrent sessions. Throughput: {randint(3, 25)} Mbps.",
    lambda: f"%SYS-3-INTERRUPT: {rand(DEVICES)} interrupt rate {randint(100000, 500000)}/sec saturating CPU ({randint(94, 99)}%). Forwarding ASIC overwhelmed. Throughput: {randint(5, 30)} Mbps.",
    lambda: f"%OSPF-3-FLOOD: {rand(DEVICES)} OSPF LSA flooding consuming {randint(60, 90)}% CPU. Total CPU: {randint(90, 99)}%. Device too old for current topology. Throughput: {randint(2, 15)} Mbps.",
    lambda: f"SNMP {rand(DEVICES)}: avgBusy5={randint(93, 99)} freeMemory={randint(300, 2000)}KB ifHighSpeed={randint(100, 1000)} sentOctets={randint(10, 200)}K — legacy bottleneck.",
    lambda: f"%SYS-2-MEM_CRITICAL: {rand(DEVICES)} memory utilization {randint(95, 99)}%: IOS processes consuming {randint(300, 500)} MB. Forwarding table truncated. Throughput: {randint(1, 20)} Mbps.",
    lambda: f"%CAM-2-OVERFLOW: {rand(DEVICES)} TCAM table {randint(95, 100)}% full — {randint(1000, 5000)} ACL entries. CPU {randint(88, 99)}% processing software switching. Hardware limit reached.",
    lambda: f"%SYS-3-PROCMEM: {rand(DEVICES)} — total system memory: {randint(128, 512)} MB (legacy). Used: {randint(94, 99)}%. CPU {randint(90, 99)}%. Unable to sustain {randint(100, 1000)} Mbps.",
]


# ── TEMPLATE REGISTRY ────────────────────────────────────────────────────────

ALL_TEMPLATES = {
    "Voltage Issue":            VOLTAGE_TEMPLATES,
    "Hardware Defect":          HARDWARE_TEMPLATES,
    "Traffic Congestion":       CONGESTION_TEMPLATES,
    "Latency Degradation":      LATENCY_TEMPLATES,
    "Connection Issue":         CONNECTION_TEMPLATES,
    "Legacy Device Bottleneck": LEGACY_TEMPLATES,
}


def _apply_template(template_fn):
    """Call a template lambda and strip extra whitespace."""
    return " ".join(template_fn().split())


def generate_sample(fault_type, template_pool):
    """
    Generate one labelled sample by calling a random template
    and applying minor random perturbations.
    """
    fn = random.choice(template_pool)
    message = _apply_template(fn)

    # Occasionally prepend a timestamp to add variety
    if random.random() < 0.3:
        ts = f"{randint(1, 28)}/{randint(1, 12)}/{randint(2022, 2025)} {randint(0,23):02d}:{randint(0,59):02d}:{randint(0,59):02d}"
        message = f"{ts}: {message}"

    # Occasionally append a sequence number (common in real syslogs)
    if random.random() < 0.2:
        message = f"{message} (seq#{randint(100000, 999999)})"

    return {
        "message":    message,
        "label":      LABEL_MAP[fault_type],
        "fault_type": fault_type,
    }


def generate_dataset(samples_per_class=600, output_path="data/syslog_training_data.csv"):
    """
    Generate the full training dataset.

    Args:
        samples_per_class: Number of samples per fault type (default 600)
        output_path:       Where to save the CSV

    Returns:
        list of dicts, one per sample
    """
    print(f"Generating {samples_per_class} samples × {len(FAULT_TYPES)} classes "
          f"= {samples_per_class * len(FAULT_TYPES)} total samples...")

    all_samples = []

    for fault_type, template_pool in ALL_TEMPLATES.items():
        class_samples = []
        per_template   = samples_per_class // len(template_pool)
        remainder      = samples_per_class % len(template_pool)

        # Distribute evenly across templates so all are represented
        for i, fn in enumerate(template_pool):
            count = per_template + (1 if i < remainder else 0)
            for _ in range(count):
                # Use this specific template fn but randomise values
                msg = _apply_template(fn)
                if random.random() < 0.3:
                    ts = (f"{randint(1, 28)}/{randint(1, 12)}/{randint(2022, 2025)} "
                          f"{randint(0,23):02d}:{randint(0,59):02d}:{randint(0,59):02d}")
                    msg = f"{ts}: {msg}"
                if random.random() < 0.2:
                    msg = f"{msg} (seq#{randint(100000, 999999)})"

                class_samples.append({
                    "message":    msg,
                    "label":      LABEL_MAP[fault_type],
                    "fault_type": fault_type,
                })

        all_samples.extend(class_samples)
        print(f"  ✓ {fault_type:<28} {len(class_samples)} samples")

    # Shuffle so all classes are intermixed
    random.shuffle(all_samples)

    # Save to CSV
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
    fieldnames = ["message", "label", "fault_type"]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_samples)

    print(f"\n✓ Saved {len(all_samples)} samples to {output_path}")
    return all_samples


# ── Label map export (for train_distilbert.py) ───────────────────────────────

def save_label_map(output_path="models/distilbert_finetuned/label_map.json"):
    """Save label index ↔ name mapping for inference."""
    import json
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    mapping = {
        "label2id": LABEL_MAP,
        "id2label": {str(v): k for k, v in LABEL_MAP.items()},
        "fault_types": FAULT_TYPES,
        "num_labels": len(FAULT_TYPES),
    }
    with open(output_path, "w") as f:
        json.dump(mapping, f, indent=2)
    print(f"✓ Label map saved to {output_path}")
    return mapping


# ── Standalone execution ─────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")

    print("\n" + "=" * 60)
    print("  NetFaultAI — Syslog Training Data Generator")
    print("=" * 60 + "\n")

    samples = generate_dataset(
        samples_per_class=600,
        output_path="data/syslog_training_data.csv"
    )

    save_label_map("models/distilbert_finetuned/label_map.json")

    # Quick validation
    print("\nValidation:")
    from collections import Counter
    counts = Counter(s["fault_type"] for s in samples)
    for ft, n in sorted(counts.items()):
        print(f"  {ft:<28} {n}")

    print(f"\nTotal: {len(samples)} samples")
    print("Ready for training with train_distilbert.py")