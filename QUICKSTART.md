# NetFaultAI — Quick Start Guide

Get NetFaultAI running in 5 minutes! 🚀

---

## 📦 Recommended Repository Name

```
netfaultai-bharatnet
```

> Clean, descriptive, and searchable. Tells GitHub visitors exactly what it does.

---

## 🔧 Step 0: Push to GitHub (New Repo)

### 0.1 Create Repo on GitHub

Go to [https://github.com/new](https://github.com/new) and create a repo named `netfaultai-bharatnet` (do NOT initialise with README).

### 0.2 Initialise and Push

Run these commands from inside the `NetFaultAI/` project folder:

```bash
# Initialise git in your project folder
git init

# Stage all project files
git add .

# First commit
git commit -m "Initial commit: NetFaultAI — AI-powered BharatNet fault isolation"

# Set branch to main
git branch -M main

# Connect to your GitHub repo (replace YOUR_USERNAME)
git remote add origin https://github.com/YOUR_USERNAME/netfaultai-bharatnet.git

# Push to GitHub
git push -u origin main
```

### 0.3 Day-to-Day Git Commands

```bash
# Check what files have changed
git status

# Stage a specific file
git add engines/nlp_engine.py

# Stage everything
git add .

# Commit with a message
git commit -m "Fix: improved NLP regex fallback accuracy"

# Push changes
git push

# Pull latest changes (e.g. from another machine)
git pull

# See commit history
git log --oneline
```

### 0.4 Working with Branches

```bash
# Create and switch to a new branch (e.g. for a new feature)
git checkout -b feature/mininet-integration

# Switch back to main
git checkout main

# Merge your feature branch into main
git merge feature/mininet-integration

# Push a branch to GitHub
git push origin feature/mininet-integration

# Delete a branch locally after merging
git branch -d feature/mininet-integration
```

### 0.5 Useful Recovery Commands

```bash
# Undo last commit but keep your changes
git reset --soft HEAD~1

# Discard unstaged changes to a file
git checkout -- engines/nlp_engine.py

# See what changed in a file
git diff engines/nlp_engine.py

# Tag a release
git tag -a v1.0.0 -m "TANFINET Hackathon 2025 submission"
git push origin v1.0.0
```

---

## Step 1: Install Dependencies (2 minutes)

```bash
cd NetFaultAI
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

**Expected output:**
```
Successfully installed streamlit-1.32.0 networkx-3.2 pandas-2.2.0...
```

---

## Step 2: Verify Installation (30 seconds)

```bash
python tests/test_all.py
```

**Expected output:**
```
Results: 13/13 tests passed
✓ ALL TESTS PASSED
System Status: READY FOR PRODUCTION
```

---

## Step 3: Launch Dashboard (10 seconds)

```bash
streamlit run main.py
```

**Expected output:**
```
You can now view your Streamlit app in your browser.
Local URL: http://localhost:8501
```

Browser opens automatically at `http://localhost:8501`

---

## Step 4: Test Your First Fault (1 minute)

The system detects **6 fault types** across 106 real BharatNet nodes (Puducherry Phase-I BSNL topology).

### 4.1 Navigate to AI Analysis
Click **"🧠 AI Analysis"** in the sidebar

### 4.2 Inject a Fault
1. Select **"Voltage Issue"** from dropdown
2. Click **"🔥 Inject Fault"** button

### 4.3 View Results
You should see:
- ✅ NLP Detection: "Voltage Issue" (96% confidence)
- ✅ Fault Node: BHQ-KARAIKAL
- ✅ OSI Layer: 1 (Physical)
- ✅ Blast Radius: 28 villages affected
- ✅ Geographical Impact: 14 km radius, 227 km²

### 4.4 Check the Map
1. Click **"🖥 NOC Operations"** in sidebar
2. See:
   - Red circle on GIS map over affected area
   - OSI Layer 1 flashing red
   - Auto-generated field dispatch ticket with GPS coordinates

---

## Step 5: Try Other Scenarios (2 minutes)

Go back to AI Analysis and try:

| Fault Type | Node | OSI Layer | Ticket Type |
|------------|------|-----------|-------------|
| **Voltage Issue** | BHQ-KARAIKAL | L1 Physical | Field dispatch |
| **Hardware Defect** | BHQ-ARIANKUPPAM | L1 Physical | Field dispatch |
| **Traffic Congestion** | BHQ-VILLIANUR-1 | L3 Network | NOC L2 remote |
| **Latency Degradation** | Fiber micro-bending | L1 Physical | Field dispatch |
| **Connection Issue** | DHQ-PONDICHERRY | L1+L3 | Field dispatch |
| **Legacy Bottleneck** | DHQ-KARAIKAL | L2 Data Link | NOC L2 remote |

Each scenario shows different OSI layers, ticket routing, geographical impact patterns, and remediation priorities.

---

## Step 6: Explore All 6 Dashboards

| Page | What to Check |
|------|--------------|
| **AI Analysis** | NetworkX topology graph, NLP + Anomaly detection scores |
| **NOC Operations** | Folium GIS multi-polygon fault map, OSI stack, tickets |
| **Complaint Portal** | Customer lookup filtered by blast radius |
| **Live Feed** | Real-time SNMP telemetry stream + threat ticker |
| **Executive SLA** | ₹ penalty calculator (live ticking), MTTR metrics |
| **Field Engineer** | Mobile-optimised GPS dispatch, D-Link digital twin LEDs |

---

## Optional: Train AI Model (20 minutes)

The system works with regex fallback (90%+ accuracy), but you can train the full BERT model:

```bash
# Step 1: Generate training data (3,600 labeled syslog samples)
python training/generate_syslog_data.py
# Output: data/syslog_training_data.csv

# Step 2: Fine-tune distilBERT (67M parameters, 6-class classifier)
python training/train_distilbert.py
# Time: 15-20 minutes on RTX 3050
# Output: models/distilbert_finetuned/
```

After training, restart the dashboard — it will automatically use the trained model (92%+ accuracy).

---

## Troubleshooting

### Issue: "Module not found" errors
```bash
pip install -r requirements.txt --upgrade
```

### Issue: GIS map not showing
```bash
pip install folium>=0.15.0
```

### Issue: Dashboard won't start
```bash
python --version  # Must be 3.10+
```

### Issue: Tests fail
```bash
# If topology errors:
python graph/topology_builder.py  # Should build 104-node graph

# If NLP errors:
python engines/nlp_engine.py  # Should fall back to regex

# If data errors:
ls data/network_hierarchy.json  # Should exist
```

### Issue: Git push rejected
```bash
# If remote has changes you don't have locally:
git pull --rebase origin main
git push
```

---

## Key Commands Reference

```bash
# Launch dashboard
streamlit run main.py

# Run all tests (13/13 should pass)
python tests/test_all.py
python tests/test_all.py --test nlp
python tests/test_all.py --test performance  # Should show <2ms

# Generate training data
python training/generate_syslog_data.py

# Train model
python training/train_distilbert.py

# Test individual engines
python engines/nlp_engine.py
python engines/blast_radius.py
python graph/topology_builder.py

# Git essentials
git add . && git commit -m "message" && git push
git status
git log --oneline
```

---

## System Requirements

**Minimum:**
- Python 3.10+
- 8 GB RAM
- 2 GB disk space

**Recommended:**
- Python 3.10+
- 16 GB RAM
- NVIDIA GPU — RTX 3050 6 GB or better (for distilBERT training)
- SSD storage

**Tested on:** Intel i5-12450H, 16 GB RAM, RTX 3050 6 GB

---

## Customise for Your Network

1. Replace `data/network_hierarchy.json` with your network topology
2. Update `graph/topology_builder.py` for your node hierarchy
3. Retrain models on your own syslog samples
4. Designed to scale to **10,000+ nodes** (All India BharatNet)

---

## What's Next?

- Read `README.md` for full architecture and AI pipeline documentation
- Read `PHASE*_COMPLETE.md` for detailed phase summaries
- Read `HARDWARE_CONFIG.md` for GPU/performance optimisation
- Check `mininet_digital_twin/` to run live kernel-level fault injection
- Open GitHub issues at `https://github.com/YOUR_USERNAME/netfaultai-bharatnet/issues`

---

**You're all set!** 🎉

NetFaultAI is now running. Explore the dashboards, inject faults, and test the full AI pipeline — from syslog → NLP → blast radius → GIS map → auto-ticket in under 60 seconds.