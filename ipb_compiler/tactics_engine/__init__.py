"""Armored Brigade II Tactics Engine adapters for IPB_COMPILER."""

from ipb_compiler.tactics_engine.ab2_extracted_constants import (
    AB2_BINARY_CONSTANTS,
    AB2_DOCTRINE_NORMS,
    AB2_VEHICLE_METRICS,
)
from ipb_compiler.tactics_engine.bp_solver import (
    BPCandidateResult,
    BPSelectionConfig,
    LexicographicBPSolver,
)
from ipb_compiler.tactics_engine.los_engine import (
    BresenhamLOSEngine,
    LOSBand,
    classify_los,
    in_fire_arc,
)
from ipb_compiler.tactics_engine.mobility_grid import (
    DegradationState,
    MobilityClass,
    TacticalTerrainGrid,
    TileOccupancyGrid,
    effective_mobility,
    mobility_class_for_branch,
)
from ipb_compiler.tactics_engine.obstacle_planner import plan_doctrinal_obstacle_system
from ipb_compiler.tactics_engine.pathing_and_sop import (
    DualModePathfinder,
    PathMode,
    PlannedRoute,
    ReactiveSOPEngine,
    subdivide_route,
)
from ipb_compiler.tactics_engine.spotting_and_setup import (
    compute_subsequent_bp_and_trps,
    compute_terrain_shaped_ea,
    place_concealed_recon_ops,
    recon_exposure_score,
)

__all__ = [
    "AB2_BINARY_CONSTANTS",
    "AB2_DOCTRINE_NORMS",
    "AB2_VEHICLE_METRICS",
    "BPCandidateResult",
    "BPSelectionConfig",
    "BresenhamLOSEngine",
    "DegradationState",
    "DualModePathfinder",
    "LOSBand",
    "LexicographicBPSolver",
    "MobilityClass",
    "PathMode",
    "PlannedRoute",
    "ReactiveSOPEngine",
    "TacticalTerrainGrid",
    "TileOccupancyGrid",
    "classify_los",
    "compute_subsequent_bp_and_trps",
    "compute_terrain_shaped_ea",
    "effective_mobility",
    "in_fire_arc",
    "mobility_class_for_branch",
    "plan_doctrinal_obstacle_system",
    "place_concealed_recon_ops",
    "recon_exposure_score",
    "subdivide_route",
]
