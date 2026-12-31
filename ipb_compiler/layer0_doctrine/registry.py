"""Layer 0 Doctrine Registry & Open/Closed L0a+L0b+L0c Rule Composer."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ipb_compiler.contracts import (
    AdaptationPhase,
    BDEProfile,
    CALLPriorRule,
    ContactForm,
    DOCTEMPEdge,
    DOCTEMPRole,
    DOCTEMPSpec,
    DSMTrigger,
    EffectiveRuleRecord,
    EffectiveRuleSet,
    ForceProfileId,
    MBCTDeltaRule,
    PrepState,
    RoleTrait,
    ZoneBand,
)

DATA_DIR = Path(__file__).resolve().parent / "data"


class DoctrineRegistry:
    """Loads pure Layer-0a doctrine graphs, BDE profiles, L0b CALL priors, and L0c MBCT deltas."""

    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.data_dir = Path(data_dir)
        self.bde_profiles: dict[ForceProfileId, BDEProfile] = self._load_bde_profiles()
        self.doctemps: dict[str, DOCTEMPSpec] = self._load_doctemps()
        self.call_priors: tuple[CALLPriorRule, ...] = self._load_call_priors()
        self.mbct_deltas: tuple[MBCTDeltaRule, ...] = self._load_mbct_deltas()

    def _load_bde_profiles(self) -> dict[ForceProfileId, BDEProfile]:
        raw = json.loads((self.data_dir / "bde_profiles.json").read_text())
        out: dict[ForceProfileId, BDEProfile] = {}
        for k, v in raw.items():
            fid = ForceProfileId(k)
            out[fid] = BDEProfile(
                id=fid,
                label=v["label"],
                faction=v["faction"],
                max_slope_deg=float(v["max_slope_deg"]),
                dismount_slope_deg=float(v["dismount_slope_deg"]),
                max_road_tether_m=(float(v["max_road_tether_m"]) if v["max_road_tether_m"] is not None else None),
                df_range_m=float(v["df_range_m"]),
                if_range_m=float(v["if_range_m"]),
                ada_radius_m=float(v["ada_radius_m"]),
                recon_range_m=float(v["recon_range_m"]),
                ew_range_m=float(v["ew_range_m"]),
                road_speed_kmh=float(v["road_speed_kmh"]),
                offroad_speed_kmh=float(v["offroad_speed_kmh"]),
                dismount_standoff_m=float(v["dismount_standoff_m"]),
                frontage_km=float(v["frontage_km"]),
                depth_km=float(v["depth_km"]),
                systems=dict(v.get("systems", {})),
            )
        return out

    def _load_doctemps(self) -> dict[str, DOCTEMPSpec]:
        out: dict[str, DOCTEMPSpec] = {}
        for p in sorted((self.data_dir / "doctemps").glob("*.json")):
            v = json.loads(p.read_text())
            roles = tuple(
                DOCTEMPRole(
                    id=r["id"],
                    label=r["label"],
                    echelon=r["echelon"],
                    functional_group=r["functional_group"],
                    contact_forms=tuple(ContactForm(cf) for cf in r["contact_forms"]),
                    traits=tuple(RoleTrait(tr) for tr in r["traits"]),
                    zone_band=ZoneBand(**r["zone_band"]),
                    prefer_tpi=r.get("prefer_tpi", "any"),
                    min_separation_m=float(r.get("min_separation_m", 700.0)),
                    depends_on=tuple(r.get("depends_on", [])),
                    preferred_system_key=r.get("preferred_system_key", ""),
                    description=r.get("description", ""),
                )
                for r in v["roles"]
            )
            self._validate_dag(v["id"], roles)
            spec = DOCTEMPSpec(
                id=v["id"],
                name=v["name"],
                category=v["category"],
                subtype=v["subtype"],
                doctrine_ref=v["doctrine_ref"],
                frontage_norm_km=float(v["frontage_norm_km"]),
                depth_norm_km=float(v["depth_norm_km"]),
                default_feba_frac=float(v.get("default_feba_frac", 0.45)),
                prep_state_modifiers={k: dict(m) for k, m in v["prep_state_modifiers"].items()},
                roles=roles,
                edges=tuple(DOCTEMPEdge(**e) for e in v.get("edges", [])),
                dsm_triggers=tuple(DSMTrigger(**d) for d in v.get("dsm_triggers", [])),
            )
            out[spec.id] = spec
        return out

    @staticmethod
    def _validate_dag(doctemp_id: str, roles: tuple[DOCTEMPRole, ...]) -> None:
        seen: set[str] = set()
        role_ids = {r.id for r in roles}
        for r in roles:
            for dep in r.depends_on:
                if dep not in role_ids:
                    raise ValueError(f"{doctemp_id}: role {r.id} depends on unknown role {dep}")
                if dep not in seen:
                    raise ValueError(
                        f"{doctemp_id}: role {r.id} listed before dependency {dep}; keep roles topologically sorted"
                    )
            seen.add(r.id)

    def _load_call_priors(self) -> tuple[CALLPriorRule, ...]:
        raw = json.loads((self.data_dir / "call_priors" / "ntc_11acr_call_priors.json").read_text())
        return tuple(CALLPriorRule(**r) for r in raw)

    def _load_mbct_deltas(self) -> tuple[MBCTDeltaRule, ...]:
        raw = json.loads((self.data_dir / "call_priors" / "mbct_isv_ntc_delta.json").read_text())
        return tuple(MBCTDeltaRule(**r) for r in raw)

    def list_doctemp_ids(self) -> list[str]:
        return sorted(self.doctemps.keys())

    def get_doctemp(self, doctemp_id: str) -> DOCTEMPSpec:
        if doctemp_id not in self.doctemps:
            raise KeyError(f"Unknown DOCTEMP id: {doctemp_id}. Available: {self.list_doctemp_ids()}")
        return self.doctemps[doctemp_id]

    def get_bde(self, bde_id: ForceProfileId | str) -> BDEProfile:
        fid = ForceProfileId(bde_id) if isinstance(bde_id, str) else bde_id
        return self.bde_profiles[fid]


def compose_ruleset(
    registry: DoctrineRegistry,
    doctemp_id: str,
    bde_id: ForceProfileId | str,
    prep_state: PrepState | str = PrepState.DELIBERATE,
    combat_eff_pct: int = 100,
    adaptation_phase: AdaptationPhase | str = AdaptationPhase.ADAPTED_MBCT,
    use_call: bool = True,
    use_mbct_delta: bool = True,
) -> EffectiveRuleSet:
    """Compose L0a (Doctrine) + L0b (CALL) + L0c (MBCT-ISV Delta) into an EffectiveRuleSet."""

    dt = registry.get_doctemp(doctemp_id)
    bde = registry.get_bde(bde_id)
    prep = PrepState(prep_state) if isinstance(prep_state, str) else prep_state
    phase = AdaptationPhase(adaptation_phase) if isinstance(adaptation_phase, str) else adaptation_phase
    eff_pct = max(25, min(100, int(combat_eff_pct)))

    prep_mod = dt.prep_state_modifiers.get(prep.value, {"depth_scale": 1.0, "frontage_scale": 1.0, "obstacle_density": 1.0})
    # Combat effectiveness collapse factor: below 75% frontage shrinks ~15-30% to prevent bypassed gaps
    ce_factor = 1.0 if eff_pct >= 80 else max(0.68, eff_pct / 90.0)
    eff_frontage_km = round(bde.frontage_km * prep_mod["frontage_scale"] * ce_factor, 2)
    eff_depth_factor = round(prep_mod["depth_scale"], 3)

    # Spatial soft modifiers driven by L0b + L0c composition
    spatial_mods: dict[str, Any] = {
        "reverse_slope_bonus": 0.0,
        "key_terrain_shoulder_bonus": 0.0,
        "defilade_bonus": 0.0,
        "valley_ea_bias": 0.0,
        "apc_road_preference": 0.0,
        "car_timing_bias": 0.0,
        "dfs_lateral_expand_frac": 0.0,
        "flank_coverage_bonus": 0.0,
        "dismount_pocket_interdict_bonus": 0.0,
        "flank_ew_uas_bonus": 0.0,
        "max_flat_slope_for_ada": 12.0,
        "hard_veto_forward_atr": True,
        "obstacle_density": float(prep_mod.get("obstacle_density", 1.0)),
    }

    records: list[EffectiveRuleRecord] = []
    divergences: list[str] = []

    delta_by_target: dict[str, list[MBCTDeltaRule]] = {}
    counter_rules: list[MBCTDeltaRule] = []
    for dr in registry.mbct_deltas:
        if dr.target_call_rule_id:
            delta_by_target.setdefault(dr.target_call_rule_id, []).append(dr)
        else:
            counter_rules.append(dr)

    if use_call:
        for cr in registry.call_priors:
            mult = 1.0
            status = "RETAINED"
            rationale = cr.description

            if use_mbct_delta and cr.id in delta_by_target:
                for dr in delta_by_target[cr.id]:
                    if dr.action == "attenuate":
                        if phase == AdaptationPhase.UNADAPTED_DAY1:
                            mult = float(dr.effect_params.get("unadapted_multiplier", 0.90))
                            status = "RETAINED_DAY1_BLINDSPOT"
                            rationale = f"[DAY 1 UNADAPTED] {dr.isv_rationale}"
                            divergences.append(
                                f"{cr.id} ({cr.title}) holds high Day-1 bias ({mult:.2f}x): enemy expects ABCT/SBCT valley patterns — exploitable by MBCT bypass!"
                            )
                        else:
                            mult = float(dr.weight_multiplier)
                            status = "ATTENUATED_DIVERGENCE"
                            rationale = f"[ADAPTED MBCT] {dr.isv_rationale}"
                            divergences.append(
                                f"{cr.id} attenuated to {mult:.2f}x: {dr.title}"
                            )
                    elif dr.action in ("boost", "retain"):
                        mult = float(dr.weight_multiplier)
                        status = "BOOSTED" if mult > 1.0 else "RETAINED"
                        rationale = dr.isv_rationale

            eff_w = round(cr.base_weight * mult, 3)
            records.append(
                EffectiveRuleRecord(
                    rule_id=cr.id,
                    source="L0b_CALL+L0c",
                    title=cr.title,
                    base_weight=cr.base_weight,
                    multiplier=mult,
                    effective_weight=eff_w,
                    status=status,
                    rationale=rationale,
                )
            )
            # Apply numeric params scaled by effective weight
            p = cr.params
            if cr.effect_type == "terrain_mask_weight":
                spatial_mods["reverse_slope_bonus"] += float(p.get("reverse_slope_bonus", 0.0)) * eff_w
                spatial_mods["key_terrain_shoulder_bonus"] += float(p.get("key_terrain_shoulder_bonus", 0.0)) * eff_w
            elif cr.effect_type == "fires_survivability":
                spatial_mods["defilade_bonus"] += float(p.get("defilade_bonus", 0.0)) * eff_w
            elif cr.effect_type == "valley_choke_bias":
                spatial_mods["valley_ea_bias"] += float(p.get("valley_ea_bias", 0.0)) * eff_w
            elif cr.effect_type == "road_tether":
                spatial_mods["apc_road_preference"] += float(p.get("apc_road_preference", 0.0)) * eff_w
                spatial_mods["max_flat_slope_for_ada"] = float(p.get("max_flat_slope_for_pantsir", 12.0))
            elif cr.effect_type == "car_timing_bias":
                spatial_mods["car_timing_bias"] += float(p.get("assume_slow_blue_breach", 0.0)) * eff_w
            elif cr.effect_type == "handover_lock":
                spatial_mods["hard_veto_forward_atr"] = bool(p.get("hard_veto_forward_atr", True))

    if use_mbct_delta:
        for dr in counter_rules:
            active_now = (dr.adaptation_phase == "both") or (dr.adaptation_phase == phase.value.lower())
            if active_now:
                eff_w = float(dr.weight_multiplier)
                status = "MBCT_COUNTER_ADAPTED"
                ep = dr.effect_params
                spatial_mods["dfs_lateral_expand_frac"] += float(ep.get("dfs_lateral_expand_frac", 0.0))
                spatial_mods["flank_coverage_bonus"] += float(ep.get("flank_coverage_bonus", 0.0)) * eff_w
                spatial_mods["dismount_pocket_interdict_bonus"] += float(ep.get("dismount_pocket_interdict_bonus", 0.0)) * eff_w
                spatial_mods["flank_ew_uas_bonus"] += float(ep.get("flank_ew_uas_bonus", 0.0)) * eff_w
            else:
                eff_w = 0.0
                status = "SUPPRESSED_DAY1"
            records.append(
                EffectiveRuleRecord(
                    rule_id=dr.id,
                    source="L0c_MBCT_VOTE",
                    title=dr.title,
                    base_weight=1.0,
                    multiplier=eff_w,
                    effective_weight=eff_w,
                    status=status,
                    rationale=dr.isv_rationale,
                )
            )

    return EffectiveRuleSet(
        doctemp=dt,
        bde=bde,
        prep_state=prep,
        combat_eff_pct=eff_pct,
        adaptation_phase=phase,
        effective_frontage_km=eff_frontage_km,
        effective_depth_factor=eff_depth_factor,
        spatial_modifiers=spatial_mods,
        rule_records=tuple(records),
        call_divergences=tuple(divergences),
    )
