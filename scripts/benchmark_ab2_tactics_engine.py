"""A/B Quantitative Benchmark comparing pre-upgrade IPB_COMPILER vs. AB2 Tactics Engine integration."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp

DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
BASELINE_JSON = ROOT / "out" / "ab2_baseline_metrics.json"
BENCHMARK_JSON = ROOT / "out" / "ab2_tactics_benchmark.json"

BENCH_CASES: list[dict[str, Any]] = [
    {
        "case_id": "campaign_area_def_100m",
        "sector_id": "CAMPAIGN_CORE",
        "cell_size_m": 100.0,
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "anchor_kt_id": "K1",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "case_id": "campaign_sec_zone_100m",
        "sector_id": "CAMPAIGN_CORE",
        "cell_size_m": 100.0,
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "SEC_ZONE_COUNTER_RECON",
        "blue_aa_ids": ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
        "anchor_kt_id": "K4",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "case_id": "s2_whale_gap_50m",
        "sector_id": "S2_whale_gap",
        "cell_size_m": 50.0,
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "SEC_ZONE_COUNTER_RECON",
        "blue_aa_ids": ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
        "anchor_kt_id": "K4",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "case_id": "s1_central_razish_50m",
        "sector_id": "S1_central_razish",
        "cell_size_m": 50.0,
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_CENTRAL"],
        "main_effort_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "anchor_kt_id": "K1",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "case_id": "s3_granite_pass_50m",
        "sector_id": "S3_granite_pass",
        "cell_size_m": 50.0,
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_NORTH_GRANITE"],
        "main_effort_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
        "anchor_kt_id": "K2",
        "adaptation_phase": "ADAPTED_MBCT",
    },
]

_DF_BRANCHES = {"MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "ATGM"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _max_30m_stacking(vehicles: list[Any], bounds: tuple[float, float, float, float]) -> int:
    if not vehicles:
        return 0
    xmin, ymin, _, _ = bounds
    counts = Counter(
        (int(math.floor((v.x - xmin) / 30.0)), int(math.floor((v.y - ymin) / 30.0)))
        for v in vehicles
    )
    return max(counts.values())


def measure_suite() -> dict[str, Any]:
    db = IPBFoundationDB()
    adapters: dict[tuple[str, float], FortIrwinTerrainAdapter] = {}
    results: dict[str, Any] = {"db_sha256_before": _sha256(DB_PATH), "cases": {}}
    try:
        for spec in BENCH_CASES:
            key = (spec["sector_id"], float(spec["cell_size_m"]))
            if key not in adapters:
                adapters[key] = FortIrwinTerrainAdapter(spec["sector_id"], cell_size_m=spec["cell_size_m"])
            terr = adapters[key]
            sol = solve_unified_sittemp(
                db,
                terr,
                root_unit_id=spec["root_unit_id"],
                doctemp_id=spec["doctemp_id"],
                blue_aa_ids=spec["blue_aa_ids"],
                main_effort_aa_id=spec["main_effort_aa_id"],
                ecoa_id=f"BENCH_{spec['case_id']}",
                anchor_kt_id=spec["anchor_kt_id"],
                adaptation_phase=spec["adaptation_phase"],
            )
            df_subs = [s for s in sol.subunits if s.branch_type in _DF_BRANCHES]
            df_los_vals = [float(s.ea_los_pct) for s in df_subs]
            df_los_zero = sum(1 for v in df_los_vals if v <= 0.0)
            df_los_gt0 = sum(1 for v in df_los_vals if v > 0.0)

            vehs = sol.vehicles
            slopes = [float(v.slope_deg) for v in vehs]
            veh_ok = sum(1 for v in vehs if v.slope_deg <= (v.max_slope_deg + 3.0))
            veh_strict_ok = sum(1 for v in vehs if v.slope_deg <= v.max_slope_deg)
            gt_12 = sum(1 for s in slopes if s > 12.0)
            gt_15 = sum(1 for s in slopes if s > 15.0)
            max_stack_30m = _max_30m_stacking(vehs, terr.bounds)
            fp_gate = next((g for g in sol.qa_gates if g.gate_id == "VEHICLE_FOOTPRINT_CONSERVATION"), None)

            catk_routes = [
                {
                    "label": g.label,
                    **{k: v for k, v in g.meta.items() if k.startswith("ab2_")},
                }
                for g in sol.graphics
                if g.kind == "COUNTERATTACK_AXIS"
            ]

            results["cases"][spec["case_id"]] = {
                "sector_id": spec["sector_id"],
                "cell_size_m": spec["cell_size_m"],
                "doctemp_id": spec["doctemp_id"],
                "solve_ms": sol.solve_ms,
                "all_hard_gates_passed": sol.all_hard_gates_passed,
                "failed_gates": [g.gate_id for g in sol.qa_gates if not g.passed],
                "fp_audit_passed": fp_gate.passed if fp_gate else False,
                "fp_detail": fp_gate.detail if fp_gate else "",
                "df_subunit_count": len(df_subs),
                "df_ea_los_mean_pct": round(sum(df_los_vals) / max(1, len(df_los_vals)), 2),
                "df_ea_los_min_pct": round(min(df_los_vals, default=0.0), 2),
                "df_ea_los_zero_count": df_los_zero,
                "df_ea_los_positive_pct": round(100.0 * df_los_gt0 / max(1, len(df_los_vals)), 1),
                "vehicle_count": len(vehs),
                "veh_max_slope_deg": round(max(slopes, default=0.0), 1),
                "veh_pct_slope_ok": round(100.0 * veh_ok / max(1, len(vehs)), 1),
                "veh_pct_strict_slope_ok": round(100.0 * veh_strict_ok / max(1, len(vehs)), 1),
                "veh_gt_12deg": gt_12,
                "veh_gt_15deg": gt_15,
                "max_veh_per_30m_tile": max_stack_30m,
                "counterattack_routes": catk_routes,
            }
        results["db_sha256_after"] = _sha256(DB_PATH)
        results["db_unchanged"] = results["db_sha256_before"] == results["db_sha256_after"]
    finally:
        db.close()
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("baseline", "compare"), default="compare")
    args = ap.parse_args()

    OUT_DIR = ROOT / "out"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    snap = measure_suite()

    if args.mode == "baseline":
        BASELINE_JSON.write_text(json.dumps(snap, indent=2))
        print(f"Saved baseline snapshot -> {BASELINE_JSON}")
        for cid, m in snap["cases"].items():
            print(
                f"  {cid:26s} gates={m['all_hard_gates_passed']} fp={m['fp_audit_passed']} "
                f"df_los={m['df_ea_los_mean_pct']:5.1f}% (0%:{m['df_ea_los_zero_count']}) "
                f"max_slp={m['veh_max_slope_deg']:4.1f}d >15d={m['veh_gt_15deg']} "
                f"stack30m={m['max_veh_per_30m_tile']} {m['solve_ms']:.0f}ms"
            )
        return

    base = json.loads(BASELINE_JSON.read_text()) if BASELINE_JSON.exists() else {}
    base_cases = base.get("cases", {})
    report: dict[str, Any] = {
        "db_unchanged": snap["db_unchanged"],
        "db_sha256": snap["db_sha256_after"],
        "comparison": {},
        "upgraded": snap,
    }
    print(f"DB immutable: {snap['db_unchanged']} ({snap['db_sha256_after'][:16]}...)")
    for cid, m in snap["cases"].items():
        b = base_cases.get(cid, {})
        delta = {
            "df_ea_los_mean_delta": round(m["df_ea_los_mean_pct"] - b.get("df_ea_los_mean_pct", m["df_ea_los_mean_pct"]), 2),
            "df_ea_los_zero_delta": m["df_ea_los_zero_count"] - b.get("df_ea_los_zero_count", m["df_ea_los_zero_count"]),
            "veh_gt_15deg_delta": m["veh_gt_15deg"] - b.get("veh_gt_15deg", m["veh_gt_15deg"]),
            "max_stack_30m_before": b.get("max_veh_per_30m_tile"),
            "max_stack_30m_after": m["max_veh_per_30m_tile"],
            "all_hard_gates_before": b.get("all_hard_gates_passed"),
            "all_hard_gates_after": m["all_hard_gates_passed"],
        }
        report["comparison"][cid] = {"before": b, "after": m, "delta": delta}
        print(
            f"  {cid:26s} gates={m['all_hard_gates_passed']} fp={m['fp_audit_passed']} "
            f"df_los={b.get('df_ea_los_mean_pct', '?')}%->{m['df_ea_los_mean_pct']}% "
            f"max_slp={b.get('veh_max_slope_deg', '?')}->{m['veh_max_slope_deg']}d "
            f">15d={b.get('veh_gt_15deg', '?')}->{m['veh_gt_15deg']} "
            f"stack30m={b.get('max_veh_per_30m_tile', '?')}->{m['max_veh_per_30m_tile']} "
            f"{m['solve_ms']:.0f}ms"
        )
    BENCHMARK_JSON.write_text(json.dumps(report, indent=2))
    print(f"Saved A/B benchmark -> {BENCHMARK_JSON}")


if __name__ == "__main__":
    main()
