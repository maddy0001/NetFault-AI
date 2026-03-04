"""
data/customer_db.py

Customer Database — TANFINET BharatNet Puducherry Phase-I
==========================================================
Maps BSNL subscribers to network topology nodes (GP → BHQ → DHQ → SHQ).
The gp_node field is the golden link between customer records and graph nodes.

USAGE:
    from data.customer_db import CustomerDatabase

    db = CustomerDatabase("data/customers.csv")

    # Lookup by mobile (helpdesk call)
    customer = db.lookup_by_mobile("9876543210")
    print(customer['name'], customer['gp_node'])  # Ramesh Kumar | GP-Ambagarathur

    # All customers affected by a fault
    affected = db.get_customers_in_blast_radius(["GP-Ambagarathur", "GP-Edatheru"])
    print(f"{len(affected)} customers impacted")

    # Generate synthetic data for demo
    from data.customer_db import generate_customers_csv
    generate_customers_csv("data/customers.csv")
"""

import csv
import os
import random
import json
from pathlib import Path


# ── Tamil / Puducherry name pools for realistic synthetic data ───────────────

FIRST_NAMES = [
    "Ramesh", "Suresh", "Rajesh", "Ganesh", "Mahesh", "Dinesh", "Naresh",
    "Priya", "Kavitha", "Meena", "Deepa", "Lakshmi", "Padma", "Saranya",
    "Arjun", "Vijay", "Kumar", "Rajan", "Selvam", "Murugan", "Shankar",
    "Anitha", "Radha", "Geetha", "Usha", "Vimala", "Sumathi", "Kalpana",
    "Balamurugan", "Senthil", "Karthik", "Arun", "Praveen", "Sathish",
    "Nithya", "Sangeetha", "Divya", "Revathi", "Malathi", "Chitra",
    "Venkatesan", "Palanisamy", "Subramanian", "Krishnamurthy", "Thiruvenkatam",
    "Gnanasekaran", "Durai", "Pandi", "Ravi", "Siva",
]

LAST_NAMES = [
    "Kumar", "Murugan", "Rajan", "Selvan", "Pillai", "Nair", "Iyer",
    "Nadar", "Gounder", "Chettiar", "Iyengar", "Krishnan", "Sundaram",
    "Venkataraman", "Ramasamy", "Annamalai", "Natarajan", "Muthusamy",
    "Periyasamy", "Duraisamy", "Marimuthu", "Arumugam", "Palanivel",
    "Thangavel", "Baskaran", "Loganathan", "Soundararajan", "Manickam",
]

STREET_TYPES = [
    "Street", "Road", "Nagar", "Colony", "Layout", "Cross Street",
    "Main Road", "South Street", "North Street", "East Street", "West Street",
]

STREET_NAMES = [
    "Gandhi", "Nehru", "Kamaraj", "Periyar", "Ambedkar", "Bharathidasan",
    "Thiruvalluvar", "Rajaji", "Subhash", "Anna", "MGR", "Indira",
    "Bharathi", "Vivekananda", "Mahatma",
]

PLANS = [
    "FTTH 50Mbps",
    "FTTH 100Mbps",
    "FTTH 200Mbps",
    "FTTH 500Mbps",
]

PLAN_WEIGHTS = [0.25, 0.45, 0.20, 0.10]


# ── GP → BHQ → DHQ mapping (matches topology_builder) ───────────────────────

BHQ_TO_DHQ = {
    "BHQ-KARAIKAL":    "DHQ-KARAIKAL",
    "BHQ-ARIANKUPPAM": "DHQ-PONDICHERRY",
    "BHQ-VILLIANUR-1": "DHQ-PONDICHERRY",
    "BHQ-VILLIANUR-2": "DHQ-PONDICHERRY",
}

# All GPs by BHQ — from real puducherry_gp_data.csv
GP_BY_BHQ = {
    "BHQ-KARAIKAL": [
        "Ambagarathur", "Edatheru", "KARAIKAL BLOCK OFFICE", "Karukkankudy",
        "Keezhaiyur", "Keezhamanai", "Kottucherry(East)", "Kottucherry(West)",
        "Kurumbagaram", "Melakasakudy", "Nadungadu", "Nallambal",
        "Neravy(East)", "Neravy(West)", "Pettai", "Ponbethy", "Poovam",
        "Sellur", "Sethur", "Surakkudy", "T.R. Pattinam(North)",
        "T.R. Pattinam(South)", "Thirunallar(North)", "Thirunallar(South)",
        "Thiruvettakudy", "Vanjoor", "Varichikudy", "Vizhidiyur",
    ],
    "BHQ-ARIANKUPPAM": [
        "ARIYANKUPPAM BLOCK OFFICE", "Abishegapakkam", "Andiyarpalayam",
        "Ariankuppam(East)", "Ariankuppam(West)", "Bahour(East)", "Bahour(West)",
        "Embalam", "Eripakkam", "Kakkayanthope", "Karayamputhur",
        "Kariamanickam", "Karikalampakkam", "Kirumampakkam", "Korkadu",
        "Krishnavaram", "Kudiyeruppupalayam", "Kuruvinatham",
        "Maducarai East", "Maducarai West", "Manavely", "Manapet",
        "Nallavadu", "Nettapakkam", "Pandasolanallur", "Pannithittu",
        "Parikalpattu", "Pillayarkuppam", "Poornankuppam", "Pudukuppam",
        "Seliamedu", "Sembiampalayam", "Sooramangalam", "Soriankuppam",
        "Thavalakuppam", "Thimmanaickanpalay", "Manamedu",
    ],
    "BHQ-VILLIANUR-1": [
        "Ariyur", "Chettipet", "Kalitheerthalkuppam", "Kanuvapet",
        "Katterikuppam", "Kodathur", "Koodapakkam", "Koonichampet",
        "Kottaimedu", "Kurumbapet", "Madagadipet", "Mangalam",
        "Mannadipet", "Odiampet", "Porayur Agaram", "Sandhaipudukuppam",
        "Santhamangalam",
    ],
    "BHQ-VILLIANUR-2": [
        "Manavely", "Pillayarkuppam", "Sanyasikuppam", "Sedurapet",
        "Sellipet", "Sivarandagam", "Sorapet", "Sulthanpet", "Suthukeni",
        "Thirubuvanai", "Thirukanur", "Thiruvandarkoil", "Thondamanatham",
        "Uruvayar", "VILLIANUR BLOCK OFFICE", "Vadhanur", "Villianur",
    ],
}


def _gp_node_name(gp_name: str) -> str:
    """Convert raw GP name → topology node name (GP-Name_With_Underscores)."""
    return "GP-" + gp_name.replace(" ", "_")


def _random_mobile() -> str:
    """Generate a realistic Indian mobile number (starts with 6-9)."""
    prefix = random.choice(["6", "7", "8", "9"])
    return prefix + "".join([str(random.randint(0, 9)) for _ in range(9)])


def _random_mac() -> str:
    """Generate a random ONT MAC address."""
    return ":".join(
        [f"{random.randint(0, 255):02X}" for _ in range(6)]
    )


def _random_ip(bhq: str) -> str:
    """
    Generate a plausible management IP.
    BHQ-KARAIKAL    → 10.10.x.x
    BHQ-ARIANKUPPAM → 10.20.x.x
    BHQ-VILLIANUR-1 → 10.30.x.x
    BHQ-VILLIANUR-2 → 10.31.x.x
    """
    subnets = {
        "BHQ-KARAIKAL":    "10.10",
        "BHQ-ARIANKUPPAM": "10.20",
        "BHQ-VILLIANUR-1": "10.30",
        "BHQ-VILLIANUR-2": "10.31",
    }
    subnet = subnets.get(bhq, "10.99")
    return f"{subnet}.{random.randint(1,254)}.{random.randint(2,254)}"


def _random_account(idx: int) -> str:
    return f"BSNL-PY-{idx:05d}"


def generate_customers_csv(output_path: str = "data/customers.csv",
                           n_per_gp: int = 2) -> str:
    """
    Generate synthetic but realistic customer records.
    2 customers per GP × 99 GPs = ~200 customers.
    Each customer is mapped to a real GP node in the topology.

    Args:
        output_path: Where to write the CSV
        n_per_gp:    Number of customers per village (default 2)

    Returns:
        Path to written file.
    """
    rows = []
    idx  = 1

    for bhq, gp_names in GP_BY_BHQ.items():
        dhq = BHQ_TO_DHQ.get(bhq, "DHQ-PONDICHERRY")

        for gp_name in gp_names:
            gp_node = _gp_node_name(gp_name)

            for _ in range(n_per_gp):
                first = random.choice(FIRST_NAMES)
                last  = random.choice(LAST_NAMES)
                name  = f"{first} {last}"

                street_no   = random.randint(1, 120)
                street_name = random.choice(STREET_NAMES)
                street_type = random.choice(STREET_TYPES)
                address     = f"{street_no}, {street_name} {street_type}, {gp_name}"

                plan = random.choices(PLANS, weights=PLAN_WEIGHTS)[0]

                rows.append({
                    "customer_id":       _random_account(idx),
                    "name":              name,
                    "mobile":            _random_mobile(),
                    "address":           address,
                    "plan":              plan,
                    "ont_mac_address":   _random_mac(),
                    "ip_address":        _random_ip(bhq),
                    "gp_node":           gp_node,
                    "bhq_node":          bhq,
                    "dhq_node":          dhq,
                    "shq_node":          "SHQ-PUDUCHERRY",
                    "active":            random.choices([True, False], weights=[0.95, 0.05])[0],
                    "complaint_count":   random.randint(0, 5),
                    "last_complaint":    "",
                })
                idx += 1

    # Write CSV
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
    fieldnames = list(rows[0].keys())
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"✓ Generated {len(rows)} customer records → {output_path}")
    return output_path


# ════════════════════════════════════════════════════════════════════════════════
# CustomerDatabase
# ════════════════════════════════════════════════════════════════════════════════

class CustomerDatabase:
    """
    In-memory customer database loaded from CSV.
    Supports lookup by mobile, account ID, IP address, and GP node.

    Args:
        csv_path: Path to customers.csv. Auto-generated if not found.
    """

    def __init__(self, csv_path: str = "data/customers.csv"):
        self.csv_path = csv_path
        self._records: list  = []
        self._by_mobile: dict = {}
        self._by_account: dict = {}
        self._by_ip: dict      = {}
        self._by_gp: dict      = {}    # gp_node → list of customers

        self._load()

    def _load(self):
        """Load CSV; auto-generate if missing."""
        path = Path(self.csv_path)

        if not path.exists():
            print(f"[CustomerDB] {self.csv_path} not found — generating synthetic data…")
            generate_customers_csv(self.csv_path)

        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Normalize types
                row["active"]           = row["active"].lower() in ("true", "1", "yes")
                row["complaint_count"]  = int(row.get("complaint_count", 0))
                self._records.append(row)

                # Build indices
                mob = row.get("mobile", "").strip()
                if mob:
                    self._by_mobile[mob] = row

                acc = row.get("customer_id", "").strip()
                if acc:
                    self._by_account[acc] = row

                ip = row.get("ip_address", "").strip()
                if ip:
                    self._by_ip[ip] = row

                gp = row.get("gp_node", "").strip()
                if gp:
                    self._by_gp.setdefault(gp, []).append(row)

        print(f"[CustomerDB] Loaded {len(self._records)} customers from {self.csv_path}")

    # ── Lookup methods ─────────────────────────────────────────────────────────

    def lookup_by_mobile(self, mobile: str) -> dict | None:
        """
        Look up customer by mobile number.
        Strips spaces/dashes, tries exact + 10-digit suffix match.
        """
        mobile_clean = mobile.strip().replace(" ", "").replace("-", "")
        # Try exact
        if mobile_clean in self._by_mobile:
            return self._by_mobile[mobile_clean]
        # Try last 10 digits
        for key in self._by_mobile:
            if key.endswith(mobile_clean[-10:]):
                return self._by_mobile[key]
        return None

    def lookup_by_account(self, account_id: str) -> dict | None:
        """Look up customer by BSNL account ID (e.g. BSNL-PY-00123)."""
        account_clean = account_id.strip().upper()
        return self._by_account.get(account_clean)

    def lookup_by_ip(self, ip_address: str) -> dict | None:
        """Look up customer by ONT IP address."""
        return self._by_ip.get(ip_address.strip())

    def search(self, query: str) -> dict | None:
        """
        Smart search: tries mobile, account ID, IP, and partial name match.
        Returns first match or None.
        """
        q = query.strip()

        # Mobile (all digits, 10 chars)
        if q.replace(" ", "").replace("-", "").isdigit():
            result = self.lookup_by_mobile(q)
            if result:
                return result

        # Account ID
        if q.upper().startswith("BSNL") or q.upper().startswith("PY"):
            result = self.lookup_by_account(q)
            if result:
                return result

        # IP address
        if "." in q and q.replace(".", "").isdigit():
            result = self.lookup_by_ip(q)
            if result:
                return result

        # Partial name match (case-insensitive)
        q_lower = q.lower()
        for rec in self._records:
            if q_lower in rec.get("name", "").lower():
                return rec

        return None

    # ── GP / Network lookups ──────────────────────────────────────────────────

    def get_customers_at_gp(self, gp_node: str) -> list:
        """Get all customers served by a specific GP node."""
        return self._by_gp.get(gp_node, [])

    def get_customers_in_blast_radius(self, affected_gps: list) -> list:
        """
        Return all customers affected by a fault.
        affected_gps: list of GP node names from blast_radius report.
        """
        affected = []
        seen = set()
        for gp in affected_gps:
            for customer in self._by_gp.get(gp, []):
                cid = customer.get("customer_id")
                if cid not in seen:
                    seen.add(cid)
                    affected.append(customer)
        return affected

    def get_customers_upstream_of(self, bhq_node: str) -> list:
        """Get all customers whose BHQ is the given node."""
        return [r for r in self._records if r.get("bhq_node") == bhq_node]

    # ── Stats ──────────────────────────────────────────────────────────────────

    def total_customers(self) -> int:
        return len(self._records)

    def active_customers(self) -> int:
        return sum(1 for r in self._records if r.get("active"))

    def get_summary(self) -> dict:
        by_bhq = {}
        by_plan = {}
        for r in self._records:
            bhq = r.get("bhq_node", "Unknown")
            plan = r.get("plan", "Unknown")
            by_bhq[bhq]   = by_bhq.get(bhq, 0) + 1
            by_plan[plan] = by_plan.get(plan, 0) + 1

        return {
            "total":          self.total_customers(),
            "active":         self.active_customers(),
            "by_bhq":         by_bhq,
            "by_plan":        by_plan,
            "gps_with_subs":  len(self._by_gp),
        }

    def reload(self):
        """Reload from CSV (e.g. after adding new customers)."""
        self._records     = []
        self._by_mobile   = {}
        self._by_account  = {}
        self._by_ip       = {}
        self._by_gp       = {}
        self._load()


# ── Standalone test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "="*60)
    print("  CustomerDatabase — Test")
    print("="*60 + "\n")

    # Generate fresh data
    generate_customers_csv("data/customers.csv", n_per_gp=2)

    # Load it
    db = CustomerDatabase("data/customers.csv")
    summary = db.get_summary()

    print(f"\nSummary:")
    print(f"  Total customers: {summary['total']}")
    print(f"  Active:          {summary['active']}")
    print(f"  GPs covered:     {summary['gps_with_subs']}")
    print(f"\n  By BHQ:")
    for bhq, cnt in summary['by_bhq'].items():
        print(f"    {bhq:<22} {cnt} subscribers")
    print(f"\n  By Plan:")
    for plan, cnt in sorted(summary['by_plan'].items()):
        print(f"    {plan:<20} {cnt}")

    # Test lookups
    print("\n--- Lookup Tests ---")
    all_mobiles = [r["mobile"] for r in db._records]
    test_mobile = all_mobiles[0]
    c = db.lookup_by_mobile(test_mobile)
    if c:
        print(f"Mobile lookup: {test_mobile} → {c['name']} | {c['gp_node']} | {c['plan']}")

    test_acc = db._records[5]["customer_id"]
    c2 = db.lookup_by_account(test_acc)
    if c2:
        print(f"Account lookup: {test_acc} → {c2['name']} | {c2['bhq_node']}")

    # Blast radius test
    affected_gps = ["GP-Ambagarathur", "GP-Edatheru", "GP-Pettai"]
    impacted = db.get_customers_in_blast_radius(affected_gps)
    print(f"\nBlast radius test: {len(affected_gps)} GPs → {len(impacted)} customers impacted")
    for c in impacted[:3]:
        print(f"  {c['customer_id']} | {c['name']} | {c['gp_node']} | {c['plan']}")

    print("\n✓ CustomerDatabase ready")
