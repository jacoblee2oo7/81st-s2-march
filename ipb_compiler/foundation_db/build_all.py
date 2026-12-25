"""Master Builder: Populates DB1 -> DB2 -> DB3 -> DB4, audits FKs, exports JSON/GeoJSON & Full-Theater Plate."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D
import numpy as np

from ipb_compiler.foundation_db.build_db1_doctemps import populate_db1
from ipb_compiler.foundation_db.build_db2_vehicles import populate_db2
from ipb_compiler.foundation_db.build_db2b_orbat import populate_db2b_orbat
from ipb_compiler.foundation_db.build_db3_mobility_corridors import (
    THEATER_BOUNDS,
    _load_or_build_theater_grid,
    populate_db3,
)
from ipb_compiler.foundation_db.build_db4_avenues_and_call import populate_db4

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DB_DIR = ROOT / "db"
EXPORTS_DIR = DB_DIR / "exports"
OUT_DIR = ROOT / "out"


def _export_tables_json(conn: sqlite3.Connection) -> dict[str, Path]:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    groups = {
        "db1_doctemps.json": [
            "echelon_geometry_norms",
            "doctemp_templates",
            "doctemp_spacing_rules",
            "doctemp_contact_layers",
            "doctemp_dsm_rules",
        ],
        "db2_vehicles.json": ["vehicles", "force_profiles", "force_profile_equipment"],
        "db2b_orbat.json": ["orbat_units", "orbat_unit_equipment"],
        "db3_mobility_corridors.json": [
            "key_terrain",
            "msr_routes",
            "mobility_corridors",
            "mc_vehicle_trafficability",
            "mc_graph_edges",
            "air_corridors",
        ],
        "db4_avenues_call.json": [
            "avenues_of_approach",
            "aa_corridor_sequence",
            "call_lessons",
            "aa_call_mappings",
            "mbct_isv_deltas",
            "quadrant_nais",
        ],
    }
    written: dict[str, Path] = {}
    for fname, tbls in groups.items():
        payload = {}
        for t in tbls:
            payload[t] = [dict(r) for r in conn.execute(f"SELECT * FROM {t}").fetchall()]
        out_p = EXPORTS_DIR / fname
        out_p.write_text(json.dumps(payload, indent=2))
        written[fname] = out_p

    # Unified GeoJSON of DB3 MCs + DB4 AA membership
    mc_aa_map: dict[str, list[str]] = {}
    for row in conn.execute("SELECT mc_id, aa_id FROM aa_corridor_sequence"):
        mc_aa_map.setdefault(row[0], []).append(row[1])
    asym_set = {r[0] for r in conn.execute("SELECT DISTINCT mc_id FROM v_isv_asymmetric_corridors").fetchall()}

    feats = []
    for mc in conn.execute("SELECT * FROM mobility_corridors").fetchall():
        d = dict(mc)
        coords = json.loads(d.pop("geometry_json"))
        d["isv_asymmetric"] = d["mc_id"] in asym_set
        d["member_aas"] = mc_aa_map.get(d["mc_id"], [])
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords}, "properties": d})

    geojson_p = EXPORTS_DIR / "db3_db4_theater_corridors.geojson"
    geojson_p.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "name": "NTC_60x50km_Theater_Corridors",
                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::26911"}},
                "features": feats,
            },
            indent=2,
        )
    )
    written["db3_db4_theater_corridors.geojson"] = geojson_p
    return written


def _render_theater_atlas(conn: sqlite3.Connection, out_png: Path) -> Path:
    grid = _load_or_build_theater_grid()
    xmin, ymin, xmax, ymax = THEATER_BOUNDS
    elev = grid["elev"]
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(elev, vert_exag=2.2, dx=100.0, dy=100.0)

    fig, ax = plt.subplots(figsize=(14.5, 11.2), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    ax.imshow(hs, cmap="gray", extent=[xmin, xmax, ymin, ymax], origin="upper", alpha=0.62, zorder=1)
    ax.imshow(elev, cmap="terrain", extent=[xmin, xmax, ymin, ymax], origin="upper", alpha=0.22, zorder=2)

    # Sector 1 & Sector 2 footprint dashed outlines for spatial orientation
    for lbl, (sx0, sy0, sx1, sy1), col in [
        ("S1 Central Box (18x12km)", (536000, 3902000, 554000, 3914000), "#334155"),
        ("S2 Whale Gap Box (18x12km)", (536000, 3893000, 554000, 3905000), "#7c3aed"),
    ]:
        ax.plot([sx0, sx1, sx1, sx0, sx0], [sy0, sy0, sy1, sy1, sy0], color=col, lw=1.3, ls="--", zorder=4)
        ax.text(sx0 + 350, sy1 - 650 if sy1 > 3910000 else sy0 + 350, lbl, fontsize=7.8, fontweight="bold", color=col, zorder=5)

    # MSRs
    for r in conn.execute("SELECT name, route_class, geometry_json FROM msr_routes").fetchall():
        pts = np.asarray(json.loads(r[2]))
        if r[1] == "MSR_ASR":
            ax.plot(pts[:, 0], pts[:, 1], color="#78350f", lw=1.2, alpha=0.65, zorder=3)

    # DB3 MCs colored by ISV Asymmetry
    asym_set = {r[0] for r in conn.execute("SELECT DISTINCT mc_id FROM v_isv_asymmetric_corridors").fetchall()}
    for mc in conn.execute("SELECT mc_id, name, corridor_type, geometry_json FROM mobility_corridors").fetchall():
        pts = np.asarray(json.loads(mc[3]))
        is_asym = mc[0] in asym_set
        col = "#d97706" if is_asym else ("#0284c7" if mc[2] == "BASIN_BN_MC" else "#475569")
        lw = 2.6 if is_asym else (2.2 if mc[2] == "BASIN_BN_MC" else 1.6)
        ax.plot(pts[:, 0], pts[:, 1], color="#ffffff", lw=lw + 1.2, alpha=0.75, zorder=6)
        ax.plot(pts[:, 0], pts[:, 1], color=col, lw=lw, ls="-" if not is_asym else "-.", zorder=7)

    # Key Terrain K1-K16 with collision-aware placement
    placed_boxes: list[tuple[float, float, float, float]] = []
    offsets = [(450, 450), (-450, 450), (450, -750), (-450, -750), (700, 1100)]
    for kt in conn.execute("SELECT kt_id, name, x, y, elev_m FROM key_terrain ORDER BY kt_id").fetchall():
        kid, kname, kx, ky, kz = kt[0], kt[1].split()[0], kt[2], kt[3], kt[4]
        ax.plot(kx, ky, marker="^", ms=6.5, color="#0f172a", markeredgecolor="#ffffff", markeredgewidth=0.8, zorder=10)
        best = offsets[0]
        best_ov = float("inf")
        for dx, dy in offsets:
            lx, ly = kx + dx, ky + dy
            ha = "left" if dx > 0 else "right"
            x0b = lx if ha == "left" else lx - 4800
            x1b = x0b + 4800
            y0b, y1b = ly - 700, ly + 700
            ov = 10.0 if (x0b < xmin or x1b > xmax or y0b < ymin or y1b > ymax) else 0.0
            for bx0, by0, bx1, by1 in placed_boxes:
                ov += max(0.0, min(x1b, bx1) - max(x0b, bx0)) * max(0.0, min(y1b, by1) - max(y0b, by0)) / 1e6
            if ov < best_ov:
                best_ov = ov
                best = (dx, dy)
        dx, dy = best
        ha = "left" if dx > 0 else "right"
        x0b = kx + dx if ha == "left" else kx + dx - 4800
        placed_boxes.append((x0b, ky + dy - 700, x0b + 4800, ky + dy + 700))
        ax.text(
            kx + dx,
            ky + dy,
            f"{kid} {kname} ({kz:.0f}m)",
            fontsize=6.8,
            fontweight="bold",
            color="#0f172a",
            ha=ha,
            va="center",
            bbox=dict(boxstyle="round,pad=0.14", fc="#ffffff", ec="#cbd5e1", alpha=0.88),
            zorder=11,
        )

    # DB4 Key Blue vs Red AAs Annotations (positioned cleanly without hitting Key Terrain boxes)
    aa_tags = [
        ("AA_BLUE_OPT1_CENTRAL", 535500, 3911600, "#1d4ed8"),
        ("AA_BLUE_OPT1_NORTH_GRANITE", 536500, 3918800, "#1d4ed8"),
        ("AA_BLUE_OPT2_WHALE_HOOK", 547000, 3895800, "#1d4ed8"),
        ("AA_BLUE_MBCT_VOD_NTURN", 548200, 3902800, "#b45309"),
        ("AA_BLUE_SOUTH_ALVORD_ENV", 554500, 3892600, "#1d4ed8"),
        ("AA_RED_CENTRAL_SPOILING", 555000, 3911500, "#b91c1c"),
        ("AA_RED_NORTH_GRANITE_REINF", 554000, 3923200, "#b91c1c"),
    ]
    for aa_id, tx, ty, col in aa_tags:
        row = conn.execute(
            "SELECT total_length_km, worst_slope_p90_deg, isv_transit_min, apc_transit_min FROM avenues_of_approach WHERE aa_id=?",
            (aa_id,),
        ).fetchone()
        if not row:
            continue
        short = aa_id.replace("AA_", "")
        ax.text(
            tx,
            ty,
            f"{short}\n{row[0]:.1f}km | ISV:{row[2]:.0f}m | APC:{row[3]:.0f}m",
            fontsize=6.7,
            fontweight="bold",
            color=col,
            ha="center",
            bbox=dict(boxstyle="round,pad=0.16", fc="#ffffff", ec=col, lw=1.1, alpha=0.92),
            zorder=12,
        )

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    xticks = np.arange(xmin, xmax + 1, 5000.0)
    yticks = np.arange(ymin, ymax + 1, 5000.0)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.set_xticklabels([f"{int(x/1000):03d}" for x in xticks], fontsize=8.5)
    ax.set_yticklabels([f"{int(y/1000):04d}" for y in yticks], fontsize=8.5)
    ax.grid(color="#334155", alpha=0.25, lw=0.6, zorder=3)
    ax.set_xlabel("UTM 11N Easting (km, 5km Grid)", fontsize=9.5, fontweight="bold")
    ax.set_ylabel("UTM 11N Northing (km, 5km Grid)", fontsize=9.5, fontweight="bold")

    mc_cnt = conn.execute("SELECT COUNT(*) FROM mobility_corridors").fetchone()[0]
    aa_cnt = conn.execute("SELECT COUNT(*) FROM avenues_of_approach").fetchone()[0]
    ax.set_title(
        f"FORT IRWIN 60x50 KM THEATER MOBILITY CORRIDOR & AA FOUNDATION ATLAS (DB3={mc_cnt} MCs, {len(asym_set)} ISV-Asymmetric | DB4={aa_cnt} AAs)",
        fontsize=11.5,
        fontweight="bold",
        color="#0f172a",
        pad=10,
    )
    handles = [
        Line2D([0], [0], color="#0284c7", lw=2.4, label="BN/BDE Basin Mobility Corridors (DB3)"),
        Line2D([0], [0], color="#475569", lw=1.8, label="Pass / Canyon Choke Corridors (DB3)"),
        Line2D([0], [0], color="#d97706", lw=2.6, ls="-.", label="ISV / Dismount Asymmetric Bypass Corridors"),
        Line2D([0], [0], color="#78350f", lw=1.4, label="Fort Irwin MSRs / Tank Trails"),
        Line2D([0], [0], color="#334155", lw=1.3, ls="--", label="1:50k Battle Book Sheet Windows (S1/S2)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=8.5, frameon=True)
    plt.tight_layout(rect=[0.0, 0.05, 1.0, 0.97])
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    return out_png


def build_foundation_database(db_path: Path = DB_DIR / "ntc_ipb_foundation.sqlite") -> dict[str, Any]:
    """Execute strict DB1 -> DB2 -> DB3 -> DB4 build into SQLite3 with FK validation and exports."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    tmp_db = db_path.with_suffix(".sqlite.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(str(tmp_db))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_PATH.read_text())

    counts_db1 = populate_db1(conn)
    counts_db2 = populate_db2(conn)
    counts_db2b = populate_db2b_orbat(conn)
    counts_db3 = populate_db3(conn)
    counts_db4 = populate_db4(conn)
    conn.commit()

    fk_errs = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errs:
        conn.close()
        raise RuntimeError(f"Foreign key violations detected: {[dict(r) for r in fk_errs]}")

    exports = _export_tables_json(conn)
    atlas_png = _render_theater_atlas(conn, OUT_DIR / "ntc_theater_mc_aa_atlas.png")
    conn.close()

    tmp_db.replace(db_path)

    summary = {
        "db_path": str(db_path),
        "fk_check_errors": 0,
        "db1_counts": counts_db1,
        "db2_counts": counts_db2,
        "db2b_counts": counts_db2b,
        "db3_counts": counts_db3,
        "db4_counts": counts_db4,
        "exports": {k: str(v) for k, v in exports.items()},
        "theater_atlas_png": str(atlas_png),
    }
    (EXPORTS_DIR / "build_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    res = build_foundation_database()
    print(json.dumps(res, indent=2))
