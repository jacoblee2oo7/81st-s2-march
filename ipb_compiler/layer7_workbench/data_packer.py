"""Data Packer & Exact-Aspect Fort Irwin Hillshade Exporter for Phase 5 IPB Workbench."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
import numpy as np

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "out"

WORKBENCH_W = 1140
WORKBENCH_H = 1080


def _round_nested(obj: Any, decimals: int = 1) -> Any:
    if isinstance(obj, float):
        return round(obj, decimals)
    if isinstance(obj, list):
        return [_round_nested(x, decimals) for x in obj]
    if isinstance(obj, dict):
        return {k: _round_nested(v, decimals) for k, v in obj.items()}
    return obj


def _sanitize_svg(svg_text: str) -> str:
    return svg_text.replace('preserveAspectRatio="none"', 'preserveAspectRatio="xMidYMid meet"')


def render_exact_hillshade_png(terrain: FortIrwinTerrainAdapter, out_png: str | Path) -> str:
    """Render zero-margin 1140x1080 (exact 38:36 CAMPAIGN_CORE aspect) Fort Irwin hillshade + contours + MSRs."""
    out_p = Path(out_png)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    xmin, ymin, xmax, ymax = terrain.bounds
    elev = terrain.elev_grid()
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(elev, vert_exag=2.0, dx=terrain.cell_size_m, dy=terrain.cell_size_m)

    fig = plt.figure(figsize=(WORKBENCH_W / 100.0, WORKBENCH_H / 100.0), dpi=100)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_axis_off()

    ax.imshow(hs, cmap="gray", extent=[xmin, xmax, ymin, ymax], origin="upper", alpha=0.68, zorder=1)
    ax.imshow(elev, cmap="terrain", extent=[xmin, xmax, ymin, ymax], origin="upper", alpha=0.26, zorder=2)

    # Subtle 50m topographic contour lines matching CAMPAIGN_CORE rows (row 0 at ymax -> flip for contour)
    gx, gy = terrain.grid_x, terrain.grid_y
    levels = np.arange(math_floor50(float(np.min(elev))), float(np.max(elev)) + 50.0, 50.0)
    ax.contour(gx, gy, elev, levels=levels, colors="#475569", linewidths=0.45, alpha=0.26, zorder=3)

    for _, _, pts in terrain.msr_lines():
        arr = np.asarray(pts)
        ax.plot(arr[:, 0], arr[:, 1], color="#78350f", lw=1.1, alpha=0.58, zorder=4)

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    fig.savefig(out_p, dpi=100, facecolor="#e2e8f0")
    plt.close(fig)

    b64 = base64.b64encode(out_p.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def math_floor50(v: float) -> float:
    return float(int(v // 50.0) * 50)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else None


def pack_workbench_data(
    db: IPBFoundationDB,
    terrain: FortIrwinTerrainAdapter,
    out_dir: str | Path,
) -> dict[str, Any]:
    """Assemble self-contained JSON payload from Foundation DB 1-4 and verified Phase 1-4 solver outputs."""
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)
    basemap_uri = render_exact_hillshade_png(terrain, base / "fort_irwin_hillshade_core.png")

    xmin, ymin, xmax, ymax = terrain.bounds
    audit = db.integrity_audit()

    quadrant_nais = [
        {
            "nai_id": n["nai_id"],
            "nai_code": n["nai_code"],
            "quadrant": n["quadrant"],
            "name": n["name"],
            "xmin": n["xmin"],
            "ymin": n["ymin"],
            "xmax": n["xmax"],
            "ymax": n["ymax"],
            "cx": n["cx"],
            "cy": n["cy"],
            "mgrs_ctr": n["mgrs_ctr"],
            "pir_ref": n["pir_ref"],
            "ltiov": n["ltiov"],
            "short_indicator": n["short_indicator"],
        }
        for n in db.get_quadrant_nais()
    ]

    key_terrain = [
        {
            "designator": k.designator,
            "name": k.name,
            "x": round(k.x, 1),
            "y": round(k.y, 1),
            "elev_m": round(k.elev_m, 1),
        }
        for k in terrain.key_terrain_points()
    ]

    asym_corridors = []
    for r in db.get_isv_asymmetric_corridors():
        g_row = db.conn.execute("SELECT geometry_json FROM mobility_corridors WHERE mc_id=?", (r["mc_id"],)).fetchone()
        coords = json.loads(g_row[0]) if g_row else []
        asym_corridors.append(
            {
                "mc_id": r["mc_id"],
                "name": r["name"],
                "corridor_type": r["corridor_type"],
                "slope_p90_deg": r["slope_p90_deg"],
                "min_width_m": r["min_width_m"],
                "pts_xy": [[round(float(c[0]), 1), round(float(c[1]), 1)] for c in coords],
            }
        )

    campaign = _load_json(OUT_DIR / "campaign_reports" / "C3_FULL_96HR_NTC_CAMPAIGN_ARC.json") or {}

    event_temps: dict[str, Any] = {}
    et_dir = OUT_DIR / "event_temps"
    if et_dir.exists():
        for jp in sorted(et_dir.glob("E*.json")):
            eid = jp.stem
            ev = _load_json(jp)
            mat_svg_p = et_dir / f"{eid}_matrix.svg"
            if ev:
                ev["matrix_svg"] = _sanitize_svg(mat_svg_p.read_text()) if mat_svg_p.exists() else ""
                event_temps[eid] = ev

    wargames: dict[str, Any] = {}
    wg_dir = OUT_DIR / "wargame_reports"
    if wg_dir.exists():
        for jp in sorted(wg_dir.glob("W*.json")):
            wdata = _load_json(jp)
            if wdata:
                wargames[jp.stem] = wdata

    orbat_svgs: dict[str, str] = {}
    orbat_order = ["BDE_81_MBCT", "DIV_2_MECH", "BTG_21_MECH_APC", "BTG_111_MECH_IFV", "BTG_24_TANK", "BTG_12_MTZD"]
    orbat_dir = OUT_DIR / "orbat_svgs"
    for key in orbat_order:
        p = orbat_dir / f"{key}.svg"
        if p.exists():
            orbat_svgs[key] = _sanitize_svg(p.read_text())

    threattemp_svgs: dict[str, str] = {}
    tt_dir = OUT_DIR / "threattemps_svg"
    if tt_dir.exists():
        for sp in sorted(tt_dir.glob("*.svg")):
            threattemp_svgs[sp.stem] = _sanitize_svg(sp.read_text())

    vehicles = [
        dict(r)
        for r in db.conn.execute(
            """SELECT vehicle_id, short_name, faction, category, mobility_class,
                      max_slope_deg, road_tether_m, df_eff_range_m, if_max_range_m,
                      atgm_range_m, ada_range_m, dwell_limber_s, primary_weapon
               FROM vehicles ORDER BY faction, category, vehicle_id"""
        ).fetchall()
    ]

    qa_ledger = {
        "phase1": _load_json(OUT_DIR / "unified_sittemps" / "phase1_qualification_report.json") or [],
        "phase2": _load_json(OUT_DIR / "event_temps" / "phase2_qualification_report.json") or [],
        "phase3": _load_json(OUT_DIR / "wargame_reports" / "phase3_qualification_report.json") or [],
        "phase4": _load_json(OUT_DIR / "campaign_reports" / "phase4_qualification_report.json") or {},
    }

    payload: dict[str, Any] = {
        "meta": {
            "bounds": [xmin, ymin, xmax, ymax],
            "width": WORKBENCH_W,
            "height": WORKBENCH_H,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "foundation_table_counts": audit["table_counts"],
            "foundation_fk_ok": audit["ok"],
        },
        "basemap_data_uri": basemap_uri,
        "quadrant_nais": quadrant_nais,
        "key_terrain": key_terrain,
        "asym_corridors": asym_corridors,
        "campaign": _round_nested(campaign, 1),
        "event_temps": _round_nested(event_temps, 1),
        "wargames": _round_nested(wargames, 1),
        "orbat_svgs": orbat_svgs,
        "threattemp_svgs": threattemp_svgs,
        "vehicles": vehicles,
        "doctemp_recon_standoffs": db.get_recon_standoffs(),
        "call_vs_mbct": db.get_call_vs_mbct_matrix(),
        "qa_ledger": qa_ledger,
    }
    (base / "workbench_data.json").write_text(json.dumps(payload))
    return payload
