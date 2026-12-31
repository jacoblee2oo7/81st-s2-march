"""6-Layer Rules-Based Digital IPB Compiler (DOCTEMP -> SITTEMP).

Architecture follows SOLID principles:
- L0 (layer0_doctrine): Terrain-free DOCTEMP rules (L0a) + CALL priors (L0b) + MBCT/ISV adaptation delta (L0c).
- L1 (layer1_terrain): TerrainQueryPort adapters (e.g., Fort Irwin DEM + MSR + Playas + Key Terrain).
- L2 (layer2_corridors): Dual-graph GO/Slow-Go/No-Go, Mobility Corridors, and ranked Avenues of Approach.
- L3 (layer3_blue): Blue Scheme of Maneuver overlay, FLOT/LD geometry, and approach vectors.
- L4 (layer4_solver): Constrained hierarchical DAG solver compiling DOCTEMP onto terrain.
- L5 (layer5_qa): Hard QA verification gates, Blue red-team bypass audit, GeoJSON & plate exporters.
"""

from ipb_compiler.contracts import (
    AdaptationPhase,
    AvenueOfApproach,
    AxisContactEvent,
    BDEProfile,
    BlueScheme,
    BlueUnitAssignment,
    CALLPriorRule,
    ContactForm,
    DefenseType,
    DerivedGraphic,
    DOCTEMPEdge,
    DOCTEMPRole,
    DOCTEMPSpec,
    DSMTrigger,
    EffectiveRuleRecord,
    EffectiveRuleSet,
    ForceProfileId,
    KeyTerrainFeature,
    MBCTDeltaRule,
    MobilityCorridor,
    OffenseType,
    PlacedUnit,
    PrepState,
    QAGateResult,
    QAReport,
    RoleTrait,
    SolvedSITTEMP,
    TerrainQueryPort,
    ZoneBand,
)

__all__ = [
    "AdaptationPhase",
    "AvenueOfApproach",
    "AxisContactEvent",
    "BDEProfile",
    "BlueScheme",
    "BlueUnitAssignment",
    "CALLPriorRule",
    "ContactForm",
    "DefenseType",
    "DerivedGraphic",
    "DOCTEMPEdge",
    "DOCTEMPRole",
    "DOCTEMPSpec",
    "DSMTrigger",
    "EffectiveRuleRecord",
    "EffectiveRuleSet",
    "ForceProfileId",
    "KeyTerrainFeature",
    "MBCTDeltaRule",
    "MobilityCorridor",
    "OffenseType",
    "PlacedUnit",
    "PrepState",
    "QAGateResult",
    "QAReport",
    "RoleTrait",
    "SolvedSITTEMP",
    "TerrainQueryPort",
    "ZoneBand",
]
