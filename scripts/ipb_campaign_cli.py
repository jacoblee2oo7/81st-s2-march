#!/usr/bin/env python3
"""81st MBCT (ISV) S2 Command Post CLI for Live NTC Campaign Tracking, BDA & Confirmed Sightings."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer6_campaign import (
    CampaignEngine,
    CampaignExecutionReport,
    CampaignStateStore,
    evaluate_campaign_qa_gates,
    export_campaign_bundle,
    render_campaign_storyboard,
)
from ipb_compiler.layer6_campaign.state_store import DEFAULT_STATE_DB_PATH


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="81st MBCT (ISV) NTC IPB Campaign & Live BDA/Sighting CLI")
    p.add_argument("--state-db", default=str(DEFAULT_STATE_DB_PATH), help="Path to mutable campaign state SQLite DB")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize a new 96-Hr NTC campaign run")
    p_init.add_argument("--campaign-id", required=True)
    p_init.add_argument("--name", required=True)
    p_init.add_argument("--overwrite", action="store_true")

    p_stat = sub.add_parser("status", help="Inspect current campaign phase, slants, active pins, and snapshots")
    p_stat.add_argument("--campaign-id", required=True)
    p_stat.add_argument("--json", action="store_true")

    p_bda = sub.add_parser("log-bda", help="Log BDA event and live-recompile active phase")
    p_bda.add_argument("--campaign-id", required=True)
    p_bda.add_argument("--hour", type=float, required=True)
    p_bda.add_argument("--unit", required=True)
    p_bda.add_argument("--vehicle", default=None)
    p_bda.add_argument("--destroyed", type=int, default=0)
    p_bda.add_argument("--damaged", type=int, default=0)
    p_bda.add_argument("--attrition-pct", type=float, default=None)
    p_bda.add_argument("--source", default="MFRC_CONTACT")
    p_bda.add_argument("--mgrs", default=None)
    p_bda.add_argument("--notes", default="")

    p_pin = sub.add_parser("pin-sighting", help="Pin confirmed MGRS/UTM sighting and live-recompile")
    p_pin.add_argument("--campaign-id", required=True)
    p_pin.add_argument("--hour", type=float, required=True)
    p_pin.add_argument("--unit", required=True)
    p_pin.add_argument("--mgrs", default=None)
    p_pin.add_argument("--utm-x", type=float, default=None)
    p_pin.add_argument("--utm-y", type=float, default=None)
    p_pin.add_argument("--confidence", default="CONFIRMED", choices=["CONFIRMED", "PROBABLE", "SUSPECTED"])
    p_pin.add_argument("--source", default="MFRC_SCOUT")
    p_pin.add_argument("--notes", default="")

    p_adv = sub.add_parser("advance", help="Advance to the next 96-Hr campaign phase")
    p_adv.add_argument("--campaign-id", required=True)
    p_adv.add_argument("--hour", type=float, default=None)

    p_exp = sub.add_parser("export", help="Compile current phase and export JSON/GeoJSON/PNG bundle")
    p_exp.add_argument("--campaign-id", required=True)
    p_exp.add_argument("--out-dir", required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    with IPBFoundationDB() as db, CampaignStateStore(args.state_db) as store:
        if args.cmd == "status":
            camp = store.get_campaign(args.campaign_id)
            bda = store.compute_bda_state(db, args.campaign_id)
            pins = store.list_active_sightings(args.campaign_id)
            snaps = store.list_phase_snapshots(args.campaign_id)
            payload = {
                "campaign": camp,
                "active_pins": pins,
                "destroyed_units": bda["destroyed_units"],
                "blue_slant_pct": bda["unit_slant_pct"].get(camp["blue_unit_id"], 100.0),
                "btg21_slant_pct": bda["unit_slant_pct"].get("BTG_21_MECH_APC", 100.0),
                "btg24_slant_pct": bda["unit_slant_pct"].get("BTG_24_TANK", 100.0),
                "btg12_slant_pct": bda["unit_slant_pct"].get("BTG_12_MTZD", 100.0),
                "snapshot_count": len(snaps),
                "latest_snapshot": snaps[-1] if snaps else None,
            }
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                print(
                    f"[{camp['campaign_id']}] {camp['name']} | Phase={camp['current_phase_idx']} "
                    f"H+{camp['current_hour_h']:.1f}h | Adapt={camp['enemy_adaptation_phase']} | "
                    f"Blue={payload['blue_slant_pct']:.1f}% | 21BTG={payload['btg21_slant_pct']:.1f}% | "
                    f"Pins={len(pins)} | Snaps={len(snaps)}"
                )
            return 0

        terrain = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
        engine = CampaignEngine(db, terrain, store)

        if args.cmd == "init":
            store.create_campaign(args.campaign_id, args.name, overwrite=args.overwrite)
            res = engine.compile_current_phase(args.campaign_id, save_snapshot=True)
            print(f"Initialized {args.campaign_id}: {res.phase_label} | RCP={res.wargame.rcp.overall_force_ratio:.2f}:1 | {res.compile_ms:.1f}ms")
            return 0

        if args.cmd == "log-bda":
            res, diff = engine.apply_bda_and_recompile(
                args.campaign_id,
                hour_h=args.hour,
                unit_id=args.unit,
                vehicle_id=args.vehicle,
                destroyed_qty=args.destroyed,
                damaged_qty=args.damaged,
                attrition_pct=args.attrition_pct,
                source=args.source,
                mgrs=args.mgrs,
                notes=args.notes,
            )
            print(diff.summary)
            if diff.newly_triggered_dps:
                print(f"Triggered DPs: {', '.join(diff.newly_triggered_dps)}")
            return 0

        if args.cmd == "pin-sighting":
            res, diff = engine.apply_sighting_and_recompile(
                args.campaign_id,
                hour_h=args.hour,
                unit_id=args.unit,
                x=args.utm_x,
                y=args.utm_y,
                mgrs=args.mgrs,
                confidence=args.confidence,
                source=args.source,
                notes=args.notes,
            )
            print(f"{diff.summary} | NAI={diff.pinned_nai_code} | Shift={diff.pinned_unit_shift_m}m")
            return 0

        if args.cmd == "advance":
            res = engine.advance_phase(args.campaign_id, new_hour_h=args.hour)
            dps = [d.dp_id for d in res.decision_points if d.triggered]
            print(
                f"Advanced to {res.phase_code} @ H+{res.hour_h:.0f}h | {res.prep_state}/{res.adaptation_phase} | "
                f"Red={res.red_slant_pct:.1f}% Blue={res.blue_slant_pct:.1f}% | RCP={res.wargame.rcp.overall_force_ratio:.2f}:1 | DPs={dps}"
            )
            return 0

        if args.cmd == "export":
            res = engine.compile_current_phase(args.campaign_id, save_snapshot=False)
            snaps = store.list_phase_snapshots(args.campaign_id)
            gates = evaluate_campaign_qa_gates(db, store, args.campaign_id, [res], [])
            report = CampaignExecutionReport(
                scenario_id=f"{args.campaign_id}_export",
                campaign_id=args.campaign_id,
                phase_results=[res],
                diffs=[],
                timeline_points=snaps,
                qa_gates=gates,
                all_hard_gates_passed=all(g.passed for g in gates if g.severity == "HARD"),
                total_ms=res.compile_ms,
            )
            paths = export_campaign_bundle(report, args.out_dir)
            png = render_campaign_storyboard([res], terrain, db, Path(args.out_dir) / f"{args.campaign_id}_plate.png")
            print(f"Exported JSON={paths['json']} GeoJSON={paths['geojson']} PNG={png}")
            return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
