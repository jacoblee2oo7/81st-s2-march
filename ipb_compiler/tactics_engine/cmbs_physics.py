"""Combat Mission: Black Sea (CMx2 v4.0) Tactical Physics & Deterministic Evaluators.

Encodes verified CMx2 v4.0 binary constants and pure deterministic models for:
  1. 4-Tier Asymmetric EW (0..3) & Multi-Channel C2 Graph (0x0050e1e0 / 0x0050e340 / 0x0050e440)
  2. 10-Tier NVG/Thermal Optics Matrix (DAT_00a9ba1c, 375-8,000 m) & Dual-Band Smoke Attenuation
  3. LWR / Shtora-1 & Arena APS Top-Attack Asymmetry
  4. Overwatch-vs-Bounding Movement Ratios (DAT_00a974c8: Advance / Assault / Dash)
  5. UAV 50 m Point-vs-Area Thermal Recon & 33% SHORAD Abort Threshold

All evaluators are pure, deterministic, side-effect-free, and sub-millisecond so they can be
invoked inside Phase 3 Wargames, Phase 4 Live Recompile (<1500 ms budget), and Micro-IV spotting.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ipb_compiler.tactics_engine.ab2_extracted_constants import (
    AB2_BINARY_CONSTANTS,
    AB2_DOCTRINE_NORMS,
    AB2_VEHICLE_METRICS,
)
from ipb_compiler.tactics_engine.mobility_grid import (
    DegradationState,
    MobilityClass,
    _SLOPE_P90_LIMITS_DEG,
    effective_mobility,
)

# ---------------------------------------------------------------------------
# 1. Verified CMx2 v4.0 Constants (Static REA Archive)
# ---------------------------------------------------------------------------

CMBS_EW_CONSTANTS: dict[str, Any] = {
    "source_addrs": ("0x0050e1e0", "0x0050e340", "0x0050e440"),
    "tiers": {
        0: {
            "label": "NONE",
            "blue_handheld_atak_reliability": 1.00,
            "blue_vehicle_fbcb2_reliability": 1.00,
            "blue_fm_voice_reliability": 1.00,
            "excalibur_gps_locked": False,
            "arty_cep_m": 4.0,
            "cff_delay_mult": 1.00,
            "radio_df_detect_prob_per_tick": 0.000,
        },
        1: {
            "label": "LIGHT_TACTICAL",
            "blue_handheld_atak_reliability": 0.55,
            "blue_vehicle_fbcb2_reliability": 0.75,
            "blue_fm_voice_reliability": 0.85,
            "excalibur_gps_locked": False,
            "arty_cep_m": 10.0,
            "cff_delay_mult": 1.35,
            "radio_df_detect_prob_per_tick": 0.012,
        },
        2: {
            "label": "MEDIUM_BTG_JAM",
            "blue_handheld_atak_reliability": 0.00,
            "blue_vehicle_fbcb2_reliability": 0.40,
            "blue_fm_voice_reliability": 0.55,
            "excalibur_gps_locked": True,
            "arty_cep_m": 45.0,
            "cff_delay_mult": 1.85,
            "radio_df_detect_prob_per_tick": 0.018,
        },
        3: {
            "label": "HEAVY_DIV_EW",
            "blue_handheld_atak_reliability": 0.00,
            "blue_vehicle_fbcb2_reliability": 0.15,
            "blue_fm_voice_reliability": 0.25,
            "excalibur_gps_locked": True,
            "arty_cep_m": 60.0,
            "cff_delay_mult": 2.50,
            "radio_df_detect_prob_per_tick": 0.023,
        },
    },
    "c2_channels_m": {
        "VOICE_CLOSE": 20.0,
        "VOICE_OPEN": 50.0,
        "CLOSE_VISUAL": 100.0,
        "DISTANT_VISUAL": 300.0,
        "RADIO_MAX": 5000.0,
    },
    "c2_channel_base_prob": {
        "VOICE_CLOSE": 0.95,
        "VOICE_OPEN": 0.85,
        "CLOSE_VISUAL": 0.72,
        "DISTANT_VISUAL": 0.18,
    },
    "opfor_radio_hop_prob_by_jam_tier": {
        0: 0.90,
        1: 0.68,
        2: 0.38,
        3: 0.18,
    },
}

# 10-Tier NVG / Thermal Optics LUT (DAT_00a9ba1c, 375 m -> 8,000 m)
@dataclass(frozen=True)
class OpticsTierSpec:
    tier: int
    code: str
    description: str
    max_range_m: float
    is_thermal: bool
    thermal_gen: int  # 0=optical/NVG, 1=1st-gen thermal, 2=2nd-gen FLIR, 3=3rd-gen cooled/UAS


CMBS_OPTICS_TIERS: tuple[OpticsTierSpec, ...] = (
    OpticsTierSpec(0, "NAKED_EYE_NIGHT", "Unaided night / degraded optical", 375.0, False, 0),
    OpticsTierSpec(1, "GEN1_NVG_ACTIVE_IR", "Legacy active IR / Gen-1 NVG", 600.0, False, 0),
    OpticsTierSpec(2, "GEN2_NVG_PERISCOPE", "Gen-2 NVG / basic armored periscope", 900.0, False, 0),
    OpticsTierSpec(3, "GEN3_NVG_ENVGB", "US Gen-3 NVG / ENVG-B dismount", 1200.0, False, 0),
    OpticsTierSpec(4, "RU_THERMAL_GEN1_APC", "1st-gen Russian APC/IFV thermal (BTR-80A/BMP-2)", 1500.0, True, 1),
    OpticsTierSpec(5, "THERMAL_GEN1_MID", "Mid 1st-gen thermal (BMP-3M/T-72B3) / Javelin baseline", 2500.0, True, 1),
    OpticsTierSpec(6, "RU_THERMAL_GEN1_MAX", "Upper 1st-gen thermal (T-90 Sosna-U / Kornet-M)", 3000.0, True, 1),
    OpticsTierSpec(7, "US_FLIR_GEN2_CLU", "US 2nd-gen FLIR / Javelin LWCLU / TOW ITAS", 4000.0, True, 2),
    OpticsTierSpec(8, "SCOUT_LRAS3_THERMAL", "Scout LRAS3 / 3rd-gen cooled FLIR / Orlan-10", 6000.0, True, 3),
    OpticsTierSpec(9, "UAS_EO_IR_MAX", "High-altitude EO/IR UAS thermal (Ghost-X)", 8000.0, True, 3),
)

CMBS_PLATFORM_OPTICS_TIER: dict[str, int] = {
    # Blue 81st MBCT (ISV)
    "MBCT_DISMOUNT_INF": 3,
    "M1301_ISV": 3,
    "ATGM_JAVELIN": 7,
    "ATGM_JAVELIN_BASE": 5,
    "ATGM_TOW": 7,
    "SCOUT_MFRC": 8,
    "BLUE_UAS_GHOSTX": 9,
    "HOW_M777A2": 2,
    "MTR_M120": 2,
    # OPFOR Vehicles & Systems
    "BRDM_2": 2,
    "BTR_80A": 4,
    "BTR_82": 4,
    "BMP_2": 4,
    "BMP_3M": 5,
    "T_72B3": 5,
    "T_90A": 6,
    "T_90M": 6,
    "BRM_3K": 6,
    "ATGM_KORNET": 6,
    "UAS_ZALA": 8,
    "UAS_ORLAN10": 8,
    "ADA_PANTSIR_S1": 7,
    "ADA_TOR_SA15": 7,
    "ADA_2S6M": 5,
    "ADA_IGLA_SA18": 2,
    "SPH_2S19M1": 2,
    "HOW_2A65": 1,
}

# Dual-Band Smoke Transmittance (multiplier on effective sighting range & spot prob)
CMBS_SMOKE_BANDS: dict[str, dict[str, float]] = {
    "NONE": {"optical_transmittance": 1.00, "thermal_transmittance": 1.00, "laser_transmittance": 1.00},
    "STANDARD_HC_OPTICAL": {"optical_transmittance": 0.08, "thermal_transmittance": 0.85, "laser_transmittance": 0.70},
    "MULTISPECTRAL_IR_AEROSOL": {"optical_transmittance": 0.05, "thermal_transmittance": 0.12, "laser_transmittance": 0.10},
}

# LWR / Shtora & Arena APS Constants
CMBS_APS_LWR_CONSTANTS: dict[str, Any] = {
    "lwr_equipped_platforms": frozenset({"T_90M", "T_90A", "BMP_3M", "T_72B3"}),
    "aps_equipped_platforms": frozenset({"T_90M", "T_90A", "BMP_3M", "T_72B3"}),
    "lwr_detection_prob": 0.92,
    "shtora_smoke_reaction_s": 1.8,
    "shtora_smoke_bloom_s": 3.0,
    "shtora_smoke_duration_s": 20.0,
    "lwr_reverse_displacement_m": 25.0,
    "lwr_reverse_speed_mps": 4.5,
    "lwr_laser_break_prob": 0.82,
    "arena_top_attack_bypass_prob": 0.95,
    "arena_top_attack_intercept_prob": 0.05,
    "arena_flat_intercept_prob": 0.65,
    "arena_flat_bypass_prob": 0.35,
}

# Overwatch-vs-Bounding Ratios (DAT_00a974c8)
CMBS_BOUNDING_RATIOS: dict[str, dict[str, float]] = {
    "ADVANCE": {
        "bounding_pct": 10.0,
        "overwatch_pct": 60.0,
        "reserve_support_pct": 30.0,
        "speed_multiplier": 0.35,
        "exposure_multiplier": 0.22,
    },
    "ASSAULT": {
        "bounding_pct": 15.0,
        "overwatch_pct": 50.0,
        "reserve_support_pct": 35.0,
        "speed_multiplier": 0.55,
        "exposure_multiplier": 0.38,
    },
    "DASH": {
        "bounding_pct": 100.0,
        "overwatch_pct": 0.0,
        "reserve_support_pct": 0.0,
        "speed_multiplier": 1.00,
        "exposure_multiplier": 1.00,
    },
}

# UAV 50m Point-vs-Area Recon & 33% SHORAD Abort Threshold
CMBS_UAV_SHORAD_CONSTANTS: dict[str, Any] = {
    "point_observe_radius_m": 50.0,
    "default_area_observe_radius_m": 350.0,
    "point_base_detect_prob": 0.86,
    "area_dilution_exponent": 0.72,
    "shorad_abort_threshold": 0.33,
    "shorad_tier_max_risk": {
        "PANTSIR_TOR": 0.58,
        "TUNGUSKA_MANPADS": 0.42,
        "MANPADS_ONLY": 0.24,
        "SUPPRESSED": 0.12,
    },
}


# ---------------------------------------------------------------------------
# 2. Structured Result Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EwEnvironmentResult:
    ew_tier: int
    tier_label: str
    blue_handheld_atak_reliability: float
    blue_vehicle_fbcb2_reliability: float
    blue_fm_voice_reliability: float
    excalibur_gps_locked: bool
    arty_cep_m: float
    cff_delay_mult: float
    radio_df_detect_prob_per_tick: float
    df_ticks_evaluated: int
    radio_df_cumulative_detect_prob: float
    expected_ticks_to_df: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class C2PropagationResult:
    separation_m: float
    hops: int
    los_to_hq: bool
    opfor_jam_tier: int
    radio_intact: bool
    active_channels: list[str]
    dominant_channel: str
    local_channel_prob: float
    radio_single_hop_prob: float
    radio_chain_prob: float
    p_share: float
    c2_fractured: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ThermalSpottingResult:
    observer_platform: str
    optics_tier: int
    optics_code: str
    is_thermal: bool
    base_max_range_m: float
    effective_max_range_m: float
    target_range_m: float
    smoke_type: str
    smoke_transmittance: float
    can_detect: bool
    spot_prob: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ThermalStandoffAudit:
    blue_atgm_platform: str
    blue_atgm_range_m: float
    blue_atgm_envelope_m: tuple[float, float]
    blue_uas_platform: str
    blue_uas_range_m: float
    red_platform: str
    red_range_m: float
    atgm_standoff_edge_m: float
    uas_standoff_edge_m: float
    optical_smoke_blue_transmittance: float
    ir_aerosol_smoke_blue_transmittance: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LwrApsResult:
    weapon_id: str
    target_platform: str
    attack_profile: str  # TOP_ATTACK | FLAT_DIRECT | LASER_GUIDED
    uses_laser: bool
    lwr_equipped: bool
    lwr_triggered: bool
    shtora_ir_smoke_popped: bool
    reverse_displacement_m: float
    laser_break_prob: float
    aps_equipped: bool
    aps_intercept_prob: float
    aps_bypass_prob: float
    net_terminal_penetration_prob: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BoundingPostureResult:
    posture: str
    bounding_pct: float
    overwatch_pct: float
    reserve_support_pct: float
    distance_km: float
    base_speed_kmh: float
    effective_speed_kmh: float
    transit_min: float
    corridor_df_exposure_pct: float
    simultaneous_exposed_force_pct: float
    effective_exposure_pct: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class UavReconResult:
    uas_platform: str
    optics_tier: int
    optics_max_range_m: float
    mode: str  # POINT | AREA
    observe_radius_m: float
    shorad_tier: str
    shorad_coverage_pct: float
    shorad_attrition_prob: float
    shorad_abort_threshold: float
    mission_aborted: bool
    raw_detect_prob: float
    effective_detect_prob: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ReaReactionParameters:
    """AB2 + CMBS REA-grounded dynamic reaction-time, detection, and mobility parameters."""

    opfor_jam_tier: int
    red_p_share: float
    red_c2_delay_min: float
    red_optics_detect_range_m: float
    red_uas_detect_range_m: float
    blue_bounding_posture: str
    blue_mounted_speed_kmh: float
    blue_ridge_speed_kmh: float
    blue_crag_speed_kmh: float
    red_response_posture: str
    red_wheeled_nominal_kmh: float
    red_wheeled_degraded_1_kmh: float
    red_wheeled_degraded_2_kmh: float
    red_wheeled_max_slope_deg: float
    red_tracked_nominal_kmh: float
    red_tracked_degraded_1_kmh: float
    red_tracked_degraded_2_kmh: float
    red_tracked_max_slope_deg: float
    rea_basis: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# 3. Pure Deterministic Evaluators
# ---------------------------------------------------------------------------

def evaluate_ew_environment(ew_tier: int, n_ticks: int = 30) -> EwEnvironmentResult:
    """Evaluate CMx2 v4.0 4-Tier Asymmetric EW (0..3) impact on Blue C2, GPS fires & DF risk."""
    tier = max(0, min(3, int(ew_tier)))
    spec = CMBS_EW_CONSTANTS["tiers"][tier]
    p_tick = float(spec["radio_df_detect_prob_per_tick"])
    ticks = max(1, int(n_ticks))
    cum_df = 1.0 - ((1.0 - p_tick) ** ticks) if p_tick > 0.0 else 0.0
    exp_ticks = round(1.0 / p_tick, 1) if p_tick > 0.0 else None

    return EwEnvironmentResult(
        ew_tier=tier,
        tier_label=str(spec["label"]),
        blue_handheld_atak_reliability=float(spec["blue_handheld_atak_reliability"]),
        blue_vehicle_fbcb2_reliability=float(spec["blue_vehicle_fbcb2_reliability"]),
        blue_fm_voice_reliability=float(spec["blue_fm_voice_reliability"]),
        excalibur_gps_locked=bool(spec["excalibur_gps_locked"]),
        arty_cep_m=float(spec["arty_cep_m"]),
        cff_delay_mult=float(spec["cff_delay_mult"]),
        radio_df_detect_prob_per_tick=p_tick,
        df_ticks_evaluated=ticks,
        radio_df_cumulative_detect_prob=round(cum_df, 3),
        expected_ticks_to_df=exp_ticks,
    )


def evaluate_opfor_c2_propagation(
    separation_m: float,
    hops: int = 2,
    los_to_hq: bool = True,
    opfor_jam_tier: int = 0,
    radio_intact: bool = True,
    buttoned_up: bool = True,
) -> C2PropagationResult:
    """Model CMx2 multi-channel OPFOR C2 graph (Voice 20/50m, Close Visual 100m, Radio Markov chain).

    Quantifies contact sharing P_share when BTR/BMP subunits separate >100m from platoon/company HQs
    and lose radio/EW protection.
    """
    sep = max(0.0, float(separation_m))
    h = max(1, int(hops))
    j_tier = max(0, min(3, int(opfor_jam_tier)))
    ch_d = CMBS_EW_CONSTANTS["c2_channels_m"]
    ch_p = CMBS_EW_CONSTANTS["c2_channel_base_prob"]

    active_channels: list[str] = []
    local_prob = 0.0
    if sep <= ch_d["VOICE_CLOSE"]:
        active_channels.append("VOICE_CLOSE")
        local_prob = max(local_prob, ch_p["VOICE_CLOSE"])
    elif sep <= ch_d["VOICE_OPEN"]:
        active_channels.append("VOICE_OPEN")
        local_prob = max(local_prob, ch_p["VOICE_OPEN"])

    if los_to_hq and sep <= ch_d["CLOSE_VISUAL"]:
        active_channels.append("CLOSE_VISUAL")
        local_prob = max(local_prob, ch_p["CLOSE_VISUAL"])
    elif los_to_hq and sep <= ch_d["DISTANT_VISUAL"]:
        active_channels.append("DISTANT_VISUAL")
        local_prob = max(local_prob, ch_p["DISTANT_VISUAL"])

    if radio_intact and sep <= ch_d["RADIO_MAX"]:
        base_hop = float(CMBS_EW_CONSTANTS["opfor_radio_hop_prob_by_jam_tier"][j_tier])
        if buttoned_up and j_tier > 0:
            base_hop = max(0.05, base_hop - 0.04)
        radio_hop = round(base_hop, 3)
        radio_chain = round(radio_hop ** h, 3)
        if radio_chain > 0.0:
            active_channels.append("RADIO_MARKOV")
    else:
        radio_hop = 0.0
        radio_chain = 0.0

    p_share = round(1.0 - (1.0 - local_prob) * (1.0 - radio_chain), 3)
    if local_prob >= radio_chain and local_prob > 0.0:
        dom = active_channels[0]
    elif radio_chain > 0.0:
        dom = "RADIO_MARKOV"
    else:
        dom = "NONE_ISOLATED"

    return C2PropagationResult(
        separation_m=round(sep, 1),
        hops=h,
        los_to_hq=bool(los_to_hq),
        opfor_jam_tier=j_tier,
        radio_intact=bool(radio_intact),
        active_channels=active_channels,
        dominant_channel=dom,
        local_channel_prob=round(local_prob, 3),
        radio_single_hop_prob=radio_hop,
        radio_chain_prob=radio_chain,
        p_share=p_share,
        c2_fractured=(p_share < 0.35),
    )


def get_optics_tier(platform_id: str) -> OpticsTierSpec:
    """Return verified CMx2 v4.0 10-tier optics specification for a platform or vehicle_id."""
    key = str(platform_id).upper()
    tier_idx = CMBS_PLATFORM_OPTICS_TIER.get(key, 3)
    return CMBS_OPTICS_TIERS[max(0, min(9, tier_idx))]


def get_thermal_max_range_m(platform_id: str, smoke_type: str = "NONE", is_night: bool = False) -> float:
    """Fast scalar helper returning effective optics/thermal spotting range in meters (for Micro-IV/spotting)."""
    spec = get_optics_tier(platform_id)
    band = CMBS_SMOKE_BANDS.get(str(smoke_type).upper(), CMBS_SMOKE_BANDS["NONE"])
    trans = band["thermal_transmittance"] if spec.is_thermal else band["optical_transmittance"]
    night_mult = 1.0 if (spec.is_thermal or not is_night) else (0.85 if spec.tier >= 2 else 0.55)
    return round(spec.max_range_m * trans * night_mult, 1)


def evaluate_thermal_spotting(
    observer_platform: str,
    target_range_m: float,
    smoke_type: str = "NONE",
    target_concealment: float = 0.0,
    is_night: bool = False,
) -> ThermalSpottingResult:
    """Evaluate 10-tier CMx2 optics/thermal spotting probability under optical vs IR smoke."""
    spec = get_optics_tier(observer_platform)
    s_key = str(smoke_type).upper()
    band = CMBS_SMOKE_BANDS.get(s_key, CMBS_SMOKE_BANDS["NONE"])
    trans = band["thermal_transmittance"] if spec.is_thermal else band["optical_transmittance"]
    night_mult = 1.0 if (spec.is_thermal or not is_night) else (0.85 if spec.tier >= 2 else 0.55)
    eff_max = round(spec.max_range_m * trans * night_mult, 1)

    rng = max(0.0, float(target_range_m))
    conc = max(0.0, min(1.0, float(target_concealment)))
    if eff_max <= 0.0 or rng > eff_max:
        can_det = False
        prob = 0.0
    else:
        can_det = True
        rng_ratio = rng / eff_max
        base_p = 0.95 - 0.60 * (rng_ratio ** 1.35)
        thermal_pen = 0.40 if spec.is_thermal else 0.72
        prob = max(0.01, min(0.95, base_p * (1.0 - thermal_pen * conc) * max(0.15, trans ** 0.5)))

    return ThermalSpottingResult(
        observer_platform=str(observer_platform),
        optics_tier=spec.tier,
        optics_code=spec.code,
        is_thermal=spec.is_thermal,
        base_max_range_m=spec.max_range_m,
        effective_max_range_m=eff_max,
        target_range_m=round(rng, 1),
        smoke_type=s_key,
        smoke_transmittance=round(trans, 3),
        can_detect=can_det,
        spot_prob=round(prob, 3),
    )


def evaluate_thermal_standoff(
    blue_atgm_platform: str = "ATGM_JAVELIN",
    red_platform: str = "BTR_80A",
    blue_uas_platform: str = "BLUE_UAS_GHOSTX",
) -> ThermalStandoffAudit:
    """Compare Blue Javelin CLU / Ghost-X thermal envelope against opposing OPFOR vehicle thermals."""
    b_atgm = get_optics_tier(blue_atgm_platform)
    b_uas = get_optics_tier(blue_uas_platform)
    r_spec = get_optics_tier(red_platform)
    b_base = get_optics_tier("ATGM_JAVELIN_BASE")

    hc = CMBS_SMOKE_BANDS["STANDARD_HC_OPTICAL"]
    ir = CMBS_SMOKE_BANDS["MULTISPECTRAL_IR_AEROSOL"]

    return ThermalStandoffAudit(
        blue_atgm_platform=blue_atgm_platform,
        blue_atgm_range_m=b_atgm.max_range_m,
        blue_atgm_envelope_m=(b_base.max_range_m, b_atgm.max_range_m),
        blue_uas_platform=blue_uas_platform,
        blue_uas_range_m=b_uas.max_range_m,
        red_platform=red_platform,
        red_range_m=r_spec.max_range_m,
        atgm_standoff_edge_m=round(b_atgm.max_range_m - r_spec.max_range_m, 1),
        uas_standoff_edge_m=round(b_uas.max_range_m - r_spec.max_range_m, 1),
        optical_smoke_blue_transmittance=hc["thermal_transmittance"],
        ir_aerosol_smoke_blue_transmittance=ir["thermal_transmittance"],
    )


def evaluate_lwr_aps_engagement(
    weapon_id: str,
    target_platform: str,
    attack_profile: str | None = None,
    aps_equipped: bool | None = None,
) -> LwrApsResult:
    """Evaluate LWR/Shtora auto-smoke+reverse reaction and Arena APS top-attack vs flat-trajectory bypass."""
    w_key = str(weapon_id).upper()
    t_key = str(target_platform).upper()
    cfg = CMBS_APS_LWR_CONSTANTS

    if attack_profile is None:
        if "JAVELIN" in w_key:
            prof = "TOP_ATTACK"
        elif any(k in w_key for k in ("LASER", "COPPERHEAD", "KORNET", "HELLFIRE", "LG")):
            prof = "LASER_GUIDED"
        else:
            prof = "FLAT_DIRECT"
    else:
        prof = str(attack_profile).upper()

    uses_laser = prof == "LASER_GUIDED"
    lwr_eq = t_key in cfg["lwr_equipped_platforms"]
    aps_eq = (t_key in cfg["aps_equipped_platforms"]) if aps_equipped is None else bool(aps_equipped)

    lwr_trig = bool(lwr_eq and uses_laser)
    smoke_pop = lwr_trig
    rev_m = float(cfg["lwr_reverse_displacement_m"]) if lwr_trig else 0.0
    break_p = float(cfg["lwr_laser_break_prob"]) if lwr_trig else 0.0

    if not aps_eq:
        intercept_p = 0.0
        bypass_p = 1.0
    elif prof == "TOP_ATTACK":
        intercept_p = float(cfg["arena_top_attack_intercept_prob"])
        bypass_p = float(cfg["arena_top_attack_bypass_prob"])
    else:
        intercept_p = float(cfg["arena_flat_intercept_prob"])
        bypass_p = float(cfg["arena_flat_bypass_prob"])

    net_pen = round((1.0 - break_p) * bypass_p, 3)

    return LwrApsResult(
        weapon_id=w_key,
        target_platform=t_key,
        attack_profile=prof,
        uses_laser=uses_laser,
        lwr_equipped=lwr_eq,
        lwr_triggered=lwr_trig,
        shtora_ir_smoke_popped=smoke_pop,
        reverse_displacement_m=rev_m,
        laser_break_prob=round(break_p, 3),
        aps_equipped=aps_eq,
        aps_intercept_prob=round(intercept_p, 3),
        aps_bypass_prob=round(bypass_p, 3),
        net_terminal_penetration_prob=net_pen,
    )


def evaluate_bounding_posture(
    posture: str,
    distance_km: float,
    base_speed_kmh: float,
    corridor_df_exposure_pct: float = 0.0,
) -> BoundingPostureResult:
    """Compute realistic transit time and simultaneous exposure using CMx2 DAT_00a974c8 bounding ratios."""
    p_key = str(posture).upper()
    if p_key not in CMBS_BOUNDING_RATIOS:
        raise ValueError(f"Unknown CMBS posture '{posture}'; expected one of {tuple(CMBS_BOUNDING_RATIOS)}")
    spec = CMBS_BOUNDING_RATIOS[p_key]
    dist = max(0.0, float(distance_km))
    spd = max(0.5, float(base_speed_kmh))
    df_pct = round(max(0.0, min(100.0, float(corridor_df_exposure_pct))), 1)

    eff_spd = round(spd * spec["speed_multiplier"], 2)
    t_min = round((dist / eff_spd) * 60.0, 1) if dist > 0.0 else 0.0
    sim_exp = round(spec["bounding_pct"] * (df_pct / 100.0), 2)
    eff_exp = round(df_pct * spec["exposure_multiplier"], 1)

    return BoundingPostureResult(
        posture=p_key,
        bounding_pct=spec["bounding_pct"],
        overwatch_pct=spec["overwatch_pct"],
        reserve_support_pct=spec["reserve_support_pct"],
        distance_km=round(dist, 2),
        base_speed_kmh=round(spd, 1),
        effective_speed_kmh=eff_spd,
        transit_min=t_min,
        corridor_df_exposure_pct=round(df_pct, 1),
        simultaneous_exposed_force_pct=sim_exp,
        effective_exposure_pct=eff_exp,
    )


def evaluate_overwatch_bounding_matrix(
    distance_km: float,
    base_speed_kmh: float,
    corridor_df_exposure_pct: float = 0.0,
) -> dict[str, BoundingPostureResult]:
    """Return Advance / Assault / Dash bounding-vs-overwatch posture comparison for a route."""
    return {
        p: evaluate_bounding_posture(p, distance_km, base_speed_kmh, corridor_df_exposure_pct)
        for p in ("ADVANCE", "ASSAULT", "DASH")
    }


def evaluate_uav_recon_mission(
    uas_platform: str = "BLUE_UAS_GHOSTX",
    mode: str = "POINT",
    observe_radius_m: float | None = None,
    shorad_coverage_pct: float = 0.0,
    shorad_tier: str = "PANTSIR_TOR",
    target_concealment: float = 0.25,
    smoke_type: str = "NONE",
    shorad_suppressed: bool = False,
) -> UavReconResult:
    """Evaluate CMx2 UAV 50m point-vs-area thermal recon detection and 33% SHORAD abort threshold."""
    cfg = CMBS_UAV_SHORAD_CONSTANTS
    spec = get_optics_tier(uas_platform)
    m_key = str(mode).upper()
    if m_key not in ("POINT", "AREA"):
        raise ValueError(f"Unknown UAV recon mode '{mode}'; expected 'POINT' or 'AREA'")

    if observe_radius_m is None:
        rad_m = float(cfg["point_observe_radius_m"] if m_key == "POINT" else cfg["default_area_observe_radius_m"])
    else:
        rad_m = max(10.0, float(observe_radius_m))

    base_p = float(cfg["point_base_detect_prob"])
    if rad_m <= float(cfg["point_observe_radius_m"]):
        dilution = 1.0
    else:
        dilution = (float(cfg["point_observe_radius_m"]) / rad_m) ** float(cfg["area_dilution_exponent"])

    s_key = str(smoke_type).upper()
    band = CMBS_SMOKE_BANDS.get(s_key, CMBS_SMOKE_BANDS["NONE"])
    trans = band["thermal_transmittance"] if spec.is_thermal else band["optical_transmittance"]
    conc = max(0.0, min(1.0, float(target_concealment)))
    raw_det = round(max(0.01, min(0.95, base_p * dilution * (1.0 - 0.35 * conc) * trans)), 3)

    t_key = "SUPPRESSED" if shorad_suppressed else str(shorad_tier).upper()
    max_risk = float(cfg["shorad_tier_max_risk"].get(t_key, 0.42))
    cov = max(0.0, min(100.0, float(shorad_coverage_pct)))
    if cov <= 0.0:
        attr_prob = 0.0
    else:
        attr_prob = round(min(0.95, max_risk * (0.35 + 0.65 * (cov / 100.0))), 3)

    abort_thresh = float(cfg["shorad_abort_threshold"])
    aborted = attr_prob >= abort_thresh
    eff_det = 0.0 if aborted else raw_det

    return UavReconResult(
        uas_platform=str(uas_platform),
        optics_tier=spec.tier,
        optics_max_range_m=spec.max_range_m,
        mode=m_key,
        observe_radius_m=round(rad_m, 1),
        shorad_tier=t_key,
        shorad_coverage_pct=round(cov, 1),
        shorad_attrition_prob=attr_prob,
        shorad_abort_threshold=abort_thresh,
        mission_aborted=aborted,
        raw_detect_prob=raw_det,
        effective_detect_prob=eff_det,
    )


def compute_rea_reaction_parameters(
    ew_alive: bool = True,
    toc_alive: bool = True,
    red_recon_platform: str = "BRM_3K",
    uas_platform: str = "UAS_ORLAN10",
    blue_posture: str = "ASSAULT",
    red_posture: str = "DASH",
    blue_isv_dash_kmh: float = 42.0,
) -> ReaReactionParameters:
    """Derive Red C2 reaction delay, detection horizons & mobility speeds directly from AB2 + CMBS REA."""
    b_post = str(blue_posture).upper()
    r_post = str(red_posture).upper()
    if b_post not in CMBS_BOUNDING_RATIOS:
        raise ValueError(f"Unknown blue_posture '{blue_posture}'")
    if r_post not in CMBS_BOUNDING_RATIOS:
        raise ValueError(f"Unknown red_posture '{red_posture}'")

    # 1. AB2 USSR Command Delay (30 s) & HQ Radius (1,500 m) + CMBS Radio Markov P_share
    ussr_norms = AB2_DOCTRINE_NORMS["USSR"]
    cmd_delay_s = float(ussr_norms["command_delay_s"])
    hq_rad_veh_m = float(ussr_norms["hq_radius_vehicle_m"])
    hq_rad_inf_m = float(ussr_norms["hq_radius_infantry_m"])
    reveal_hard_m = float(AB2_BINARY_CONSTANTS["proximity_reveal_hard_m"])
    reveal_los_m = float(AB2_BINARY_CONSTANTS["proximity_reveal_los_m"])
    recon_delay_max_s = float(AB2_BINARY_CONSTANTS["recon_delay_bounds_s"][1])
    std_delay_max_s = float(AB2_BINARY_CONSTANTS["std_delay_bounds_s"][1])

    jam_tier = 0 if (ew_alive and toc_alive) else (1 if toc_alive else 2)
    # 2-hop BTG chain (OP/Recon Co -> BTG TOC -> Reserve CAR/MRC) outside 1,500 m AB2 HQ vehicle radius
    c2_prop = evaluate_opfor_c2_propagation(
        separation_m=hq_rad_veh_m + 1000.0,
        hops=2,
        los_to_hq=False,
        opfor_jam_tier=jam_tier,
        radio_intact=toc_alive,
    )
    cmd_cycle_min = cmd_delay_s / 60.0  # 0.5 min
    spot_confirm_min = ((recon_delay_max_s + std_delay_max_s) / 60.0) * 6.0  # ~0.9 min confirm cycle
    red_c2_delay = round(
        min(22.0, (cmd_cycle_min * 18.0) / max(0.42, c2_prop.p_share) + spot_confirm_min),
        1,
    )

    # 2. CMBS 10-Tier Optics (DAT_00a9ba1c) Early-Detection Horizons
    recon_optics_m = float(get_optics_tier(red_recon_platform).max_range_m)
    uas_optics_m = float(get_optics_tier(uas_platform).max_range_m)

    # 3. CMBS Overwatch-vs-Bounding (DAT_00a974c8) & AB2 4-Class Mobility Degradation (0x5a83b0 / 0x5b2d30)
    blue_mult = float(CMBS_BOUNDING_RATIOS[b_post]["speed_multiplier"])
    red_mult = float(CMBS_BOUNDING_RATIOS[r_post]["speed_multiplier"])
    blue_mounted_kmh = round(float(blue_isv_dash_kmh) * blue_mult, 2)

    wh_base_kmh = float(AB2_VEHICLE_METRICS["BTR-80"]["offroad_mob"]) * 0.45 * red_mult  # 31.5 km/h @ DASH
    tr_base_kmh = float(AB2_VEHICLE_METRICS["BMP-3"]["offroad_mob"]) * 0.42 * red_mult  # 35.7 km/h @ DASH

    wh_nom = round(effective_mobility(wh_base_kmh, DegradationState.NOMINAL), 2)
    wh_d1 = round(effective_mobility(wh_base_kmh, DegradationState.DEGRADED_1), 2)
    wh_d2 = round(effective_mobility(wh_base_kmh, DegradationState.DEGRADED_2), 2)

    tr_nom = round(effective_mobility(tr_base_kmh, DegradationState.NOMINAL), 2)
    tr_d1 = round(effective_mobility(tr_base_kmh, DegradationState.DEGRADED_1), 2)
    tr_d2 = round(effective_mobility(tr_base_kmh, DegradationState.DEGRADED_2), 2)

    rea_basis: dict[str, Any] = {
        "ab2_ussr_cmd_delay_s": cmd_delay_s,
        "ab2_hq_radius_inf_m": hq_rad_inf_m,
        "ab2_hq_radius_veh_m": hq_rad_veh_m,
        "ab2_reveal_hard_m": reveal_hard_m,
        "ab2_reveal_los_m": reveal_los_m,
        "ab2_wheeled_p90_limit_deg": float(_SLOPE_P90_LIMITS_DEG[MobilityClass.WHEELED]),
        "ab2_tracked_p90_limit_deg": float(_SLOPE_P90_LIMITS_DEG[MobilityClass.TRACKED]),
        "ab2_dismount_p90_limit_deg": float(_SLOPE_P90_LIMITS_DEG[MobilityClass.DISMOUNTED_INF]),
        "ab2_degradation_factors": [
            DegradationState.NOMINAL.factor,
            DegradationState.DEGRADED_1.factor,
            DegradationState.DEGRADED_2.factor,
        ],
        "cmbs_opfor_p_share": c2_prop.p_share,
        "cmbs_opfor_jam_tier": jam_tier,
        "cmbs_recon_optics_m": recon_optics_m,
        "cmbs_uas_optics_m": uas_optics_m,
        "cmbs_blue_posture": b_post,
        "cmbs_blue_posture_mult": blue_mult,
        "cmbs_red_posture": r_post,
        "cmbs_red_posture_mult": red_mult,
    }

    return ReaReactionParameters(
        opfor_jam_tier=jam_tier,
        red_p_share=c2_prop.p_share,
        red_c2_delay_min=red_c2_delay,
        red_optics_detect_range_m=recon_optics_m,
        red_uas_detect_range_m=uas_optics_m,
        blue_bounding_posture=b_post,
        blue_mounted_speed_kmh=blue_mounted_kmh,
        blue_ridge_speed_kmh=5.2,
        blue_crag_speed_kmh=4.2,
        red_response_posture=r_post,
        red_wheeled_nominal_kmh=wh_nom,
        red_wheeled_degraded_1_kmh=wh_d1,
        red_wheeled_degraded_2_kmh=wh_d2,
        red_wheeled_max_slope_deg=18.0,
        red_tracked_nominal_kmh=tr_nom,
        red_tracked_degraded_1_kmh=tr_d1,
        red_tracked_degraded_2_kmh=tr_d2,
        red_tracked_max_slope_deg=25.0,
        rea_basis=rea_basis,
    )


def build_cmbs_wargame_audit(
    red_unit_id: str,
    bypass_length_km: float,
    bypass_transit_min: float,
    bypass_df_exposure_pct: float,
    frontal_df_exposure_pct: float,
    frontal_ada_exposure_pct: float,
    active_ew_tier: int = 2,
    red_primary_vehicle: str | None = None,
    red_armor_vehicle: str = "T_90M",
    opfor_subunit_dispersion_m: float = 220.0,
    catk_distance_km: float = 11.5,
    catk_base_speed_kmh: float = 28.0,
) -> dict[str, Any]:
    """Assemble the complete JSON-serializable CMx2 v4.0 tactical audit block for WargameReport."""
    if red_primary_vehicle is None:
        r_up = str(red_unit_id).upper()
        if "111" in r_up or "IFV" in r_up:
            red_primary_vehicle = "BMP_3M"
        elif "24" in r_up or "TANK" in r_up:
            red_primary_vehicle = "T_90M"
        elif "12" in r_up or "MTZD" in r_up:
            red_primary_vehicle = "BTR_82"
        else:
            red_primary_vehicle = "BTR_80A"

    # 1. 4-Tier EW & Multi-Channel C2 Graph (EW Tier 2 Active vs EW 0 Suppressed)
    ew_active = evaluate_ew_environment(active_ew_tier, n_ticks=30)
    ew_suppressed = evaluate_ew_environment(0, n_ticks=30)
    opfor_c2_intact = evaluate_opfor_c2_propagation(
        separation_m=opfor_subunit_dispersion_m,
        hops=2,
        los_to_hq=True,
        opfor_jam_tier=0,
        radio_intact=True,
    )
    opfor_c2_jammed = evaluate_opfor_c2_propagation(
        separation_m=opfor_subunit_dispersion_m,
        hops=2,
        los_to_hq=True,
        opfor_jam_tier=2,
        radio_intact=True,
    )
    opfor_c2_close_fallback = evaluate_opfor_c2_propagation(
        separation_m=80.0,
        hops=2,
        los_to_hq=True,
        opfor_jam_tier=2,
        radio_intact=True,
    )

    # 2. 10-Tier Thermal Standoff + Dual-Band Smoke
    thermal = evaluate_thermal_standoff(
        blue_atgm_platform="ATGM_JAVELIN",
        red_platform=red_primary_vehicle,
        blue_uas_platform="BLUE_UAS_GHOSTX",
    )
    jav_spot_3km = evaluate_thermal_spotting("ATGM_JAVELIN", 3000.0, smoke_type="NONE")
    jav_spot_hc = evaluate_thermal_spotting("ATGM_JAVELIN", 2500.0, smoke_type="STANDARD_HC_OPTICAL")
    red_spot_3km = evaluate_thermal_spotting(red_primary_vehicle, 3000.0, smoke_type="NONE")

    # 3. LWR/Shtora & Arena APS Top-Attack Asymmetry
    jav_top = evaluate_lwr_aps_engagement("ATGM_JAVELIN", red_armor_vehicle, attack_profile="TOP_ATTACK")
    flat_at = evaluate_lwr_aps_engagement("ATGM_TOW", red_armor_vehicle, attack_profile="FLAT_DIRECT")
    laser_at = evaluate_lwr_aps_engagement("LASER_DESIGNATED_ATGM", red_armor_vehicle, attack_profile="LASER_GUIDED")

    # 4. Overwatch-vs-Bounding Tempo (Blue ISV Bypass vs Red Tank CATK)
    blue_avg_spd = round((bypass_length_km / max(0.05, bypass_transit_min / 60.0)), 1) if bypass_length_km > 0 else 18.0
    blue_bounding = {
        k: v.to_dict()
        for k, v in evaluate_overwatch_bounding_matrix(
            distance_km=bypass_length_km,
            base_speed_kmh=blue_avg_spd,
            corridor_df_exposure_pct=bypass_df_exposure_pct,
        ).items()
    }
    red_catk_bounding = {
        k: v.to_dict()
        for k, v in evaluate_overwatch_bounding_matrix(
            distance_km=catk_distance_km,
            base_speed_kmh=catk_base_speed_kmh,
            corridor_df_exposure_pct=max(12.0, min(65.0, frontal_df_exposure_pct * 0.65)),
        ).items()
    }

    # 5. UAV 50m Point vs Area Thermal Recon & 33% SHORAD Abort Threshold
    shorad_tier = "MANPADS_ONLY" if "12" in str(red_unit_id).upper() else "PANTSIR_TOR"
    uav_point_active = evaluate_uav_recon_mission(
        uas_platform="BLUE_UAS_GHOSTX",
        mode="POINT",
        shorad_coverage_pct=frontal_ada_exposure_pct,
        shorad_tier=shorad_tier,
        shorad_suppressed=False,
    )
    uav_area_active = evaluate_uav_recon_mission(
        uas_platform="BLUE_UAS_GHOSTX",
        mode="AREA",
        shorad_coverage_pct=frontal_ada_exposure_pct,
        shorad_tier=shorad_tier,
        shorad_suppressed=False,
    )
    uav_point_sead = evaluate_uav_recon_mission(
        uas_platform="BLUE_UAS_GHOSTX",
        mode="POINT",
        shorad_coverage_pct=frontal_ada_exposure_pct,
        shorad_tier=shorad_tier,
        shorad_suppressed=True,
    )
    opfor_orlan_point = evaluate_uav_recon_mission(
        uas_platform="UAS_ORLAN10",
        mode="POINT",
        shorad_coverage_pct=25.0,
        shorad_tier="MANPADS_ONLY",
        shorad_suppressed=False,
    )

    return {
        "model_version": "CMx2_v4.0",
        "ew_c2_delta": {
            "ew_active": ew_active.to_dict(),
            "ew_suppressed": ew_suppressed.to_dict(),
            "atak_restored_delta": round(
                ew_suppressed.blue_handheld_atak_reliability - ew_active.blue_handheld_atak_reliability, 2
            ),
            "fbcb2_restored_delta": round(
                ew_suppressed.blue_vehicle_fbcb2_reliability - ew_active.blue_vehicle_fbcb2_reliability, 2
            ),
            "excalibur_unlocked_by_ew_kill": bool(
                ew_active.excalibur_gps_locked and not ew_suppressed.excalibur_gps_locked
            ),
            "opfor_dispersed_c2_intact": opfor_c2_intact.to_dict(),
            "opfor_dispersed_c2_jammed": opfor_c2_jammed.to_dict(),
            "opfor_close_visual_fallback": opfor_c2_close_fallback.to_dict(),
            "opfor_p_share_collapse": round(opfor_c2_intact.p_share - opfor_c2_jammed.p_share, 3),
        },
        "thermal_standoff": {
            "summary": thermal.to_dict(),
            "javelin_3km_spot": jav_spot_3km.to_dict(),
            "javelin_hc_smoke_spot": jav_spot_hc.to_dict(),
            "red_3km_spot": red_spot_3km.to_dict(),
        },
        "lwr_aps_asymmetry": {
            "target_armor": red_armor_vehicle,
            "javelin_top_attack": jav_top.to_dict(),
            "flat_trajectory_at": flat_at.to_dict(),
            "laser_guided_at": laser_at.to_dict(),
            "top_attack_vs_flat_bypass_gain": round(jav_top.aps_bypass_prob - flat_at.aps_bypass_prob, 2),
        },
        "overwatch_bounding": {
            "blue_bypass_infiltration": blue_bounding,
            "red_counterattack_bound": red_catk_bounding,
        },
        "uav_shorad": {
            "shorad_abort_threshold": CMBS_UAV_SHORAD_CONSTANTS["shorad_abort_threshold"],
            "blue_point_50m_active_shorad": uav_point_active.to_dict(),
            "blue_area_350m_active_shorad": uav_area_active.to_dict(),
            "blue_point_50m_post_sead": uav_point_sead.to_dict(),
            "opfor_orlan_50m_point": opfor_orlan_point.to_dict(),
        },
    }


__all__ = [
    "CMBS_APS_LWR_CONSTANTS",
    "CMBS_BOUNDING_RATIOS",
    "CMBS_EW_CONSTANTS",
    "CMBS_OPTICS_TIERS",
    "CMBS_PLATFORM_OPTICS_TIER",
    "CMBS_SMOKE_BANDS",
    "CMBS_UAV_SHORAD_CONSTANTS",
    "BoundingPostureResult",
    "C2PropagationResult",
    "EwEnvironmentResult",
    "LwrApsResult",
    "OpticsTierSpec",
    "ReaReactionParameters",
    "ThermalSpottingResult",
    "ThermalStandoffAudit",
    "UavReconResult",
    "build_cmbs_wargame_audit",
    "compute_rea_reaction_parameters",
    "evaluate_bounding_posture",
    "evaluate_ew_environment",
    "evaluate_lwr_aps_engagement",
    "evaluate_opfor_c2_propagation",
    "evaluate_overwatch_bounding_matrix",
    "evaluate_thermal_spotting",
    "evaluate_thermal_standoff",
    "evaluate_uav_recon_mission",
    "get_optics_tier",
    "get_thermal_max_range_m",
]
