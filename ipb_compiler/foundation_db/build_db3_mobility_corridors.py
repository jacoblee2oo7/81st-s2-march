"""DB 3 Builder: Full-Theater 60x50km Fort Irwin Mobility Corridors, Chokes, Graph Edges & Trafficability."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import networkx as nx
import rasterio
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy.ndimage import distance_transform_edt, gaussian_filter
from shapely.geometry import LineString

TERRAIN_DATA = Path(__import__("os").environ.get("FORT_IRWIN_GIS_DIR", "data/fort_irwin_gis"))
CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache"
THEATER_BOUNDS = (505000.0, 3885000.0, 565000.0, 3935000.0)
CELL_M = 100.0


def _slug_id(prefix: str, name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "_", name.upper()).strip("_")
    return f"{prefix}_{clean[:36]}"


def _load_or_build_theater_grid() -> dict[str, Any]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / "theater_60x50km_100m_v2.npz"
    xmin, ymin, xmax, ymax = THEATER_BOUNDS
    nx = int(round((xmax - xmin) / CELL_M))  # 600
    ny = int(round((ymax - ymin) / CELL_M))  # 500
    gx = xmin + 0.5 * CELL_M + np.arange(nx) * CELL_M
    gy = ymax - 0.5 * CELL_M - np.arange(ny) * CELL_M

    if cache_file.exists():
        z = np.load(cache_file)
        return {
            "gx": gx,
            "gy": gy,
            "elev": z["elev"],
            "slope_p25": z["slope_p25"],
            "slope_p50": z["slope_p50"],
            "slope_p90": z["slope_p90"],
            "tpi": z["tpi"],
            "road_dist": z["road_dist"],
            "playa": z["playa"].astype(bool),
            "go_width_18": z["go_width_18"],
            "go_width_30": z["go_width_30"],
        }

    dem_path = TERRAIN_DATA / "NTC_Expanded_Master_DEM_50k.tif"
    with rasterio.open(dem_path) as src:
        dem10 = src.read(1).astype(np.float64)
        dx = abs(float(src.transform.a))
        dy = abs(float(src.transform.e))
    gy_grad, gx_grad = np.gradient(dem10, dy, dx)
    slp10 = np.degrees(np.arctan(np.hypot(gx_grad, gy_grad)))

    f = 10  # 10m -> 100m
    dem_b = dem10.reshape(ny, f, nx, f)
    slp_b = slp10.reshape(ny, f, nx, f)
    elev = dem_b.mean(axis=(1, 3)).astype(np.float32)
    slope_p25 = np.percentile(slp_b, 25, axis=(1, 3)).astype(np.float32)
    slope_p50 = np.percentile(slp_b, 50, axis=(1, 3)).astype(np.float32)
    slope_p90 = np.percentile(slp_b, 90, axis=(1, 3)).astype(np.float32)
    tpi = (elev - gaussian_filter(elev, sigma=500.0 / CELL_M)).astype(np.float32)

    tf = Affine(CELL_M, 0.0, xmin, 0.0, -CELL_M, ymax)
    road_geoms = []
    for fn in ("NTC_MSRs_Routes.geojson", "NTC_OSM_Highways_UTM11N.geojson"):
        fc = json.loads((TERRAIN_DATA / fn).read_text())
        for feat in fc.get("features", []):
            g = feat.get("geometry")
            if g:
                road_geoms.append((g, 1))
    road_mask = rasterize(road_geoms, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8)
    road_dist = (distance_transform_edt(road_mask == 0) * CELL_M).astype(np.float32)

    playa_fc = json.loads((TERRAIN_DATA / "regional_playas_utm11n.geojson").read_text())
    playa_geoms = [(f["geometry"], 1) for f in playa_fc.get("features", []) if f.get("geometry")]
    playa = (
        rasterize(playa_geoms, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
        if playa_geoms
        else np.zeros((ny, nx), dtype=bool)
    )

    go_width_18 = (2.0 * distance_transform_edt(slope_p90 <= 18.0) * CELL_M).astype(np.float32)
    go_width_30 = (2.0 * distance_transform_edt(slope_p90 <= 30.0) * CELL_M).astype(np.float32)

    np.savez_compressed(
        cache_file,
        elev=elev,
        slope_p25=slope_p25,
        slope_p50=slope_p50,
        slope_p90=slope_p90,
        tpi=tpi,
        road_dist=road_dist,
        playa=playa.astype(np.uint8),
        go_width_18=go_width_18,
        go_width_30=go_width_30,
    )
    return {
        "gx": gx,
        "gy": gy,
        "elev": elev,
        "slope_p25": slope_p25,
        "slope_p50": slope_p50,
        "slope_p90": slope_p90,
        "tpi": tpi,
        "road_dist": road_dist,
        "playa": playa,
        "go_width_18": go_width_18,
        "go_width_30": go_width_30,
    }


def _sample_polyline_xy(pts: list[list[float]] | list[tuple[float, float]], step_m: float = 150.0) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return [(float(pts[0][0]), float(pts[0][1]))] if pts else []
    out: list[tuple[float, float]] = []
    for p1, p2 in zip(pts[:-1], pts[1:]):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        d = math.hypot(dx, dy)
        n = max(1, int(math.ceil(d / step_m)))
        for i in range(n):
            t = i / n
            out.append((float(p1[0] + t * dx), float(p1[1] + t * dy)))
    out.append((float(pts[-1][0]), float(pts[-1][1])))
    return out


def _poly_length_km(pts: list[tuple[float, float]]) -> float:
    if len(pts) < 2:
        return 0.0
    arr = np.asarray(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    return float(np.hypot(diffs[:, 0], diffs[:, 1]).sum() / 1000.0)


def _sample_raster_stats(grid: dict[str, Any], pts: list[tuple[float, float]]) -> dict[str, Any]:
    xmin, ymin, xmax, ymax = THEATER_BOUNDS
    ny, nx = grid["elev"].shape
    sampled = _sample_polyline_xy(pts, step_m=150.0)
    arr = np.asarray(sampled, dtype=np.float64)
    cols = np.clip(np.round((arr[:, 0] - (xmin + 0.5 * CELL_M)) / CELL_M).astype(int), 0, nx - 1)
    rows = np.clip(np.round(((ymax - 0.5 * CELL_M) - arr[:, 1]) / CELL_M).astype(int), 0, ny - 1)

    el = grid["elev"][rows, cols]
    s25 = grid["slope_p25"][rows, cols]
    s50 = grid["slope_p50"][rows, cols]
    s90 = grid["slope_p90"][rows, cols]
    tpi = grid["tpi"][rows, cols]
    rd = grid["road_dist"][rows, cols]
    pl = grid["playa"][rows, cols]
    w18 = grid["go_width_18"][rows, cols]
    w30 = grid["go_width_30"][rows, cols]

    # Effective corridor width uses 18 deg GO width where positive, else dismount 30 deg width
    w_eff = np.where(w18 > 0, w18, w30 * 0.45)

    return {
        "length_km": round(max(0.2, _poly_length_km(pts)), 2),
        "min_width_m": round(float(np.percentile(w_eff, 10)), 1),
        "avg_width_m": round(float(np.mean(w_eff)), 1),
        "elev_min_m": round(float(np.min(el)), 1),
        "elev_max_m": round(float(np.max(el)), 1),
        "slope_p25_deg": round(float(np.percentile(s25, 50)), 2),
        "slope_p50_deg": round(float(np.percentile(s50, 50)), 2),
        "slope_p90_deg": round(float(np.percentile(s90, 90)), 2),
        "tpi_mean_m": round(float(np.mean(tpi)), 1),
        "playa_frac": round(float(np.mean(pl)), 2),
        "road_overlap_frac": round(float(np.mean(rd <= 250.0)), 2),
        "road_dist_p90_m": round(float(np.percentile(rd, 90)), 1),
    }


def _classify_region(cx: float, cy: float) -> str:
    if cy >= 3915000.0:
        return "NORTH_CORRIDOR_GRANITE_DRINKWATER"
    if cy <= 3901500.0:
        return "SOUTH_CORRIDOR_WHALE_LANGFORD"
    return "CENTRAL_CORRIDOR_RAZISH_SIBERIA"


def _flatten_mcoo_geom(geom: dict[str, Any]) -> list[tuple[float, float]]:
    if geom["type"] == "LineString":
        return [(float(c[0]), float(c[1])) for c in geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        # Pick ONLY the longest centerline segment; discard arrowhead tick segments!
        segs = [[(float(c[0]), float(c[1])) for c in seg] for seg in geom["coordinates"] if len(seg) >= 2]
        if not segs:
            return []
        return max(segs, key=_poly_length_km)
    return []


# Curated Basin & Theater Connector Spines anchoring the 14 MCOO + Raven Special Pass Defiles
THEATER_BASIN_CONNECTORS: list[dict[str, Any]] = [
    {
        "mc_id": "MC_BASIN_BICYCLE_LAKE",
        "name": "RUBA - Bicycle Lake Staging Basin",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BDE",
        "pts": [[530900, 3900600], [532200, 3902800], [532600, 3905200]],
        "desc": "Broad western assembly basin from RUBA across Bicycle Lake playa to Debnam & Pioneer gates.",
    },
    {
        "mc_id": "MC_BASIN_CRASH_RAZISH",
        "name": "Crash Hill - K1 Razish Valley Basin",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BN",
        "pts": [[533400, 3905800], [537200, 3907400], [541000, 3908900], [544000, 3910100]],
        "desc": "Primary Central Corridor valley from Debnam Pass exit through EA Iron/Crash Hill to K1 Razish hub.",
    },
    {
        "mc_id": "MC_BASIN_CENTRAL_SIBERIA",
        "name": "Razish - Siberia - East Range Basin",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BDE",
        "pts": [[544000, 3910100], [547800, 3908600], [551000, 3908400], [555500, 3908600]],
        "desc": "Wide high-speed central basin connecting K1 Razish, John Wayne, Siberia crossroads, and Barasu.",
    },
    {
        "mc_id": "MC_BASIN_LANGFORD_SOUTH",
        "name": "RUBA South - Langford Basin (MSR Nelson W)",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BDE",
        "pts": [[531800, 3899500], [536600, 3895200], [541800, 3895800], [546500, 3897400]],
        "desc": "Southern open maneuver basin leading east toward K4 Whale Gap & No Name Valley.",
    },
    {
        "mc_id": "MC_BASIN_EAST_TIEFORT_NTURN",
        "name": "VOD East Exit -> NAI 312 North Turn Basin",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BN",
        "pts": [[540800, 3900600], [544400, 3900800], [548000, 3902200], [550400, 3904800]],
        "desc": "Crucial 8km-wide <5 deg basin turning north past Tiefort's eastern cliff directly into John Wayne & Siberia without entering K4 Whale Gap.",
    },
    {
        "mc_id": "MC_BASIN_BITTER_SPRINGS_NTURN",
        "name": "K4 Whale Exit - Bitter Springs North Hook",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BN",
        "pts": [[548800, 3898600], [551000, 3900800], [552400, 3903800], [553200, 3905800]],
        "desc": "Post-Whale Gap north-turning hook east of Tiefort into School Bus Wadi & Barasu.",
    },
    {
        "mc_id": "MC_BASIN_NELSON_SOUTH_WHALE",
        "name": "MSR Nelson Southern Whale Skirt",
        "corridor_type": "VALLEY_CO_MC",
        "echelon_capacity": "BN",
        "pts": [[541800, 3894500], [546500, 3893800], [551500, 3894200], [556500, 3894600]],
        "desc": "Paved/graded MSR Nelson highway skirting south of The Whale toward Alvord South Gap.",
    },
    {
        "mc_id": "MC_BASIN_NORTH_PIONEER_DRINKWATER",
        "name": "FOB Denver - Drinkwater West Valley",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BN",
        "pts": [[531600, 3908100], [536000, 3913500], [541000, 3918500], [544200, 3920000]],
        "desc": "Northern avenue north of K8 CHOD Hill feeding West Granite & Drinkwater approaches.",
    },
    {
        "mc_id": "MC_BASIN_IRON_TRIANGLE_GRANITE",
        "name": "Razish North - Iron Triangle - Granite Approach",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BN",
        "pts": [[543800, 3910600], [543200, 3915600], [546800, 3918000]],
        "desc": "North-central valley corridor threading Iron Triangle up to Granite Pass throat.",
    },
    {
        "mc_id": "MC_BASIN_BARASU_ALPHA_NE",
        "name": "Siberia / Barasu - Alpha/Bravo Approach Basin",
        "corridor_type": "BASIN_BN_MC",
        "echelon_capacity": "BDE",
        "pts": [[552000, 3908600], [552800, 3914500], [552500, 3920500]],
        "desc": "Eastern high-speed north-south runway linking Siberia/Barasu to Alpha & Bravo Passes.",
    },
]


def _nearest_kt(x: float, y: float, kts: list[tuple[str, float, float]]) -> str | None:
    if not kts:
        return None
    best = min(kts, key=lambda k: (k[1] - x) ** 2 + (k[2] - y) ** 2)
    return best[0] if math.hypot(best[1] - x, best[2] - y) <= 7500.0 else None


def populate_db3(conn: sqlite3.Connection) -> dict[str, int]:
    """Populate DB 3 Fort Irwin key terrain, MSRs, MCs, vehicle trafficability, and graph edges."""
    grid = _load_or_build_theater_grid()

    # 1. Key Terrain K1-K16
    kt_fc = json.loads((TERRAIN_DATA / "NTC_Numbered_Key_Terrain_K1_K16.geojson").read_text())
    kt_rows = []
    kt_pts: list[tuple[str, float, float]] = []
    for f in kt_fc.get("features", []):
        p = f.get("properties", {})
        c = f["geometry"]["coordinates"]
        kid = str(p["Designator"])
        kt_rows.append((kid, str(p["Name"]), float(c[0]), float(c[1]), float(p.get("Lidar_Elev_m") or 0.0), str(p.get("MGRS") or ""), 1 if p.get("Decisive_Terrain") else 0, str(p.get("Description") or "")))
        kt_pts.append((kid, float(c[0]), float(c[1])))
    conn.executemany(
        "INSERT INTO key_terrain (kt_id, name, x, y, elev_m, mgrs, decisive, description) VALUES (?,?,?,?,?,?,?,?)",
        kt_rows,
    )

    # 2. MSR Routes & Mountain Trails
    msr_rows = []
    for fn, cls_name in (
        ("NTC_MSRs_Routes.geojson", "MSR_ASR"),
        ("NTC_Tactical_Mountain_Trails_and_Outlets.geojson", "MOUNTAIN_TRAIL"),
    ):
        fc = json.loads((TERRAIN_DATA / fn).read_text())
        for f in fc.get("features", []):
            p = f.get("properties", {})
            name = str(p.get("Designator") or p.get("Name"))
            mid = _slug_id("RTE", name)
            pts = [(float(c[0]), float(c[1])) for c in f["geometry"]["coordinates"]]
            st = _sample_raster_stats(grid, pts)
            msr_rows.append((mid, name, cls_name, str(p.get("Surface") or p.get("Type") or "graded"), st["length_km"], st["slope_p90_deg"], json.dumps(pts)))
    conn.executemany(
        "INSERT INTO msr_routes (msr_id, name, route_class, surface, length_km, slope_p90_deg, geometry_json) VALUES (?,?,?,?,?,?,?)",
        msr_rows,
    )

    # 3. Enemy Air Avenues (14)
    air_fc = json.loads((TERRAIN_DATA / "NTC_MCOO_Enemy_Air_Avenues.geojson").read_text())
    air_rows = []
    for f in air_fc.get("features", []):
        p = f["properties"]
        air_rows.append((f"AIR_{int(p['id']):02d}", str(p["name"]), str(p.get("type", "AIR_AA")), float(p["utm_easting"]), float(p["utm_northing"]), float(p.get("rotation_deg", 270.0))))
    conn.executemany(
        "INSERT INTO air_corridors (air_id, name, corridor_role, utm_easting, utm_northing, rotation_deg) VALUES (?,?,?,?,?,?)",
        air_rows,
    )

    # 4. Mobility Corridors (14 MCOO + non-duplicate Raven Special Passes + 10 Theater Basin Connectors)
    mc_entries: list[dict[str, Any]] = []
    seen_names_norm: set[str] = set()

    mcoo_fc = json.loads((TERRAIN_DATA / "NTC_Army_MCOO_Mobility_Corridors.geojson").read_text())
    for f in mcoo_fc.get("features", []):
        p = f["properties"]
        name = str(p["Name"])
        pts = _flatten_mcoo_geom(f["geometry"])
        if len(pts) < 2:
            continue
        low = name.lower()
        seen_names_norm.add(low.split()[0] + " " + (low.split()[1] if len(low.split()) > 1 else ""))
        ctype = "DEFILE_CHOKE" if any(k in low for k in ("gap", "pass", "choke", "breach")) else ("WADI_CUT" if any(k in low for k in ("wadi", "cut", "canyon", "valley")) else "INFIL_SPUR")
        mc_entries.append({
            "mc_id": _slug_id("MC_MCOO", name),
            "name": name,
            "source": "NTC_Army_MCOO_Mobility_Corridors.geojson",
            "type": ctype,
            "ech": "CO",
            "pts": pts,
            "desc": str(p.get("Description") or ""),
        })

    raven_fc = json.loads((TERRAIN_DATA / "NTC_Raven_Special_Pass_Corridors.geojson").read_text())
    for f in raven_fc.get("features", []):
        p = f["properties"]
        name = str(p["Name"])
        low = name.lower()
        # Deduplicate against already ingested MCOO passes
        prefix = low.split()[0] + " " + (low.split()[1] if len(low.split()) > 1 else "")
        if any(prefix in s or s in low for s in seen_names_norm) or any(w in low for w in ("whale gap", "alpha pass", "bravo pass", "debnam", "alvord", "school bus", "porta potti", "barium")):
            continue
        raw_pts = [(float(c[0]), float(c[1])) for c in f["geometry"]["coordinates"]]
        if len(raw_pts) < 2:
            continue
        simp = LineString(raw_pts).simplify(50.0, preserve_topology=True)
        pts = [(float(x), float(y)) for x, y in simp.coords]
        if len(pts) < 2:
            continue
        mc_entries.append({
            "mc_id": _slug_id("MC_PASS", name),
            "name": f"{name} Corridor",
            "source": "NTC_Raven_Special_Pass_Corridors.geojson",
            "type": "DEFILE_CHOKE" if "pass" in low or "gap" in low else "WADI_CUT",
            "ech": "CO",
            "pts": pts,
            "desc": f"Raven Special Tactical Corridor ({name})",
        })

    for b in THEATER_BASIN_CONNECTORS:
        # Automatically route each theater basin spine along true minimum-slope valley DEM floor
        slp_c = grid["slope_p90"][::2, ::2]
        rd_c = grid["road_dist"][::2, ::2]
        gx_c = grid["gx"][::2]
        gy_c = grid["gy"][::2]
        xx_c, yy_c = np.meshgrid(gx_c, gy_c)
        if not hasattr(_load_or_build_theater_grid, "_valley_graph"):
            g_val = nx.Graph()
            ny_c, nx_c = slp_c.shape
            for r in range(ny_c):
                if gy_c[r] < 3890000.0 or gy_c[r] > 3926000.0:
                    continue
                for c in range(nx_c):
                    if gx_c[c] < 525000.0 or gx_c[c] > 562000.0 or slp_c[r, c] > 26.0:
                        continue
                    c1 = 1.0 + 0.15 * (float(slp_c[r, c]) ** 2) * (0.55 if rd_c[r, c] <= 200.0 else 1.0)
                    for dr, dc in ((1, 0), (0, 1), (1, 1), (1, -1)):
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < ny_c and 0 <= nc < nx_c and slp_c[nr, nc] <= 26.0:
                            c2 = 1.0 + 0.15 * (float(slp_c[nr, nc]) ** 2) * (0.55 if rd_c[nr, nc] <= 200.0 else 1.0)
                            step = 200.0 * (math.sqrt(2.0) if dr and dc else 1.0)
                            g_val.add_edge((r, c), (nr, nc), weight=step * 0.5 * (c1 + c2))
            _load_or_build_theater_grid._valley_graph = (g_val, gx_c, gy_c, xx_c, yy_c, slp_c, nx_c)

        g_val, gx_c, gy_c, xx_c, yy_c, slp_c, nx_c = _load_or_build_theater_grid._valley_graph

        def _snap_val(pt_xy: list[float]) -> tuple[int, int]:
            d2 = (xx_c - pt_xy[0]) ** 2 + (yy_c - pt_xy[1]) ** 2 + np.where(slp_c > 16.0, 1e12, 0.0)
            idx = int(np.argmin(d2))
            return idx // nx_c, idx % nx_c

        s_rc = _snap_val(b["pts"][0])
        e_rc = _snap_val(b["pts"][-1])
        node_path = nx.shortest_path(g_val, s_rc, e_rc, weight="weight")
        routed_pts = [(float(gx_c[c]), float(gy_c[r])) for r, c in node_path[::4]]
        routed_pts.append((float(gx_c[e_rc[1]]), float(gy_c[e_rc[0]])))

        mc_entries.append({
            "mc_id": b["mc_id"],
            "name": b["name"],
            "source": "THEATER_DEM_100M_GRAPH",
            "type": b["corridor_type"],
            "ech": b["echelon_capacity"],
            "pts": routed_pts,
            "desc": b["desc"],
        })

    mc_rows = []
    mc_stats_map: dict[str, dict[str, Any]] = {}
    for entry in mc_entries:
        pts = entry["pts"]
        st = _sample_raster_stats(grid, pts)
        cx = float(np.mean([c[0] for c in pts]))
        cy = float(np.mean([c[1] for c in pts]))
        # Upgrade corridor_type / echelon cleanly if measured terrain width >=1500m
        ech = entry["ech"]
        if st["min_width_m"] >= 1500.0 and entry["type"] == "BASIN_BN_MC":
            ech = "BN" if ech == "BN" else "BDE"
        mc_rows.append((
            entry["mc_id"],
            entry["name"],
            entry["source"],
            entry["type"],
            ech,
            _classify_region(cx, cy),
            round(pts[0][0], 1),
            round(pts[0][1], 1),
            round(pts[-1][0], 1),
            round(pts[-1][1], 1),
            round(cx, 1),
            round(cy, 1),
            st["length_km"],
            st["min_width_m"],
            st["avg_width_m"],
            st["elev_min_m"],
            st["elev_max_m"],
            st["slope_p50_deg"],
            st["slope_p90_deg"],
            st["tpi_mean_m"],
            st["playa_frac"],
            st["road_overlap_frac"],
            _nearest_kt(cx, cy, kt_pts),
            entry["desc"],
            json.dumps(pts),
        ))
        mc_stats_map[entry["mc_id"]] = st

    conn.executemany(
        """INSERT INTO mobility_corridors (
            mc_id, name, source_layer, corridor_type, echelon_capacity, region,
            start_x, start_y, end_x, end_y, centroid_x, centroid_y,
            length_km, min_width_m, avg_width_m, elev_min_m, elev_max_m,
            slope_p50_deg, slope_p90_deg, tpi_mean_m, playa_frac, road_overlap_frac,
            nearest_kt_id, description, geometry_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        mc_rows,
    )

    # 5. Relational Trafficability Matrix (Every DB3 MC x 7 Representative DB2 Vehicles)
    rep_ids = ("M1301_ISV", "MBCT_DISMOUNT_INF", "STRYKER_M1126", "BTR_80A", "BMP_3M", "T_90M", "HOW_2A65")
    q_marks = ",".join("?" * len(rep_ids))
    veh_rows = conn.execute(
        f"""SELECT vehicle_id, mobility_class, max_slope_deg, max_road_speed_kmh,
                   max_offroad_speed_kmh, road_tether_m, width_m
            FROM vehicles WHERE vehicle_id IN ({q_marks})""",
        rep_ids,
    ).fetchall()
    veh_info = {r[0]: r for r in veh_rows}

    traff_rows = []
    for mc_id, st in mc_stats_map.items():
        s90 = st["slope_p90_deg"]
        s50 = st["slope_p50_deg"]
        s25 = st["slope_p25_deg"]
        road_frac = st["road_overlap_frac"]
        road_p90 = st["road_dist_p90_m"]
        min_w = st["min_width_m"]
        length_km = st["length_km"]
        infil_crag_cut = (min_w < 150.0) and (s90 >= 24.0)
        on_road_pass = (not infil_crag_cut) and ((road_frac >= 0.35) or (min_w >= 180.0 and s50 <= 10.5))
        eff_pass_slope = 0.5 * s50 + 0.5 * s25

        # Precompute vehicle GO vs BTR-80A / T-90M to flag ISV asymmetry
        def eval_veh(vid: str) -> tuple[str, float, float, float, str]:
            _, mcls, mslp, spd_r, spd_off, rtether, vwidth = veh_info[vid]
            if mcls == "DISMOUNT_FOOT":
                if s90 <= mslp:
                    eff = 4.2 if s50 <= 12.0 else 3.2
                    rating = "GO" if s90 <= 24.0 else "SLOW_GO"
                else:
                    eff = 2.0
                    rating = "SLOW_GO"
                t_min = (length_km / eff) * 60.0
                return rating, round(eff, 1), round(t_min, 1), round(t_min * 1.15, 1), f"Foot p90={s90:.1f}deg<=35deg"

            # Road/tank-trail passes evaluate slope on the pass floor instead of adjacent cliff walls (p90)
            slope_chk = eff_pass_slope if on_road_pass else s90
            tether_fail = (not on_road_pass) and (rtether is not None) and (road_p90 > rtether)
            choke_narrow = (min_w < 120.0) and (vwidth or 2.5) > 2.6 and (s90 > mslp * 0.85)
            if slope_chk > mslp + 5.0 or (tether_fail and slope_chk > mslp * 0.9):
                if mcls == "WHEELED_UNARMORED_ISV" and s50 <= mslp:
                    eff = 18.0
                    rating = "DISMOUNT_ONLY"
                    t_min = (length_km / eff) * 60.0
                    return rating, round(eff, 1), round(t_min, 1), round(t_min * 1.8, 1), f"ISV halts for dismount walk (p90={s90:.1f}deg)"
                return "NO_GO", 0.0, 999.0, 999.0, f"Vetoed: chk={slope_chk:.1f}deg>{mslp:.0f}deg or tether={road_p90:.0f}m"

            if on_road_pass and (min_w <= 250.0 or s90 > 18.0):
                rating = "SLOW_GO"
                factor = 0.52 if mslp >= 18.0 else 0.45
                base_spd = factor * (road_frac * (spd_r or 60.0) + (1.0 - road_frac) * (spd_off or 25.0))
                rat = f"Pass-floor GO/Slow-Go defile (floor={eff_pass_slope:.1f}d, wall p90={s90:.1f}d, road={road_frac*100:.0f}%)"
            elif slope_chk > mslp or tether_fail or choke_narrow:
                rating = "SLOW_GO"
                base_spd = 0.55 * (road_frac * (spd_r or 60.0) + (1.0 - road_frac) * (spd_off or 25.0))
                rat = f"Slowed by slope={slope_chk:.1f}deg / road={road_frac*100:.0f}%"
            else:
                rating = "GO"
                base_spd = 0.80 * (road_frac * (spd_r or 60.0) + (1.0 - road_frac) * (spd_off or 25.0))
                rat = f"Clear GO (slope={slope_chk:.1f}deg<=limit {mslp:.0f}deg)"
            eff = max(6.0, base_spd)
            t_min = (length_km / eff) * 60.0
            # BN column (40 veh @ 50m + choke pinch penalty)
            col_len_km = 2.0 * (2.2 if min_w < 350.0 else 1.0)
            bn_comp = ((length_km + col_len_km) / eff) * 60.0
            return rating, round(eff, 1), round(t_min, 1), round(bn_comp, 1), rat

        res_by_v = {vid: eval_veh(vid) for vid in rep_ids}
        apc_rat, _, apc_t, _, _ = res_by_v["BTR_80A"]
        tank_rat, _, tank_t, _, _ = res_by_v["T_90M"]

        for vid, (rat, eff, t_min, bn_comp, txt) in res_by_v.items():
            asym = 0
            if vid in ("M1301_ISV", "MBCT_DISMOUNT_INF") and rat in ("GO", "SLOW_GO", "DISMOUNT_ONLY"):
                if apc_rat == "NO_GO" or tank_rat == "NO_GO" or (apc_t > 0 and t_min > 0 and apc_t / max(0.5, t_min) >= 1.6):
                    asym = 1
            traff_rows.append((mc_id, vid, rat, eff, t_min, bn_comp, asym, txt))

    conn.executemany(
        """INSERT INTO mc_vehicle_trafficability (
            mc_id, vehicle_id, trafficability_rating, effective_speed_kmh,
            transit_time_min, bn_defile_compression_min, isv_asymmetry_flag, rationale
        ) VALUES (?,?,?,?,?,?,?,?)""",
        traff_rows,
    )

    # 6. Explicit Corridor Connectivity Graph Edges
    valid_mcs = {r[0] for r in mc_rows}
    raw_edges = [
        ("E01", "MC_BASIN_BICYCLE_LAKE", "MC_MCOO_DEBNAM_PASS_ENTRANCE_CHANNEL", "Debnam West Gate", 531500, 3904500, "THROUGH"),
        ("E02", "MC_MCOO_DEBNAM_PASS_ENTRANCE_CHANNEL", "MC_BASIN_CRASH_RAZISH", "Debnam East Exit", 533400, 3905800, "CHOKE_EXIT"),
        ("E03", "MC_BASIN_CRASH_RAZISH", "MC_MCOO_HIDDEN_VALLEY_INFILTRATION_CHANNEL", "K1 Razish N Bypass", 544000, 3908200, "BYPASS"),
        ("E04", "MC_BASIN_CRASH_RAZISH", "MC_PASS_JOHN_WAYNE_PASS", "John Wayne Spur", 542200, 3907200, "LATERAL_SWITCH"),
        ("E05", "MC_BASIN_CRASH_RAZISH", "MC_PASS_CLINT_EASTWOOD_PASS", "Clint Eastwood Pass", 543900, 3908300, "THROUGH"),
        ("E06", "MC_MCOO_HIDDEN_VALLEY_INFILTRATION_CHANNEL", "MC_MCOO_SIBERIAN_SADDLE_INFILTRATION_CHANNEL", "Siberia Ridge Saddle", 547500, 3907200, "BYPASS"),
        ("E07", "MC_MCOO_SIBERIAN_SADDLE_INFILTRATION_CHANNEL", "MC_BASIN_CENTRAL_SIBERIA", "Siberia Crossroads", 549500, 3908000, "CHOKE_EXIT"),
        ("E08", "MC_PASS_CLINT_EASTWOOD_PASS", "MC_BASIN_CENTRAL_SIBERIA", "Central Valley Merge", 547200, 3908500, "THROUGH"),
        ("E09", "MC_BASIN_CENTRAL_SIBERIA", "MC_BASIN_BARASU_ALPHA_NE", "Barasu North Split", 552500, 3908600, "THROUGH"),
        ("E10", "MC_BASIN_BARASU_ALPHA_NE", "MC_MCOO_781_BOWL_INFILTRATION_CHANNEL", "781 Bowl Cut", 551800, 3909400, "BYPASS"),
        ("E11", "MC_BASIN_BARASU_ALPHA_NE", "MC_MCOO_ALPHA_PASS_BREACH_CHANNEL", "Alpha Pass Gate", 552500, 3920800, "THROUGH"),
        ("E12", "MC_BASIN_BARASU_ALPHA_NE", "MC_MCOO_BRAVO_PASS_ARMOR_CHANNEL", "Bravo Pass Gate", 552700, 3920000, "THROUGH"),
        ("E13", "MC_MCOO_BRAVO_PASS_ARMOR_CHANNEL", "MC_MCOO_BARIUM_PASS_PASSAGE_CHANNEL", "Barium East Exit", 554500, 3919800, "CHOKE_EXIT"),
        ("E14", "MC_BASIN_BICYCLE_LAKE", "MC_BASIN_NORTH_PIONEER_DRINKWATER", "FOB Denver Turn", 531600, 3907800, "LATERAL_SWITCH"),
        ("E15", "MC_BASIN_NORTH_PIONEER_DRINKWATER", "MC_BASIN_IRON_TRIANGLE_GRANITE", "Drinkwater South Seam", 542500, 3916200, "THROUGH"),
        ("E16", "MC_BASIN_CRASH_RAZISH", "MC_BASIN_IRON_TRIANGLE_GRANITE", "K1 Razish -> Granite", 543800, 3910600, "LATERAL_SWITCH"),
        ("E17", "MC_BASIN_IRON_TRIANGLE_GRANITE", "MC_PASS_GRANITE_PASS", "Granite Throat", 547200, 3918000, "THROUGH"),
        ("E18", "MC_BASIN_IRON_TRIANGLE_GRANITE", "MC_PASS_WEST_GRANITE_PASS", "West Granite Saddle", 546500, 3918100, "BYPASS"),
        ("E19", "MC_BASIN_BICYCLE_LAKE", "MC_BASIN_LANGFORD_SOUTH", "RUBA South Gate", 533000, 3898500, "LATERAL_SWITCH"),
        ("E20", "MC_BASIN_LANGFORD_SOUTH", "MC_MCOO_TV_HILL_LANGFORD_CHOKE_GAP", "TV Hill Choke", 537600, 3894500, "THROUGH"),
        ("E21", "MC_MCOO_TV_HILL_LANGFORD_CHOKE_GAP", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "No Name -> K4", 545500, 3897200, "THROUGH"),
        ("E22", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "MC_BASIN_BITTER_SPRINGS_NTURN", "K4 East Debouch", 548800, 3898600, "CHOKE_EXIT"),
        ("E23", "MC_BASIN_BITTER_SPRINGS_NTURN", "MC_MCOO_SCHOOL_BUS_WADI_INFILTRATION_CHANNEL", "NAI 312 -> School Bus", 552600, 3904800, "LATERAL_SWITCH"),
        ("E24", "MC_MCOO_SCHOOL_BUS_WADI_INFILTRATION_CHANNEL", "MC_BASIN_CENTRAL_SIBERIA", "Barasu West Merge", 553500, 3907400, "CHOKE_EXIT"),
        ("E25", "MC_BASIN_LANGFORD_SOUTH", "MC_MCOO_YELLOW_BRICK_ROAD_DEFILADE_CHANNEL", "Mt Olympus South Spur", 538000, 3897400, "BYPASS"),
        ("E26", "MC_MCOO_YELLOW_BRICK_ROAD_DEFILADE_CHANNEL", "MC_MCOO_VALLEY_OF_DEATH_DEFILADE_CUT", "YBR -> VOD Gate", 540200, 3898800, "BYPASS"),
        ("E27", "MC_MCOO_VALLEY_OF_DEATH_DEFILADE_CUT", "MC_BASIN_EAST_TIEFORT_NTURN", "VOD East Outlet", 542200, 3900400, "CHOKE_EXIT"),
        ("E28", "MC_BASIN_EAST_TIEFORT_NTURN", "MC_PASS_JOHN_WAYNE_PASS", "NAI 312 -> JW Pass", 548500, 3905200, "LATERAL_SWITCH"),
        ("E29", "MC_BASIN_EAST_TIEFORT_NTURN", "MC_BASIN_CENTRAL_SIBERIA", "Siberia Direct North", 550400, 3906200, "THROUGH"),
        ("E30", "MC_BASIN_LANGFORD_SOUTH", "MC_BASIN_NELSON_SOUTH_WHALE", "Nelson South Fork", 541800, 3894500, "LATERAL_SWITCH"),
        ("E31", "MC_BASIN_NELSON_SOUTH_WHALE", "MC_MCOO_ALVORD_SOUTH_GAP_INFILTRATION_CHANNE", "Alvord South Turn", 556500, 3894200, "BYPASS"),
        ("E32", "MC_MCOO_ALVORD_SOUTH_GAP_INFILTRATION_CHANNE", "MC_MCOO_PORTA_POTTI_WADI_CANYON_CHANNEL", "East Wadi Link", 557200, 3903800, "THROUGH"),
        ("E33", "MC_MCOO_PORTA_POTTI_WADI_CANYON_CHANNEL", "MC_BASIN_CENTRAL_SIBERIA", "Porta Potti North Exit", 556000, 3907500, "CHOKE_EXIT"),
    ]
    edge_rows = [e + (1,) for e in raw_edges if e[1] in valid_mcs and e[2] in valid_mcs]
    conn.executemany(
        """INSERT INTO mc_graph_edges (
            edge_id, from_mc_id, to_mc_id, junction_name, junction_x, junction_y, turn_type, bidirectional
        ) VALUES (?,?,?,?,?,?,?,?)""",
        edge_rows,
    )

    return {
        "key_terrain": len(kt_rows),
        "msr_routes": len(msr_rows),
        "air_corridors": len(air_rows),
        "mobility_corridors": len(mc_rows),
        "mc_vehicle_trafficability": len(traff_rows),
        "mc_graph_edges": len(edge_rows),
    }
