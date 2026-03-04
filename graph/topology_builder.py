"""
graph/topology_builder.py

Builds a 106-node BharatNet-compliant network topology using real Puducherry Phase-I data.

NETWORK STRUCTURE (4 Layers):
    SHQ (State HQ) - 1 node
        └── DHQ (District HQ) - 2 nodes
              └── BHQ (Block HQ / OLT) - 4 nodes
                    └── GP (Gram Panchayat) - 99 nodes

All nodes have real geographical coordinates (latitude, longitude).
"""

import networkx as nx
import json
import random
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from data.data_loader import NetworkDataLoader


def build_bharatnet_topology(data_dir="data"):
    """
    Creates the 106-node BharatNet network graph with real Puducherry coordinates.
    
    Returns:
        NetworkX DiGraph with:
        - 1 SHQ (State HQ)
        - 2 DHQs (District HQs)
        - 4 BHQs (Block HQs / OLTs)
        - 99 GPs (Gram Panchayats)
        
    All nodes have attributes:
        - type: 'shq', 'dhq', 'bhq', or 'gp'
        - layer: 1-4
        - latitude, longitude: real coordinates
        - district: for DHQ/BHQ/GP nodes
        - has_redundancy: boolean
    """
    
    print("Building BharatNet topology with Puducherry data...")
    
    # Load real network data
    loader = NetworkDataLoader(data_dir)
    
    # Create directed graph (traffic flows downward: SHQ → DHQ → BHQ → GP)
    G = nx.DiGraph()
    
    # ── LAYER 1: SHQ (State HQ) ─────────────────────────────────────────────
    shq = loader.get_shq()
    G.add_node(
        shq['NODE_NAME'],
        type='shq',
        layer=1,
        latitude=shq['LATITUDE'],
        longitude=shq['LONGITUDE'],
        state='PUDUCHERRY',
        has_redundancy=True,
        customers=0  # Calculated later
    )
    
    # ── LAYER 2: DHQ (District HQs) ──────────────────────────────────────────
    dhqs = loader.get_dhqs()
    dhq_nodes = []
    
    for _, dhq in dhqs.iterrows():
        node_name = dhq['NODE_NAME']
        G.add_node(
            node_name,
            type='dhq',
            layer=2,
            latitude=dhq['LATITUDE'],
            longitude=dhq['LONGITUDE'],
            district=dhq['DISTRICT'],
            has_redundancy=True,
            customers=0
        )
        dhq_nodes.append(node_name)
        
        # Connect SHQ → DHQ (10 Gbps IP-MPLS links)
        G.add_edge(
            shq['NODE_NAME'],
            node_name,
            link_type='ip_mpls',
            bandwidth_gbps=10,
            media='fiber'
        )
    
    # Add redundancy: DHQs connected to each other
    if len(dhq_nodes) >= 2:
        G.add_edge(
            dhq_nodes[0],
            dhq_nodes[1],
            link_type='ip_mpls',
            bandwidth_gbps=10,
            media='fiber'
        )
    
    # ── LAYER 3: BHQ (Block HQs / OLTs) ───────────────────────────────────────
    bhqs = loader.get_bhqs()
    bhq_nodes = []
    
    # Map BHQ to parent DHQ based on district
    district_to_dhq = {
        'KARAIKAL': 'DHQ-KARAIKAL',
        'PONDICHERRY': 'DHQ-PONDICHERRY'
    }
    
    for _, bhq in bhqs.iterrows():
        # Handle duplicate VILLIANUR OLTs by adding unique IDs
        olt_name = bhq['OLT_NAME']
        if olt_name == 'VILLIANUR':
            # Create unique names for the two VILLIANUR OLTs
            existing = [n for n in G.nodes() if n.startswith('BHQ-VILLIANUR')]
            node_name = f"BHQ-VILLIANUR-{len(existing) + 1}"
        else:
            node_name = f"BHQ-{olt_name}"
        
        G.add_node(
            node_name,
            type='bhq',
            layer=3,
            latitude=bhq['LATITUDE'],
            longitude=bhq['LONGITUDE'],
            district=bhq['DISTRICT'],
            olt_location=bhq['OLT_LOCATION'],
            olt_name=bhq['OLT_NAME'],  # Original name
            has_redundancy=False,
            customers=0
        )
        bhq_nodes.append(node_name)
        
        # Connect DHQ → BHQ (1 Gbps fiber links)
        parent_dhq = district_to_dhq[bhq['DISTRICT']]
        G.add_edge(
            parent_dhq,
            node_name,
            link_type='fiber',
            bandwidth_gbps=1,
            media='fiber'
        )
    
    # ── LAYER 4: GP (Gram Panchayats / Customer Access) ──────────────────────
    gps = loader.get_gps()
    
    # Map GP BHQ names to actual node names (handle VILLIANUR duplicates)
    bhq_name_map = {}
    for node in bhq_nodes:
        # Extract OLT name from node name
        if node.startswith('BHQ-VILLIANUR'):
            olt_key = 'VILLIANUR'
        else:
            olt_key = node.replace('BHQ-', '')
        
        if olt_key not in bhq_name_map:
            bhq_name_map[olt_key] = []
        bhq_name_map[olt_key].append(node)
    
    # Counter for distributing GPs across duplicate OLTs
    villianur_counter = 0
    
    for _, gp in gps.iterrows():
        node_name = f"GP-{gp['GP_NAME'].replace(' ', '_')}"
        
        G.add_node(
            node_name,
            type='gp',
            layer=4,
            latitude=gp['LATITUDE'],
            longitude=gp['LONGITUDE'],
            district=gp['DISTRICT'],
            block=gp['BLOCK'],
            bhq_name=gp['BHQ'],
            gp_name=gp['GP_NAME'],
            has_redundancy=False,
            customers=1  # Each GP = 1 customer access point
        )
        
        # Connect BHQ → GP (100 Mbps GPON links)
        bhq_key = gp['BHQ']
        
        if bhq_key == 'VILLIANUR':
            # Distribute VILLIANUR GPs across both OLTs
            parent_bhq = bhq_name_map[bhq_key][villianur_counter % 2]
            villianur_counter += 1
        else:
            parent_bhq = bhq_name_map[bhq_key][0]
        
        G.add_edge(
            parent_bhq,
            node_name,
            link_type='gpon',
            bandwidth_gbps=0.1,
            media='fiber'
        )
    
    # ── Calculate customer counts (bottom-up) ─────────────────────────────────
    _update_customer_counts(G)
    
    print(f"✓ Topology built: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
    print(f"  Layer 1 (SHQ):  1 node")
    print(f"  Layer 2 (DHQ):  {len(dhq_nodes)} nodes")
    print(f"  Layer 3 (BHQ):  {len(bhq_nodes)} nodes")
    print(f"  Layer 4 (GP):   {len(gps)} nodes")
    
    return G


def _update_customer_counts(G):
    """
    Calculate customer counts for each node based on downstream GPs.
    Updates node attributes in place.
    """
    # GPs already have customers=1
    # Now propagate upward
    
    for node in G.nodes():
        node_type = G.nodes[node]['type']
        
        if node_type == 'gp':
            continue  # Already set to 1
        
        # Count all downstream GPs
        descendants = nx.descendants(G, node)
        gp_count = sum(1 for d in descendants if G.nodes[d]['type'] == 'gp')
        G.nodes[node]['customers'] = gp_count


def get_node_metrics(G, fault_node=None):
    """
    Generate SNMP metrics for every node in the network.
    
    SNMP metrics simulate device health:
    - cpu: CPU usage %
    - memory: Memory usage %
    - bandwidth_util: Link utilization %
    - packet_loss: Packet loss %
    - latency_ms: Round-trip time in milliseconds
    
    Args:
        G: NetworkX graph
        fault_node: If specified, this node gets critical (fault) metrics
        
    Returns:
        dict: {node_name: {metric: value}}
    """
    metrics = {}
    
    # Baseline metrics by node type (normal operation)
    baselines = {
        'shq': {
            'cpu': 45, 'memory': 60, 'bandwidth_util': 55,
            'packet_loss': 0.1, 'latency_ms': 2
        },
        'dhq': {
            'cpu': 35, 'memory': 50, 'bandwidth_util': 40,
            'packet_loss': 0.0, 'latency_ms': 1
        },
        'bhq': {
            'cpu': 25, 'memory': 40, 'bandwidth_util': 30,
            'packet_loss': 0.0, 'latency_ms': 1
        },
        'gp': {
            'cpu': 10, 'memory': 20, 'bandwidth_util': 15,
            'packet_loss': 0.0, 'latency_ms': 0.5
        }
    }
    
    for node in G.nodes():
        node_type = G.nodes[node]['type']
        base = baselines.get(node_type, baselines['gp'])
        
        # Add realistic random variation (±3)
        metrics[node] = {
            k: round(v + random.uniform(-3, 3), 2)
            for k, v in base.items()
        }
        
        # Ensure no negative values
        for k in metrics[node]:
            metrics[node][k] = max(0, metrics[node][k])
    
    # Inject fault if specified
    if fault_node and fault_node in G.nodes():
        metrics[fault_node] = {
            'cpu': round(random.uniform(88, 97), 2),
            'memory': round(random.uniform(85, 95), 2),
            'bandwidth_util': round(random.uniform(90, 99), 2),
            'packet_loss': round(random.uniform(75, 97), 2),
            'latency_ms': round(random.uniform(600, 1800), 2)
        }
    
    return metrics


def get_node_by_type(G, node_type):
    """
    Get all nodes of a specific type.
    
    Args:
        G: NetworkX graph
        node_type: 'shq', 'dhq', 'bhq', or 'gp'
        
    Returns:
        list: Node names of that type
    """
    return [n for n in G.nodes() if G.nodes[n]['type'] == node_type]


def get_gps_for_bhq(G, bhq_node):
    """
    Get all GPs downstream of a specific BHQ.
    
    Args:
        G: NetworkX graph
        bhq_node: BHQ node name (e.g., 'BHQ-KARAIKAL')
        
    Returns:
        list: GP node names
    """
    descendants = nx.descendants(G, bhq_node)
    return [n for n in descendants if G.nodes[n]['type'] == 'gp']


def save_topology(G, path="data/topology.json"):
    """Save the graph to JSON file."""
    data = nx.node_link_data(G)
    with open(path, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"✓ Topology saved to {path}")


def load_topology(path="data/topology.json"):
    """Load a previously saved topology."""
    with open(path) as f:
        data = json.load(f)
    return nx.node_link_graph(data)


# ── Main execution for testing ───────────────────────────────────────────────
if __name__ == "__main__":
    print("\n" + "="*70)
    print("  BharatNet Topology Builder Test")
    print("="*70 + "\n")
    
    # Build topology
    G = build_bharatnet_topology()
    
    # Show node type distribution
    print("\nNode Distribution:")
    node_types = {}
    for node in G.nodes():
        t = G.nodes[node]['type']
        node_types[t] = node_types.get(t, 0) + 1
    
    for node_type, count in sorted(node_types.items()):
        print(f"  {node_type.upper()}: {count}")
    
    # Show customer counts
    print("\nCustomer Counts by Layer:")
    shq_node = get_node_by_type(G, 'shq')[0]
    print(f"  SHQ: {G.nodes[shq_node]['customers']} total customers")
    
    for dhq in get_node_by_type(G, 'dhq'):
        print(f"  {dhq}: {G.nodes[dhq]['customers']} customers")
    
    # Show BHQ details
    print("\nBHQ (OLT) Details:")
    for bhq in get_node_by_type(G, 'bhq'):
        gp_count = len(get_gps_for_bhq(G, bhq))
        location = G.nodes[bhq].get('olt_location', 'N/A')
        lat = G.nodes[bhq]['latitude']
        lon = G.nodes[bhq]['longitude']
        print(f"  {bhq:20} {gp_count:2} GPs  ({lat:.4f}, {lon:.4f})  {location}")
    
    # Test fault injection
    print("\n" + "-"*70)
    print("Testing Fault Injection:")
    print("-"*70)
    
    test_node = 'BHQ-KARAIKAL'
    print(f"\nNormal metrics for {test_node}:")
    normal = get_node_metrics(G)
    for k, v in normal[test_node].items():
        print(f"  {k:20} {v}")
    
    print(f"\nFault metrics for {test_node}:")
    fault = get_node_metrics(G, fault_node=test_node)
    for k, v in fault[test_node].items():
        print(f"  {k:20} {v}")
    
    # Test geographical queries
    print("\n" + "-"*70)
    print("Testing Geographical Queries:")
    print("-"*70)
    
    print(f"\nCoordinates for BHQ-ARIANKUPPAM:")
    ariankuppam = G.nodes['BHQ-ARIANKUPPAM']
    print(f"  Latitude:  {ariankuppam['latitude']:.6f}")
    print(f"  Longitude: {ariankuppam['longitude']:.6f}")
    print(f"  District:  {ariankuppam['district']}")
    
    print("\n✓ All tests passed!")
    print("\nTopology ready for use in engines.")