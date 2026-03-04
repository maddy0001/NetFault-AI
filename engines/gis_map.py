"""
engines/gis_map.py

GIS Map Generator using Folium for geographical network visualization.

Features:
- Dark mode interactive maps
- Color-coded nodes by layer (SHQ/DHQ/BHQ/GP)
- Real Puducherry coordinates
- Fault overlay visualization
- Spatial blast radius (red zones over affected areas)
- Click popups with node details
"""

import folium
from folium import plugins
import networkx as nx
from pathlib import Path


# Color scheme for different node types
NODE_COLORS = {
    'shq': '#9b59b6',      # Purple - State HQ
    'dhq': '#3498db',      # Blue - District HQ
    'bhq': '#e67e22',      # Orange - Block HQ (OLT)
    'gp': '#2ecc71'        # Green - Gram Panchayat
}

# Icon sizes
NODE_SIZES = {
    'shq': 15,
    'dhq': 12,
    'bhq': 10,
    'gp': 6
}

# Fault color
FAULT_COLOR = '#e74c3c'  # Red


def generate_network_map(
    G,
    fault_node=None,
    affected_nodes=None,
    center=None,
    zoom_start=10,
    show_edges=True
):
    """
    Generate interactive Folium map of the network.
    
    Args:
        G: NetworkX graph with lat/long node attributes
        fault_node: Node name that is faulted (shown in red)
        affected_nodes: List of nodes affected by the fault (shown in orange)
        center: (lat, lon) tuple for map center, or None for auto-center
        zoom_start: Initial zoom level (8-12 recommended)
        show_edges: Whether to draw connecting lines between nodes
        
    Returns:
        folium.Map object
    """
    
    # Calculate map center if not provided
    if center is None:
        lats = [G.nodes[n]['latitude'] for n in G.nodes()]
        lons = [G.nodes[n]['longitude'] for n in G.nodes()]
        center = (sum(lats) / len(lats), sum(lons) / len(lons))
    
    # Create base map with dark tiles
    m = folium.Map(
        location=center,
        zoom_start=zoom_start,
        tiles='CartoDB dark_matter',
        control_scale=True
    )
    
    # Add alternative tile layers
    folium.TileLayer('OpenStreetMap').add_to(m)
    folium.TileLayer('CartoDB positron').add_to(m)
    
    # Create layer groups for different node types
    layers = {
        'SHQ': folium.FeatureGroup(name='State HQ'),
        'DHQ': folium.FeatureGroup(name='District HQs'),
        'BHQ': folium.FeatureGroup(name='Block HQs (OLTs)'),
        'GP': folium.FeatureGroup(name='Gram Panchayats'),
        'Fault': folium.FeatureGroup(name='Fault Node', show=True)
    }
    
    affected_nodes = affected_nodes or []
    
    # Draw edges first (so they appear under nodes)
    if show_edges:
        _draw_edges(m, G)
    
    # Add nodes to map
    for node in G.nodes():
        node_data = G.nodes[node]
        lat = node_data['latitude']
        lon = node_data['longitude']
        node_type = node_data['type']
        
        # Determine color and size
        if node == fault_node:
            color = FAULT_COLOR
            size = NODE_SIZES[node_type] + 5
            layer_key = 'Fault'
            icon = 'flash'
        elif node in affected_nodes:
            color = '#f39c12'  # Yellow-orange for affected
            size = NODE_SIZES[node_type] + 2
            layer_key = node_type.upper()
            icon = 'warning-sign'
        else:
            color = NODE_COLORS[node_type]
            size = NODE_SIZES[node_type]
            layer_key = node_type.upper()
            icon = 'record' if node_type == 'gp' else 'tower'
        
        # Create popup with node details
        popup_html = _create_popup_html(node, node_data, G)
        
        # Add marker
        if node_type == 'gp' and node != fault_node and node not in affected_nodes:
            # GPs as simple circle markers (too many for full markers)
            folium.CircleMarker(
                location=[lat, lon],
                radius=size,
                popup=folium.Popup(popup_html, max_width=300),
                color=color,
                fill=True,
                fillColor=color,
                fillOpacity=0.7,
                weight=1
            ).add_to(layers[layer_key])
        else:
            # Full markers for SHQ/DHQ/BHQ and fault nodes
            folium.Marker(
                location=[lat, lon],
                popup=folium.Popup(popup_html, max_width=300),
                icon=folium.Icon(
                    color='red' if node == fault_node else 'blue',
                    icon=icon,
                    prefix='glyphicon'
                )
            ).add_to(layers[layer_key])
    
    # Add all layers to map
    for layer in layers.values():
        layer.add_to(m)
    
    # Add layer control
    folium.LayerControl(collapsed=False).add_to(m)
    
    # Add fullscreen button
    plugins.Fullscreen().add_to(m)
    
    # Add mouse position display
    plugins.MousePosition().add_to(m)
    
    return m


def draw_blast_radius(m, G, fault_node, affected_gps):
    """
    Draw red blast radius overlay showing affected geographical area.
    
    Args:
        m: folium.Map object
        G: NetworkX graph
        fault_node: Node that failed
        affected_gps: List of GP nodes affected by the fault
        
    Returns:
        Modified map with blast radius overlay
    """
    
    if not affected_gps:
        return m
    
    # Get coordinates of all affected GPs
    affected_coords = [
        (G.nodes[gp]['latitude'], G.nodes[gp]['longitude'])
        for gp in affected_gps
        if gp in G.nodes()
    ]
    
    if not affected_coords:
        return m
    
    # Calculate center of affected area
    center_lat = sum(c[0] for c in affected_coords) / len(affected_coords)
    center_lon = sum(c[1] for c in affected_coords) / len(affected_coords)
    
    # Calculate radius (max distance from center)
    max_dist = 0
    for lat, lon in affected_coords:
        dist = _haversine_distance(center_lat, center_lon, lat, lon)
        max_dist = max(max_dist, dist)
    
    # Add red circle overlay
    folium.Circle(
        location=[center_lat, center_lon],
        radius=max_dist * 1000,  # km to meters
        color='#e74c3c',
        fill=True,
        fillColor='#e74c3c',
        fillOpacity=0.2,
        weight=2,
        popup=f"Blast Radius: {max_dist:.2f} km<br>{len(affected_gps)} GPs affected"
    ).add_to(m)
    
    # Add pulsing marker at fault location
    if fault_node in G.nodes():
        fault_lat = G.nodes[fault_node]['latitude']
        fault_lon = G.nodes[fault_node]['longitude']
        
        # Create pulsing icon using HTML
        icon_html = f'''
        <div style="
            width: 30px;
            height: 30px;
            background-color: #e74c3c;
            border-radius: 50%;
            border: 3px solid white;
            box-shadow: 0 0 20px #e74c3c;
            animation: pulse 2s infinite;
        "></div>
        <style>
        @keyframes pulse {{
            0% {{ transform: scale(1); opacity: 1; }}
            50% {{ transform: scale(1.2); opacity: 0.7; }}
            100% {{ transform: scale(1); opacity: 1; }}
        }}
        </style>
        '''
        
        folium.Marker(
            location=[fault_lat, fault_lon],
            icon=folium.DivIcon(html=icon_html),
            popup=f"<b>FAULT NODE</b><br>{fault_node}"
        ).add_to(m)
    
    return m


def _draw_edges(m, G):
    """Draw network topology edges as lines on the map."""
    
    edge_colors = {
        'ip_mpls': '#3498db',  # Blue for high-capacity links
        'fiber': '#2ecc71',    # Green for fiber
        'gpon': '#95a5a6'      # Gray for customer access
    }
    
    for u, v in G.edges():
        u_data = G.nodes[u]
        v_data = G.nodes[v]
        edge_data = G.edges[u, v]
        
        link_type = edge_data.get('link_type', 'fiber')
        color = edge_colors.get(link_type, '#95a5a6')
        
        # Don't draw GP edges (too cluttered)
        if u_data['type'] == 'gp' or v_data['type'] == 'gp':
            continue
        
        coords = [
            [u_data['latitude'], u_data['longitude']],
            [v_data['latitude'], v_data['longitude']]
        ]
        
        folium.PolyLine(
            coords,
            color=color,
            weight=2,
            opacity=0.4
        ).add_to(m)


def _create_popup_html(node, node_data, G):
    """Create HTML popup content for a node."""
    
    node_type = node_data['type'].upper()
    lat = node_data['latitude']
    lon = node_data['longitude']
    
    html = f"""
    <div style="font-family: Arial, sans-serif; min-width: 200px;">
        <h4 style="margin: 0 0 10px 0; color: {NODE_COLORS[node_data['type']]};">
            {node}
        </h4>
        <table style="width: 100%; font-size: 12px;">
            <tr><td><b>Type:</b></td><td>{node_type}</td></tr>
            <tr><td><b>Layer:</b></td><td>{node_data['layer']}</td></tr>
            <tr><td><b>Lat:</b></td><td>{lat:.6f}</td></tr>
            <tr><td><b>Lon:</b></td><td>{lon:.6f}</td></tr>
    """
    
    # Add type-specific info
    if 'district' in node_data:
        html += f"<tr><td><b>District:</b></td><td>{node_data['district']}</td></tr>"
    
    if 'olt_location' in node_data:
        html += f"<tr><td><b>Location:</b></td><td>{node_data['olt_location']}</td></tr>"
    
    if 'gp_name' in node_data:
        html += f"<tr><td><b>Village:</b></td><td>{node_data['gp_name']}</td></tr>"
    
    # Customer count
    customers = node_data.get('customers', 0)
    if customers > 0:
        html += f"<tr><td><b>Customers:</b></td><td>{customers}</td></tr>"
    
    # Downstream nodes
    if node_data['type'] != 'gp':
        descendants = list(nx.descendants(G, node))
        html += f"<tr><td><b>Downstream:</b></td><td>{len(descendants)} nodes</td></tr>"
    
    html += """
        </table>
    </div>
    """
    
    return html


def _haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate distance between two points on Earth (in km).
    Uses Haversine formula.
    """
    from math import radians, sin, cos, sqrt, atan2
    
    R = 6371  # Earth's radius in km
    
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    return R * c


def save_map(m, filepath):
    """
    Save map to HTML file.
    
    Args:
        m: folium.Map object
        filepath: Path to save HTML file
    """
    m.save(filepath)
    print(f"✓ Map saved to {filepath}")


# ── Test execution ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    sys.path.insert(0, "..")
    
    from graph.topology_builder import build_bharatnet_topology, get_gps_for_bhq
    
    print("\n" + "="*70)
    print("  GIS Map Engine Test")
    print("="*70 + "\n")
    
    # Build topology
    G = build_bharatnet_topology()
    
    # Test 1: Normal network map
    print("Test 1: Creating normal network map...")
    m1 = generate_network_map(G, show_edges=True)
    save_map(m1, "../data/test_map_normal.html")
    
    # Test 2: Map with fault at BHQ-KARAIKAL
    print("\nTest 2: Creating fault scenario map...")
    fault_node = 'BHQ-KARAIKAL'
    affected_gps = get_gps_for_bhq(G, fault_node)
    
    m2 = generate_network_map(
        G,
        fault_node=fault_node,
        affected_nodes=affected_gps,
        show_edges=True
    )
    
    # Add blast radius
    m2 = draw_blast_radius(m2, G, fault_node, affected_gps)
    save_map(m2, "../data/test_map_fault.html")
    
    print(f"\n✓ Test maps created:")
    print(f"  - Normal: data/test_map_normal.html")
    print(f"  - Fault:  data/test_map_fault.html")
    print(f"\nOpen in browser to view interactive maps.")