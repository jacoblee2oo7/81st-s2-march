"""Progressive Phase 2 Qualification Runner (E1 Small -> E2 Medium -> E3 Scaled)."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer4b_eventtemp import (
    export_eventtemp_geojson,
    render_event_matrix_svg,
    render_eventtemp_plate,
    solve_eventtemp,
)


def run_phase2(tiers: set[str] | None = None) -> list[dict]:
    out_dir = ROOT / "out" / "event_temps"
    out_dir.mkdir(parents=True, exist_ok=True)
    pilot_dir = Path("out/qa_artifacts/ipb_pilot")
    pilot_dir.mkdir(parents=True, exist_ok=True)

    terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    results: list[dict] = []

    with IPBFoundationDB() as db:
        # Build reusable Step-4 SITTEMPs
        sol_c_day1 = solve_unified_sittemp(
            db, terr, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT1_CENTRAL", "ECOA1_CENTRAL_DAY1", anchor_kt_id="K1", adaptation_phase="UNADAPTED_DAY1",
        )
        sol_c_adap = solve_unified_sittemp(
            db, terr, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT1_CENTRAL", "ECOA1_CENTRAL_ADAPTED", anchor_kt_id="K1", adaptation_phase="ADAPTED_MBCT",
        )
        sol_w_adap = solve_unified_sittemp(
            db, terr, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN", "AA_BLUE_SOUTH_ALVORD_ENV"],
            "AA_BLUE_OPT2_WHALE_HOOK", "ECOA2_WHALE_ADAPTED", anchor_kt_id="K4", adaptation_phase="ADAPTED_MBCT",
        )
        sol_atk = solve_unified_sittemp(
            db, terr, "BTG_24_TANK", "BTG_INTEGRATED_ATTACK",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT2_WHALE_HOOK"],
            "AA_BLUE_OPT1_CENTRAL", "ECOA2_24TK_SPOILING", anchor_kt_id="K1", adaptation_phase="ADAPTED_MBCT",
            opfor_attack_aa_id="AA_RED_CENTRAL_SPOILING",
        )

        cases = [
            {
                "tier": "SMALL",
                "event_id": "E1_DAY1_VS_ADAPTED_CENTRAL",
                "ecoa1": sol_c_day1,
                "ecoa2": sol_c_adap,
                "extra_axes": [("AA_BLUE_MBCT_VOD_NTURN", "M1301_ISV"), ("AA_BLUE_MBCT_VOD_NTURN", "BTR_80A")],
            },
            {
                "tier": "MEDIUM",
                "event_id": "E2_OPT1_CENTRAL_VS_OPT2_WHALE",
                "ecoa1": sol_c_adap,
                "ecoa2": sol_w_adap,
                "extra_axes": [
                    ("AA_BLUE_MBCT_VOD_NTURN", "M1301_ISV"),
                    ("AA_BLUE_MBCT_VOD_NTURN", "BTR_80A"),
                    ("AA_RED_SOUTH_WHALE_CATK", "T_90M"),
                ],
            },
            {
                "tier": "SCALED",
                "event_id": "E3_CAMPAIGN_DEFENSE_VS_24TK_ATK",
                "ecoa1": sol_w_adap,
                "ecoa2": sol_atk,
                "extra_axes": [
                    ("AA_BLUE_OPT1_CENTRAL", "M1301_ISV"),
                    ("AA_BLUE_MBCT_VOD_NTURN", "M1301_ISV"),
                    ("AA_BLUE_MBCT_VOD_NTURN", "BTR_80A"),
                    ("AA_RED_CENTRAL_SPOILING", "T_90M"),
                    ("AA_RED_SOUTH_WHALE_CATK", "T_90M"),
                ],
            },
        ]

        for cs in cases:
            if tiers and cs["tier"] not in tiers:
                continue
            ev = solve_eventtemp(db, cs["ecoa1"], cs["ecoa2"], cs["event_id"], extra_tpl_axes=cs["extra_axes"])
            png_p = render_eventtemp_plate(ev, cs["ecoa1"], cs["ecoa2"], terr, out_dir / f"{cs['event_id']}_plate.png")
            svg_p = out_dir / f"{cs['event_id']}_matrix.svg"
            render_event_matrix_svg(ev, out_path=svg_p)
            gj_p = export_eventtemp_geojson(ev, out_dir / f"{cs['event_id']}.geojson")
            (out_dir / f"{cs['event_id']}.json").write_text(json.dumps(ev.to_dict(), indent=2))

            if cs["event_id"] in ("E2_OPT1_CENTRAL_VS_OPT2_WHALE", "E3_CAMPAIGN_DEFENSE_VS_24TK_ATK"):
                shutil.copy2(png_p, pilot_dir / f"eventtemp_{cs['event_id']}_plate.png")
            if cs["event_id"] == "E2_OPT1_CENTRAL_VS_OPT2_WHALE":
                doc = pymupdf.open(str(svg_p))
                pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), alpha=False)
                pix.save(str(pilot_dir / "eventtemp_E2_matrix_dsm.png"))

            failed = [g.gate_id for g in ev.qa_gates if not g.passed]
            rec = {
                "tier": cs["tier"],
                "event_id": cs["event_id"],
                "all_hard_gates_passed": ev.all_hard_gates_passed,
                "failed_gates": failed,
                "gates": {g.gate_id: g.metric for g in ev.qa_gates},
                "active_nais": len(ev.active_nais),
                "tpls": len(ev.time_phase_lines),
                "tais": len(ev.tais),
                "hptl": len(ev.hptl),
                "dsm": len(ev.dsm),
                "solve_ms": ev.solve_ms,
            }
            results.append(rec)
            print(
                f"[{cs['tier']:6s}] {cs['event_id']:32s} | pass={ev.all_hard_gates_passed} failed={failed} | "
                f"NAIs={len(ev.active_nais)} TPLs={len(ev.time_phase_lines)} TAIs={len(ev.tais)} | {ev.solve_ms:.1f}ms"
            )
    (out_dir / "phase2_qualification_report.json").write_text(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    arg_tiers = {a.upper() for a in sys.argv[1:]} if len(sys.argv) > 1 else None
    run_phase2(arg_tiers)
