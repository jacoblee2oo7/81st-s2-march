"""SOLID domain contracts, enums, dataclasses, and ports for the IPB Compiler."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional, Protocol, runtime_checkable


class ContactForm(str, Enum):
    """Doctrinal forms of contact (FM 3-90 / ATP 2-01.3)."""

    VISUAL_RECON = "VISUAL_RECON"
    ELECTROMAGNETIC = "ELECTROMAGNETIC"
    OBSTACLE = "OBSTACLE"
    INDIRECT = "INDIRECT"
    DIRECT = "DIRECT"
    AIR_ADA = "AIR_ADA"
    URBAN_CIVIL = "URBAN_CIVIL"
    CBRN = "CBRN"


class DefenseType(str, Enum):
    """Doctrinal threat defensive patterns (TC 7-100.2 Ch. 4–5)."""

    SECURITY_ZONE = "SECURITY_ZONE"
    AREA_DEFENSE = "AREA_DEFENSE"
    MANEUVER_DEFENSE = "MANEUVER_DEFENSE"
    COMPLEX_URBAN = "COMPLEX_URBAN"
    DELAY_RETROGRADE = "DELAY_RETROGRADE"


class OffenseType(str, Enum):
    """Doctrinal threat offensive patterns (TC 7-100.2 Ch. 3)."""

    INTEGRATED_ATTACK = "INTEGRATED_ATTACK"
    DISPERSED_ATTACK = "DISPERSED_ATTACK"
    RECON_ATTACK = "RECON_ATTACK"
    SPOILING_CATK = "SPOILING_CATK"
    AMBUSH_RAID = "AMBUSH_RAID"


class PrepState(str, Enum):
    """Defensive/offensive preparation horizon."""

    HASTY = "HASTY"
    DELIBERATE = "DELIBERATE"


class AdaptationPhase(str, Enum):
    """Enemy epistemic / adaptation state against first-ever MBCT at NTC.

    - UNADAPTED_DAY1: Enemy fights using legacy CALL priors (expecting ABCT/SBCT valley
      breach or slow IBCT foot marches), creating asymmetric ISV bypass blind spots.
    - ADAPTED_MBCT: "Enemy gets a vote" — once DTG/BTG recon & EW identify ISV signatures,
      Red shifts screens onto >18 deg saddles, repositions UMZ/HE-VT, and widens flanks.
    """

    UNADAPTED_DAY1 = "UNADAPTED_DAY1"
    ADAPTED_MBCT = "ADAPTED_MBCT"


class ForceProfileId(str, Enum):
    """Supported force capability envelopes."""

    MECH_IFV = "MECH_IFV"
    MECH_APC = "MECH_APC"
    MTZD = "MTZD"
    TANK = "TANK"
    BLUE_MBCT_ISV = "BLUE_MBCT_ISV"


class RoleTrait(str, Enum):
    """Interface-Segregated unit capability & placement constraint traits."""

    DIRECT_FIRE = "DIRECT_FIRE"
    INDIRECT_FIRE = "INDIRECT_FIRE"
    MASKED_C2_EW = "MASKED_C2_EW"
    ROAD_TETHERED = "ROAD_TETHERED"
    BOUNDING_RESERVE = "BOUNDING_RESERVE"
    ADA_UMBRELLA = "ADA_UMBRELLA"
    RECON_SCREEN = "RECON_SCREEN"
    ENGINEER_OBSTACLE = "ENGINEER_OBSTACLE"
    HANDOVER_LOCKED = "HANDOVER_LOCKED"


@dataclass(frozen=True)
class ZoneBand:
    """Terrain-free relative placement band anchored to compiled FEBA/LD (East positive)."""

    zone_name: str
    min_km_from_feba: float
    max_km_from_feba: float
    lateral_min_frac: float = 0.05
    lateral_max_frac: float = 0.95


@dataclass(frozen=True)
class BDEProfile:
    """Capability envelope for a Red OPFOR BTG variant or Blue MBCT force."""

    id: ForceProfileId
    label: str
    faction: str
    max_slope_deg: float
    dismount_slope_deg: float
    max_road_tether_m: Optional[float]
    df_range_m: float
    if_range_m: float
    ada_radius_m: float
    recon_range_m: float
    ew_range_m: float
    road_speed_kmh: float
    offroad_speed_kmh: float
    dismount_standoff_m: float
    frontage_km: float
    depth_km: float
    systems: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DOCTEMPRole:
    """One functional node in a pure Layer-0 DOCTEMP graph (zero coordinates)."""

    id: str
    label: str
    echelon: str
    functional_group: str
    contact_forms: tuple[ContactForm, ...]
    traits: tuple[RoleTrait, ...]
    zone_band: ZoneBand
    prefer_tpi: str = "any"  # "ridge", "defilade", "flat", "any"
    min_separation_m: float = 700.0
    depends_on: tuple[str, ...] = ()
    preferred_system_key: str = ""
    description: str = ""


@dataclass(frozen=True)
class DOCTEMPEdge:
    """Directed doctrinal relationship between two DOCTEMP roles."""

    src: str
    dst: str
    relation: str
    description: str = ""


@dataclass(frozen=True)
class DSMTrigger:
    """Doctrinal Decision Support Matrix branch rule."""

    dp_id: str
    condition: str
    branch_action: str
    target_role: str


@dataclass(frozen=True)
class DOCTEMPSpec:
    """Terrain-free Layer-0a Doctrinal Template specification."""

    id: str
    name: str
    category: str  # "SECURITY", "DEFENSE", "OFFENSE"
    subtype: str
    doctrine_ref: str
    frontage_norm_km: float
    depth_norm_km: float
    default_feba_frac: float
    prep_state_modifiers: dict[str, dict[str, float]]
    roles: tuple[DOCTEMPRole, ...]
    edges: tuple[DOCTEMPEdge, ...]
    dsm_triggers: tuple[DSMTrigger, ...]


@dataclass(frozen=True)
class CALLPriorRule:
    """Layer-0b empirical NTC / 11th ACR behavioral prior from CALL lessons."""

    id: str
    title: str
    applicability: str  # "universal_ntc" | "abct_sbct_legacy"
    base_weight: float
    citation: str
    effect_type: str
    params: dict[str, Any]
    description: str


@dataclass(frozen=True)
class MBCTDeltaRule:
    """Layer-0c adaptation rule for the first MBCT (ISV) rotation at NTC."""

    id: str
    title: str
    target_call_rule_id: Optional[str]
    action: str  # "retain" | "boost" | "attenuate" | "add_counter"
    weight_multiplier: float
    adaptation_phase: str  # "both" | "unadapted_day1" | "adapted_mbct"
    isv_rationale: str
    effect_params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EffectiveRuleRecord:
    """Audit record documenting how L0b and L0c composed for a given run."""

    rule_id: str
    source: str
    title: str
    base_weight: float
    multiplier: float
    effective_weight: float
    status: str
    rationale: str


@dataclass(frozen=True)
class EffectiveRuleSet:
    """Compiled Layer-0 policy passed to Layer-4 solver (Open/Closed L0a+L0b+L0c)."""

    doctemp: DOCTEMPSpec
    bde: BDEProfile
    prep_state: PrepState
    combat_eff_pct: int
    adaptation_phase: AdaptationPhase
    effective_frontage_km: float
    effective_depth_factor: float
    spatial_modifiers: dict[str, Any]
    rule_records: tuple[EffectiveRuleRecord, ...]
    call_divergences: tuple[str, ...]


@dataclass(frozen=True)
class KeyTerrainFeature:
    """Named Fort Irwin or AO key terrain point."""

    designator: str
    name: str
    x: float
    y: float
    elev_m: float
    decisive: bool = False


@dataclass(frozen=True)
class MobilityCorridor:
    """Contiguous L2 Mobility Corridor extracted from trafficability EDT."""

    id: str
    corridor_class: str  # "BN_MC" | "CO_MC" | "CHOKEPOINT"
    centroid_xy: tuple[float, float]
    area_km2: float
    min_width_m: float
    max_width_m: float
    mean_slope_deg: float
    p90_slope_deg: float


@dataclass(frozen=True)
class AvenueOfApproach:
    """Consolidated L2 Avenue of Approach stitched from Mobility Corridors."""

    id: str
    name: str
    force_id: ForceProfileId
    rank: int
    waypoints_xy: tuple[tuple[float, float], ...]
    length_km: float
    mean_cost: float
    slope_p90_deg: float
    min_width_m: float
    concealment_score: float
    chokepoints_xy: tuple[tuple[float, float], ...]
    road_overlap_frac: float


@dataclass(frozen=True)
class BlueUnitAssignment:
    """Layer-3 friendly maneuver/recon unit assigned to a Blue AA."""

    id: str
    label: str
    aa_id: str
    unit_type: str  # "BN_ME", "BN_SE", "MFRC"
    ld_xy: tuple[float, float]
    dismount_xy: tuple[float, float]
    obj_xy: tuple[float, float]
    approach_vec: tuple[float, float]


@dataclass(frozen=True)
class BlueScheme:
    """Layer-3 Blue Force Scheme of Maneuver required before Red templating."""

    profile: BDEProfile
    aas: tuple[AvenueOfApproach, ...]
    main_effort_aa_id: str
    units: tuple[BlueUnitAssignment, ...]
    flot_points_xy: tuple[tuple[float, float], ...]
    objective_points_xy: tuple[tuple[float, float], ...]
    dismount_points_xy: tuple[tuple[float, float], ...]
    net_approach_vec: tuple[float, float]


@dataclass(frozen=True)
class PlacedUnit:
    """Layer-4 compiled Red unit placement on real UTM coordinates."""

    role_id: str
    label: str
    echelon: str
    functional_group: str
    system: str
    x: float
    y: float
    elev_m: float
    slope_mean_deg: float
    slope_p90_deg: float
    tpi_m: float
    road_dist_m: float
    blue_flot_los_pct: float
    ea_los_pct: float
    hpd90_radius_m: float
    facing_az_deg: float
    status: str  # "templated" | "confirmed"
    traits: tuple[RoleTrait, ...]
    contact_forms: tuple[ContactForm, ...]
    score_breakdown: dict[str, float]
    rationale: str


@dataclass(frozen=True)
class DerivedGraphic:
    """Auto-derived Layer-4 tactical control graphic (arrows, seams, belts)."""

    kind: str  # "MISSION_TASK" | "ENY_SEAM" | "OBSTACLE" | "BOUND" | "BATTLE_POS"
    label: str
    pts_xy: tuple[tuple[float, float], ...]
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AxisContactEvent:
    """Ordered form-of-contact timeline along one Blue Avenue of Approach."""

    aa_id: str
    aa_name: str
    km_from_ld: float
    contact_form: ContactForm
    unit_role_id: str
    unit_label: str
    detail: str


@dataclass(frozen=True)
class SolvedSITTEMP:
    """Complete compiled Layer-4 SITTEMP product."""

    run_id: str
    sector_id: str
    bounds: tuple[float, float, float, float]
    ruleset: EffectiveRuleSet
    blue_scheme: BlueScheme
    red_aas: tuple[AvenueOfApproach, ...]
    feba_x: float
    pl_handover_x: float
    ea_center_xy: tuple[float, float]
    ea_radius_m: float
    units: tuple[PlacedUnit, ...]
    graphics: tuple[DerivedGraphic, ...]
    contact_chain: tuple[AxisContactEvent, ...]
    compile_ms: float


@dataclass(frozen=True)
class QAGateResult:
    """Single Layer-5 deterministic or statistical QA check."""

    gate_id: str
    passed: bool
    severity: str  # "HARD" | "ADVISORY"
    metric: str
    detail: str


@dataclass(frozen=True)
class QAReport:
    """Layer-5 validation summary across all hard gates and red-team audits."""

    run_id: str
    all_hard_gates_passed: bool
    gates: tuple[QAGateResult, ...]
    unengaged_blue_aas: tuple[str, ...]
    summary: str


@runtime_checkable
class TerrainQueryPort(Protocol):
    """Dependency-Inversion port abstracting terrain data from doctrine/solver."""

    @property
    def sector_id(self) -> str:
        """Identifier of the loaded terrain sector."""

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """Sector bounds as (xmin, ymin, xmax, ymax) in meters (UTM)."""

    @property
    def cell_size_m(self) -> float:
        """Solver raster cell size in meters."""

    @property
    def grid_x(self) -> Any:
        """1D numpy array of cell-center Eastings."""

    @property
    def grid_y(self) -> Any:
        """1D numpy array of cell-center Northings (descending row order)."""

    def elev_grid(self) -> Any:
        """2D float32 array of elevation (meters)."""

    def slope_grid(self, mode: str = "p90") -> Any:
        """2D float32 array of slope in degrees ('p90' or 'mean')."""

    def tpi_grid(self) -> Any:
        """2D float32 array of Topographic Position Index (meters)."""

    def road_dist_grid(self) -> Any:
        """2D float32 array of Euclidean distance (meters) to nearest MSR/trail."""

    def playa_mask(self) -> Any:
        """2D bool array indicating flat playa lakebed."""

    def key_terrain_points(self) -> tuple[KeyTerrainFeature, ...]:
        """Key terrain points inside or bounding the sector."""

    def msr_lines(self) -> list[tuple[str, str, list[tuple[float, float]]]]:
        """MSR/trail polylines clipped to buffered sector: (designator, surface, pts_xy)."""

    def los_mask(
        self,
        observers_xy: Any,
        targets_xy: Any,
        obs_h: float = 2.5,
        tgt_h: float = 2.5,
        rf_clearance_m: float = 0.0,
    ) -> Any:
        """Return bool matrix shape (len(observers_xy), len(targets_xy))."""

    def sample_at(self, x: float, y: float) -> dict[str, float]:
        """Return scalar elev_m, slope_mean_deg, slope_p90_deg, tpi_m, road_dist_m at (x, y)."""
