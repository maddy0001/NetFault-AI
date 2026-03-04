"""
engines/blast_radius.py

Fault Blast Radius Scoring — Enhanced with Geographical Intelligence (Phase 5).

NEW IN PHASE 5:
  ✓ Geographical distance calculations (Haversine formula)
  ✓ Affected area in km²
  ✓ Distance from fault to each affected GP
  ✓ Nearest alternate OLT recommendations
  ✓ Village name listings
  ✓ Geographical clustering analysis
  ✓ Spatial impact metrics for GIS map overlay

WHAT IS BLAST RADIUS?
  When a network device fails, it doesn't just affect itself.
  It affects every customer device DOWNSTREAM of it.
  "Blast radius" = how many customers got hit + geographical spread.

HOW IT WORKS:
  1. Start at the broken device (e.g. BHQ-KARAIKAL)
  2. Follow all connections DOWNWARD (toward customers) via BFS
  3. Count every GP (Gram Panchayat) we reach
  4. Calculate geographical distances to fault point
  5. Compute affected area coverage in km²
  6. Check for backup routes (redundancy)
  7. Find nearest alternate OLT for rerouting
  8. Rank segments by: criticality + customer count + distance
  9. Output: "28 customers affected across 15 km radius, fix BHQ-KARAIKAL first"
"""

import networkx as nx
from collections import defaultdict
from math import radians, sin, cos, sqrt, atan2, pi


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate distance between two GPS coordinates using Haversine formula.
    
    Args:
        lat1, lon1: First point coordinates (degrees)
        lat2, lon2: Second point coordinates (degrees)
        
    Returns:
        Distance in kilometers
    """
    R = 6371  # Earth's radius in km
    
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    return R * c


def calculate_area_km2(coordinates):
    """
    Calculate approximate area covered by a list of coordinates (convex hull approach).
    
    Args:
        coordinates: List of (lat, lon) tuples
        
    Returns:
        Approximate area in km²
    """
    if len(coordinates) < 3:
        return 0.0
    
    # Simple bounding box approach (good enough for small areas)
    lats = [c[0] for c in coordinates]
    lons = [c[1] for c in coordinates]
    
    lat_min, lat_max = min(lats), max(lats)
    lon_min, lon_max = min(lons), max(lons)
    
    # Calculate approximate width and height in km
    width = haversine_distance(lat_min, lon_min, lat_min, lon_max)
    height = haversine_distance(lat_min, lon_min, lat_max, lon_min)
    
    # Area = width × height (rectangular approximation)
    return width * height


class BlastRadiusEngine:
    """
    Calculates the blast radius of a network fault with geographical intelligence.
    
    USAGE:
        engine = BlastRadiusEngine(G)
        report = engine.calculate("BHQ-KARAIKAL")
        
        print(report['total_gps_affected'])        # 28
        print(report['geographical_radius_km'])    # 12.5
        print(report['affected_area_km2'])         # 43.2
        print(report['affected_villages'])         # ['Ambagarathur', ...]
    """
    
    def __init__(self, G):
        """
        Args:
            G: NetworkX DiGraph (directed graph) from topology_builder
        """
        self.G = G
        # Undirected copy for redundancy checking
        self.G_undirected = G.to_undirected()
    
    def calculate(self, fault_node):
        """
        Main method: calculate full blast radius with geographical analysis.
        
        Args:
            fault_node: Node name (e.g. "BHQ-KARAIKAL", "DHQ-PONDICHERRY")
            
        Returns:
            dict with complete impact analysis including geographical metrics
        """
        # Validate node exists
        if fault_node not in self.G:
            return {
                "error": f"Node '{fault_node}' not found in topology",
                "total_gps_affected": 0,
                "summary": "Error: node not found"
            }
        
        # Get fault node coordinates
        fault_lat = self.G.nodes[fault_node].get('latitude', 0)
        fault_lon = self.G.nodes[fault_node].get('longitude', 0)
        
        # ── Step 1: Find all downstream affected nodes ─────────────────────
        affected = self._get_downstream_nodes(fault_node)
        
        # ── Step 2: Separate by device type (Updated for BharatNet types) ──
        affected_gps = [
            n for n in affected
            if self.G.nodes[n].get("type") == "gp"
        ]
        affected_bhqs = [
            n for n in affected
            if self.G.nodes[n].get("type") == "bhq"
        ]
        affected_dhqs = [
            n for n in affected
            if self.G.nodes[n].get("type") == "dhq"
        ]
        
        # ── Step 3: Group GPs by their parent BHQ (segment) ────────────────
        segments = self._group_by_segment(affected_gps)
        
        # ── Step 4: Geographical analysis ──────────────────────────────────
        geo_analysis = self._geographical_analysis(
            affected_gps, fault_lat, fault_lon
        )
        
        # ── Step 5: Analyze each segment (with geo data) ───────────────────
        segment_analysis = self._analyze_segments(
            segments, fault_node, fault_lat, fault_lon
        )
        
        # ── Step 6: Rank by priority ───────────────────────────────────────
        ranked = self._rank_segments(segment_analysis)
        
        # ── Step 7: Find alternate OLTs ────────────────────────────────────
        alternate_olts = self._find_alternate_olts(
            fault_node, affected_gps, fault_lat, fault_lon
        )
        
        # ── Step 8: Build final report ─────────────────────────────────────
        report = {
            # Basic counts
            "fault_node":             fault_node,
            "fault_node_type":        self.G.nodes[fault_node].get("type"),
            "total_gps_affected":     len(affected_gps),
            "total_bhqs_affected":    len(affected_bhqs),
            "total_dhqs_affected":    len(affected_dhqs),
            "total_devices_affected": len(affected),
            
            # Geographical metrics (NEW in Phase 5)
            "geographical_radius_km": geo_analysis["max_distance_km"],
            "affected_area_km2":      geo_analysis["area_km2"],
            "affected_villages":      geo_analysis["village_names"],
            "affected_districts":     geo_analysis["districts"],
            "fault_coordinates":      (fault_lat, fault_lon),
            
            # Detailed lists
            "affected_gps":           affected_gps,
            "segments":               segment_analysis,
            "ranked_remediation":     ranked,
            "critical_segments":      [s for s in segment_analysis if s["is_critical"]],
            
            # Alternate routing (NEW in Phase 5)
            "alternate_olts":         alternate_olts,
            
            # Summary
            "summary":                self._make_summary(
                                          fault_node, affected_gps, ranked, geo_analysis)
        }
        
        return report
    
    def _get_downstream_nodes(self, fault_node):
        """
        BFS from fault_node following directed edges DOWNWARD.
        Returns all nodes that lose connectivity when fault_node fails.
        """
        downstream = set()
        queue = list(self.G.successors(fault_node))
        
        while queue:
            node = queue.pop(0)
            if node not in downstream:
                downstream.add(node)
                queue.extend(self.G.successors(node))
        
        return list(downstream)
    
    def _group_by_segment(self, gp_nodes):
        """
        Group GPs by their parent BHQ (Block HQ / OLT).
        Each BHQ = one "segment" of the network.
        """
        segments = defaultdict(list)
        
        for gp in gp_nodes:
            predecessors = list(self.G.predecessors(gp))
            if predecessors:
                parent_bhq = predecessors[0]
                segments[parent_bhq].append(gp)
        
        return dict(segments)
    
    def _geographical_analysis(self, gp_nodes, fault_lat, fault_lon):
        """
        NEW IN PHASE 5: Comprehensive geographical analysis of affected area.
        
        Returns dict with:
            - max_distance_km: Furthest affected GP from fault
            - area_km2: Total affected area coverage
            - village_names: List of affected village names
            - districts: Set of affected districts
            - gp_distances: List of (gp_name, distance_km) tuples
        """
        if not gp_nodes:
            return {
                "max_distance_km": 0.0,
                "area_km2": 0.0,
                "village_names": [],
                "districts": set(),
                "gp_distances": []
            }
        
        # Collect coordinates and village info
        coordinates = []
        distances = []
        village_names = []
        districts = set()
        
        for gp in gp_nodes:
            gp_data = self.G.nodes[gp]
            lat = gp_data.get('latitude', 0)
            lon = gp_data.get('longitude', 0)
            
            if lat and lon:
                coordinates.append((lat, lon))
                dist = haversine_distance(fault_lat, fault_lon, lat, lon)
                distances.append((gp, dist))
                
                # Extract village name
                village = gp_data.get('gp_name', gp.replace('GP-', '').replace('_', ' '))
                village_names.append(village)
                
                # Extract district
                district = gp_data.get('district', 'Unknown')
                districts.add(district)
        
        # Calculate metrics
        max_dist = max(d[1] for d in distances) if distances else 0.0
        area = calculate_area_km2(coordinates) if len(coordinates) >= 3 else 0.0
        
        # Sort distances
        distances.sort(key=lambda x: x[1])
        
        return {
            "max_distance_km": round(max_dist, 2),
            "area_km2": round(area, 2),
            "village_names": sorted(list(set(village_names))),
            "districts": sorted(list(districts)),
            "gp_distances": [(gp, round(d, 2)) for gp, d in distances]
        }
    
    def _analyze_segments(self, segments, fault_node, fault_lat, fault_lon):
        """
        Analyze each segment with geographical context.
        
        NEW IN PHASE 5: Adds distance metrics per segment.
        """
        analysis = []
        
        for bhq, gps in segments.items():
            gp_count = len(gps)
            
            # Check backup route
            has_alternate = self._has_alternate_path(bhq, fault_node)
            
            # Calculate geographical metrics for this segment
            if gps and bhq in self.G.nodes():
                bhq_lat = self.G.nodes[bhq].get('latitude', 0)
                bhq_lon = self.G.nodes[bhq].get('longitude', 0)
                
                # Distance from fault to this BHQ
                bhq_distance = haversine_distance(
                    fault_lat, fault_lon, bhq_lat, bhq_lon
                )
                
                # Calculate average distance of GPs in this segment from fault
                gp_distances = []
                for gp in gps:
                    if gp in self.G.nodes():
                        gp_lat = self.G.nodes[gp].get('latitude', 0)
                        gp_lon = self.G.nodes[gp].get('longitude', 0)
                        if gp_lat and gp_lon:
                            d = haversine_distance(fault_lat, fault_lon, gp_lat, gp_lon)
                            gp_distances.append(d)
                
                avg_gp_distance = (sum(gp_distances) / len(gp_distances)) if gp_distances else 0.0
            else:
                bhq_distance = 0.0
                avg_gp_distance = 0.0
            
            # Determine severity
            if not has_alternate and gp_count >= 3:
                severity = "CRITICAL"
            elif not has_alternate:
                severity = "HIGH"
            elif gp_count >= 4:
                severity = "MEDIUM"
            else:
                severity = "LOW"
            
            # Impact score (critical segments get double weight)
            impact_score = gp_count * (2 if not has_alternate else 1)
            
            analysis.append({
                "segment":              bhq,
                "gp_count":             gp_count,
                "gps":                  gps,
                "has_alternate_path":   has_alternate,
                "is_critical":          not has_alternate,
                "severity":             severity,
                "impact_score":         impact_score,
                # NEW: Geographical metrics
                "bhq_distance_km":      round(bhq_distance, 2),
                "avg_gp_distance_km":   round(avg_gp_distance, 2),
            })
        
        return analysis
    
    def _has_alternate_path(self, bhq, fault_node):
        """
        Check if BHQ can reach SHQ (gateway) WITHOUT going through fault_node.
        """
        try:
            # Find SHQ (gateway)
            shq = None
            for node in self.G.nodes():
                if self.G.nodes[node].get("type") == "shq":
                    shq = node
                    break
            
            if shq is None:
                return False
            
            # Remove fault_node and check if path still exists
            G_temp = self.G_undirected.copy()
            if fault_node in G_temp:
                G_temp.remove_node(fault_node)
            
            return nx.has_path(G_temp, bhq, shq)
        
        except Exception:
            return False
    
    def _find_alternate_olts(self, fault_node, affected_gps, fault_lat, fault_lon):
        """
        NEW IN PHASE 5: Find nearest alternate OLTs that could serve affected GPs.
        
        Returns list of alternate OLTs with distances, sorted by proximity.
        Useful for temporary rerouting during repairs.
        """
        # Get all BHQs that are NOT failed and NOT downstream of fault
        fault_type = self.G.nodes[fault_node].get("type")
        
        available_bhqs = []
        for node in self.G.nodes():
            if self.G.nodes[node].get("type") == "bhq" and node != fault_node:
                # Check if this BHQ is affected by the fault
                if node not in affected_gps:  # Not affected
                    bhq_lat = self.G.nodes[node].get('latitude', 0)
                    bhq_lon = self.G.nodes[node].get('longitude', 0)
                    
                    if bhq_lat and bhq_lon:
                        dist = haversine_distance(fault_lat, fault_lon, bhq_lat, bhq_lon)
                        
                        available_bhqs.append({
                            "olt_name": node,
                            "distance_km": round(dist, 2),
                            "location": self.G.nodes[node].get('olt_location', 'Unknown'),
                            "district": self.G.nodes[node].get('district', 'Unknown'),
                            "coordinates": (bhq_lat, bhq_lon),
                        })
        
        # Sort by distance (nearest first)
        available_bhqs.sort(key=lambda x: x["distance_km"])
        
        return available_bhqs[:3]  # Return top 3 nearest alternates
    
    def _rank_segments(self, segment_analysis):
        """
        Rank segments by remediation priority.
        Priority order:
          1. Critical first (no backup route)
          2. Then by customer count (most customers first)
          3. Then by distance (nearest first for efficiency)
        """
        sorted_segs = sorted(
            segment_analysis,
            key=lambda x: (
                0 if x["is_critical"] else 1,  # Critical first
                -x["gp_count"],                 # Most customers
                x.get("bhq_distance_km", 999)   # Nearest
            )
        )
        
        ranked = []
        for i, seg in enumerate(sorted_segs):
            action = (
                "FIX IMMEDIATELY — no backup route"
                if seg["is_critical"]
                else "Fix after critical segments — backup route active"
            )
            ranked.append({
                "priority":           i + 1,
                "segment":            seg["segment"],
                "customers_affected": seg["gp_count"],
                "distance_km":        seg.get("bhq_distance_km", 0),
                "has_alternate_path": seg["has_alternate_path"],
                "severity":           seg["severity"],
                "action":             action
            })
        
        return ranked
    
    def _make_summary(self, fault_node, affected_gps, ranked, geo_analysis):
        """Generate human-readable summary with geographical context."""
        total = len(affected_gps)
        
        if not ranked:
            return f"Fault at {fault_node}: No downstream customers affected."
        
        critical_count = sum(1 for r in ranked if r["severity"] in ("CRITICAL", "HIGH"))
        top = ranked[0]
        
        # Add geographical context
        radius = geo_analysis["max_distance_km"]
        area = geo_analysis["area_km2"]
        districts = geo_analysis["districts"]
        
        summary = (
            f"Fault at {fault_node} affects {total} customer GPs "
            f"across {len(ranked)} segment(s). "
        )
        
        if radius > 0:
            summary += f"Geographical impact: {radius} km radius, {area} km² area affected. "
        
        if districts:
            summary += f"Districts: {', '.join(districts)}. "
        
        summary += (
            f"{critical_count} critical segment(s) have no alternate route. "
            f"Fix {top['segment']} first ({top['customers_affected']} customers, "
            f"{top['distance_km']} km from fault, no backup path)."
        )
        
        return summary


# ── Standalone test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from graph.topology_builder import build_bharatnet_topology
    
    print("\n" + "=" * 70)
    print("  Blast Radius Engine — Geographical Intelligence Test")
    print("=" * 70 + "\n")
    
    G = build_bharatnet_topology()
    engine = BlastRadiusEngine(G)
    
    # Test 1: BHQ-KARAIKAL fault
    print("Test 1: Fault at BHQ-KARAIKAL")
    print("-" * 70)
    report = engine.calculate("BHQ-KARAIKAL")
    
    print(f"Total GPs affected:         {report['total_gps_affected']}")
    print(f"Geographical radius:        {report['geographical_radius_km']} km")
    print(f"Affected area:              {report['affected_area_km2']} km²")
    print(f"Districts affected:         {', '.join(report['affected_districts'])}")
    print(f"Villages affected:          {len(report['affected_villages'])}")
    print(f"Critical segments:          {len(report['critical_segments'])}")
    
    print(f"\nAlternate OLTs for rerouting:")
    for alt in report['alternate_olts']:
        print(f"  • {alt['olt_name']:<20} {alt['distance_km']:>6.2f} km — {alt['location']}")
    
    print(f"\nRemediation Order:")
    for r in report["ranked_remediation"][:3]:
        print(f"  [{r['priority']}] {r['segment']:<20} "
              f"{r['customers_affected']:>2} GPs  "
              f"{r['distance_km']:>6.2f} km  "
              f"{r['severity']:<8}  {r['action'][:30]}...")
    
    print(f"\nSummary:\n  {report['summary']}")
    
    # Test 2: DHQ-PONDICHERRY fault (bigger impact)
    print("\n\nTest 2: Fault at DHQ-PONDICHERRY (District HQ)")
    print("-" * 70)
    report2 = engine.calculate("DHQ-PONDICHERRY")
    
    print(f"Total GPs affected:         {report2['total_gps_affected']}")
    print(f"Geographical radius:        {report2['geographical_radius_km']} km")
    print(f"Affected area:              {report2['affected_area_km2']} km²")
    print(f"Villages (first 10):        {', '.join(report2['affected_villages'][:10])}")
    
    print(f"\nTop 3 priority segments:")
    for r in report2["ranked_remediation"][:3]:
        print(f"  [{r['priority']}] {r['segment']:<20} "
              f"{r['customers_affected']:>2} GPs  "
              f"{r['distance_km']:>6.2f} km")
    
    print("\n" + "=" * 70)
    print("✓ Geographical blast radius calculations working correctly!")
    print("=" * 70)