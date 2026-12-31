"""Layer 2: Dual-Graph Trafficability, Mobility Corridors, and Avenues of Approach."""

from ipb_compiler.layer2_corridors.mc_aa_engine import (
    classify_trafficability,
    consolidate_avenues_of_approach,
    extract_mobility_corridors,
)

__all__ = [
    "classify_trafficability",
    "consolidate_avenues_of_approach",
    "extract_mobility_corridors",
]
