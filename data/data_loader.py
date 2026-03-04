"""
data/data_loader.py

Loads and validates the Puducherry network hierarchy data.
Provides clean access to GPs, OLTs, DHQs, and SHQ coordinates.
"""

import json
import pandas as pd
from pathlib import Path


class NetworkDataLoader:
    """
    Loads Puducherry BharatNet Phase-I network data.
    
    Provides structured access to:
    - 1 SHQ (State HQ)
    - 2 DHQs (District HQs) 
    - 4 BHQs (Block HQs / OLTs)
    - 99 GPs (Gram Panchayats / Customer access points)
    """
    
    def __init__(self, data_dir="data"):
        self.data_dir = Path(data_dir)
        self._load_data()
        
    def _load_data(self):
        """Load all network hierarchy data."""
        
        # Load the consolidated hierarchy file
        hierarchy_path = self.data_dir / "network_hierarchy.json"
        
        if not hierarchy_path.exists():
            raise FileNotFoundError(
                f"Network hierarchy file not found: {hierarchy_path}\n"
                "Run data preparation first."
            )
            
        with open(hierarchy_path, 'r') as f:
            data = json.load(f)
            
        self.shq = data['shq']
        self.dhqs = pd.DataFrame(data['dhqs'])
        self.bhqs = pd.DataFrame(data['bhqs'])
        self.gps = pd.DataFrame(data['gps'])
        
    def get_shq(self):
        """Return SHQ (State HQ) node data."""
        return self.shq
    
    def get_dhqs(self):
        """Return DataFrame of DHQ (District HQ) nodes."""
        return self.dhqs
    
    def get_bhqs(self):
        """Return DataFrame of BHQ (Block HQ / OLT) nodes."""
        return self.bhqs
    
    def get_gps(self):
        """Return DataFrame of GP (Gram Panchayat) nodes."""
        return self.gps
    
    def get_gps_for_bhq(self, bhq_name):
        """
        Get all GPs connected to a specific BHQ.
        
        Args:
            bhq_name: Name of the BHQ (e.g., 'KARAIKAL', 'ARIANKUPPAM')
            
        Returns:
            DataFrame of GPs under that BHQ
        """
        return self.gps[self.gps['BHQ'] == bhq_name]
    
    def get_bhqs_for_dhq(self, district):
        """
        Get all BHQs in a specific district.
        
        Args:
            district: 'KARAIKAL' or 'PONDICHERRY'
            
        Returns:
            DataFrame of BHQs in that district
        """
        return self.bhqs[self.bhqs['DISTRICT'] == district]
    
    def get_node_coordinates(self, node_name):
        """
        Get lat/long for any node in the network.
        
        Args:
            node_name: Node identifier
            
        Returns:
            tuple: (latitude, longitude) or None if not found
        """
        # Check SHQ
        if node_name == self.shq['NODE_NAME']:
            return (self.shq['LATITUDE'], self.shq['LONGITUDE'])
        
        # Check DHQs
        dhq = self.dhqs[self.dhqs['NODE_NAME'] == node_name]
        if not dhq.empty:
            return (dhq.iloc[0]['LATITUDE'], dhq.iloc[0]['LONGITUDE'])
        
        # Check BHQs
        bhq = self.bhqs[self.bhqs['OLT_NAME'] == node_name]
        if not bhq.empty:
            return (bhq.iloc[0]['LATITUDE'], bhq.iloc[0]['LONGITUDE'])
        
        # Check GPs
        gp = self.gps[self.gps['GP_NAME'] == node_name]
        if not gp.empty:
            return (gp.iloc[0]['LATITUDE'], gp.iloc[0]['LONGITUDE'])
        
        return None
    
    def get_summary(self):
        """Return network hierarchy summary."""
        return {
            'total_nodes': 1 + len(self.dhqs) + len(self.bhqs) + len(self.gps),
            'shq_count': 1,
            'dhq_count': len(self.dhqs),
            'bhq_count': len(self.bhqs),
            'gp_count': len(self.gps),
            'districts': self.dhqs['DISTRICT'].tolist(),
            'blocks': self.bhqs['OLT_NAME'].unique().tolist()
        }


# Utility function for quick access
def load_network_data(data_dir="data"):
    """
    Quick loader function.
    
    Usage:
        data = load_network_data()
        shq = data.get_shq()
        gps = data.get_gps()
    """
    return NetworkDataLoader(data_dir)


if __name__ == "__main__":
    # Test the loader
    import sys
    sys.path.insert(0, "..")
    
    loader = NetworkDataLoader("../data")
    
    print("=== Network Data Loader Test ===\n")
    
    summary = loader.get_summary()
    print("Network Summary:")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    
    print("\nSHQ:")
    print(f"  {loader.shq['NODE_NAME']} at ({loader.shq['LATITUDE']:.6f}, {loader.shq['LONGITUDE']:.6f})")
    
    print("\nDHQs:")
    print(loader.dhqs[['NODE_NAME', 'DISTRICT', 'LATITUDE', 'LONGITUDE']])
    
    print("\nBHQs:")
    print(loader.bhqs[['OLT_NAME', 'OLT_LOCATION', 'LATITUDE', 'LONGITUDE']])
    
    print(f"\nGPs (showing first 5 of {len(loader.gps)}):")
    print(loader.gps[['GP_NAME', 'BHQ', 'LATITUDE', 'LONGITUDE']].head())
    
    print("\nTest: Get GPs for KARAIKAL BHQ:")
    karaikal_gps = loader.get_gps_for_bhq('KARAIKAL')
    print(f"  Found {len(karaikal_gps)} GPs under KARAIKAL")
    
    print("\n✓ Data loader working correctly")
