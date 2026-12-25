"""Layer 1: Spatial Terrain Adapters implementing TerrainQueryPort."""

from ipb_compiler.layer1_terrain.fort_irwin_adapter import (
    SECTOR_PRESETS,
    FortIrwinTerrainAdapter,
)

__all__ = [
    "FortIrwinTerrainAdapter",
    "SECTOR_PRESETS",
]
