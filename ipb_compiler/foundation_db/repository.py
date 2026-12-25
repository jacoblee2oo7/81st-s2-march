"""Typed Python Repository over the 4-Stage Relational IPB Foundation SQLite Database."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "db" / "ntc_ipb_foundation.sqlite"


class IPBFoundationDB:
    """Read-only analytical query repository enforcing strict relational schema contracts."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"IPB foundation DB not found at {self.db_path}; run foundation_db.build_all")
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "IPBFoundationDB":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def integrity_audit(self) -> dict[str, Any]:
        """Run SQLite PRAGMA foreign_key_check & table counts."""
        fk_errors = [dict(r) for r in self.conn.execute("PRAGMA foreign_key_check;").fetchall()]
        tables = [
            r[0]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        counts = {t: int(self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}
        return {"fk_errors": fk_errors, "table_counts": counts, "ok": len(fk_errors) == 0}

    # --- DB 1 Queries ---
    def get_recon_standoffs(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM v_doctemp_recon_standoff ORDER BY category, doctemp_id").fetchall()]

    def get_doctemp_spacing(self, doctemp_id: str) -> dict[str, Any]:
        tpl = self.conn.execute("SELECT * FROM doctemp_templates WHERE doctemp_id=?", (doctemp_id,)).fetchone()
        if not tpl:
            raise KeyError(f"Unknown doctemp_id: {doctemp_id}")
        rules = [dict(r) for r in self.conn.execute("SELECT * FROM doctemp_spacing_rules WHERE doctemp_id=? ORDER BY rule_id", (doctemp_id,)).fetchall()]
        contacts = [dict(r) for r in self.conn.execute("SELECT * FROM doctemp_contact_layers WHERE doctemp_id=? ORDER BY seq_order", (doctemp_id,)).fetchall()]
        dsms = [dict(r) for r in self.conn.execute("SELECT * FROM doctemp_dsm_rules WHERE doctemp_id=? ORDER BY dsm_id", (doctemp_id,)).fetchall()]
        return {"template": dict(tpl), "spacing_rules": rules, "contact_layers": contacts, "dsm_rules": dsms}

    # --- DB 2 Queries ---
    def get_vehicle(self, vehicle_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM vehicles WHERE vehicle_id=?", (vehicle_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown vehicle_id: {vehicle_id}")
        return dict(row)

    def get_force_envelope(self, force_id: str) -> dict[str, Any]:
        fp = self.conn.execute("SELECT * FROM force_profiles WHERE force_id=?", (force_id,)).fetchone()
        if not fp:
            raise KeyError(f"Unknown force_id: {force_id}")
        equip = [
            dict(r)
            for r in self.conn.execute(
                """SELECT fpe.*, v.short_name, v.mobility_class, v.max_slope_deg, v.road_tether_m
                   FROM force_profile_equipment fpe
                   JOIN vehicles v ON fpe.vehicle_id = v.vehicle_id
                   WHERE fpe.force_id=?""",
                (force_id,),
            ).fetchall()
        ]
        return {"profile": dict(fp), "equipment": equip}

    # --- DB 2b ORBAT Recursive Queries ---
    def get_orbat_unit(self, unit_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM v_orbat_unit_summary WHERE unit_id=?", (unit_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown orbat unit_id: {unit_id}")
        return dict(row)

    def get_orbat_equipment_rollup(self, unit_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT r.*, v.df_eff_range_m, v.df_max_range_m, v.if_min_range_m, v.if_max_range_m,
                      v.atgm_range_m, v.ada_range_m, v.sensor_range_m, v.ew_range_m,
                      v.max_slope_deg, v.road_tether_m, v.dwell_limber_s, v.primary_weapon
               FROM v_orbat_equipment_rollup r
               JOIN vehicles v ON r.vehicle_id = v.vehicle_id
               WHERE r.ancestor_id=?
               ORDER BY r.qty_authorized DESC, r.vehicle_id""",
            (unit_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_orbat_subtree(self, root_unit_id: str, max_depth: int | None = None) -> list[dict[str, Any]]:
        if not self.conn.execute("SELECT 1 FROM orbat_units WHERE unit_id=?", (root_unit_id,)).fetchone():
            raise KeyError(f"Unknown orbat unit_id: {root_unit_id}")
        depth_clause = "" if max_depth is None else "WHERE sub.rel_depth <= ?"
        params: tuple[Any, ...] = (root_unit_id,) if max_depth is None else (root_unit_id, max_depth)
        rows = self.conn.execute(
            f"""WITH RECURSIVE sub AS (
                    SELECT unit_id, 0 AS rel_depth, printf('%04d:%s', sort_order, unit_id) AS path_order
                    FROM orbat_units WHERE unit_id = ?
                    UNION ALL
                    SELECT c.unit_id, s.rel_depth + 1, s.path_order || '/' || printf('%04d:%s', c.sort_order, c.unit_id)
                    FROM orbat_units c
                    JOIN sub s ON c.parent_unit_id = s.unit_id
                )
                SELECT s.*, sub.rel_depth, sub.path_order
                FROM sub
                JOIN v_orbat_unit_summary s ON sub.unit_id = s.unit_id
                {depth_clause}
                ORDER BY sub.path_order""",
            params,
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["top_equipment"] = self.get_orbat_equipment_rollup(d["unit_id"])
            out.append(d)
        return out

    def get_orbat_leaf_elements(self, root_unit_id: str) -> list[dict[str, Any]]:
        subtree = self.get_orbat_subtree(root_unit_id)
        by_id = {u["unit_id"]: u for u in subtree}
        parent_ids = {u["parent_unit_id"] for u in subtree if u["parent_unit_id"]}
        leaves: list[dict[str, Any]] = []
        for u in subtree:
            if u["unit_id"] in parent_ids:
                continue
            eq_rows = self.conn.execute(
                """SELECT eq.*, v.short_name, v.category, v.mobility_class,
                          v.df_eff_range_m, v.if_max_range_m, v.atgm_range_m,
                          v.ada_range_m, v.sensor_range_m, v.ew_range_m,
                          v.max_slope_deg, v.road_tether_m
                   FROM orbat_unit_equipment eq
                   JOIN vehicles v ON eq.vehicle_id = v.vehicle_id
                   WHERE eq.unit_id=?
                   ORDER BY eq.qty_authorized DESC""",
                (u["unit_id"],),
            ).fetchall()
            item = dict(u)
            p = by_id.get(u["parent_unit_id"])
            item["parent_designation"] = p["designation"] if p else None
            item["equipment"] = [dict(er) for er in eq_rows]
            leaves.append(item)
        return leaves

    def get_dtg_recon_for_unit(self, unit_id: str) -> dict[str, Any] | None:
        """Walk upward to parent DTG and return its organic DTG_RECON / division recon element."""
        ancestors = self.conn.execute(
            """WITH RECURSIVE up AS (
                   SELECT unit_id, parent_unit_id, echelon_id, 0 AS up_depth FROM orbat_units WHERE unit_id = ?
                   UNION ALL
                   SELECT p.unit_id, p.parent_unit_id, p.echelon_id, u.up_depth + 1
                   FROM orbat_units p
                   JOIN up u ON p.unit_id = u.parent_unit_id
               )
               SELECT unit_id, echelon_id FROM up ORDER BY up_depth""",
            (unit_id,),
        ).fetchall()
        dtg_id = next((a["unit_id"] for a in ancestors if a["echelon_id"] == "DTG"), None)
        if not dtg_id:
            return None
        row = self.conn.execute(
            """SELECT s.* FROM v_orbat_unit_summary s
               WHERE s.parent_unit_id=? AND (s.echelon_id='DTG_RECON' OR s.branch_type='RECON')
               ORDER BY CASE WHEN s.echelon_id='DTG_RECON' THEN 0 ELSE 1 END, s.sort_order LIMIT 1""",
            (dtg_id,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["top_equipment"] = self.get_orbat_equipment_rollup(d["unit_id"])
        return d

    # --- DB 3 Queries ---
    def get_mobility_corridors(self, region: str | None = None) -> list[dict[str, Any]]:
        if region:
            rows = self.conn.execute("SELECT * FROM mobility_corridors WHERE region=? ORDER BY mc_id", (region,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM mobility_corridors ORDER BY region, mc_id").fetchall()
        return [dict(r) for r in rows]

    def get_isv_asymmetric_corridors(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM v_isv_asymmetric_corridors ORDER BY slope_p90_deg DESC").fetchall()]

    # --- DB 4 Queries ---
    def get_avenue_full_profile(self, aa_id: str) -> dict[str, Any]:
        aa = self.conn.execute("SELECT * FROM avenues_of_approach WHERE aa_id=?", (aa_id,)).fetchone()
        if not aa:
            raise KeyError(f"Unknown aa_id: {aa_id}")
        seq = [
            dict(r)
            for r in self.conn.execute(
                """SELECT s.seq_order, s.segment_role, m.mc_id, m.name, m.corridor_type,
                          m.length_km, m.min_width_m, m.slope_p90_deg, m.geometry_json
                   FROM aa_corridor_sequence s
                   JOIN mobility_corridors m ON s.mc_id = m.mc_id
                   WHERE s.aa_id=? ORDER BY s.seq_order""",
                (aa_id,),
            ).fetchall()
        ]
        calls = [
            dict(r)
            for r in self.conn.execute(
                """SELECT c.call_id, c.title, c.applicability, m.historical_killbox_risk, m.tactical_effect, m.typical_11acr_response
                   FROM aa_call_mappings m
                   JOIN call_lessons c ON m.call_id = c.call_id
                   WHERE m.aa_id=?""",
                (aa_id,),
            ).fetchall()
        ]
        deltas = [
            dict(r)
            for r in self.conn.execute("SELECT * FROM mbct_isv_deltas WHERE aa_id=? ORDER BY delta_id", (aa_id,)).fetchall()
        ]
        return {"avenue": dict(aa), "corridor_sequence": seq, "call_mappings": calls, "mbct_deltas": deltas}

    def get_call_vs_mbct_matrix(self, aa_id: str | None = None) -> list[dict[str, Any]]:
        if aa_id:
            rows = self.conn.execute("SELECT * FROM v_aa_call_mbct_matrix WHERE aa_id=? ORDER BY call_id", (aa_id,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM v_aa_call_mbct_matrix ORDER BY aa_id, call_id").fetchall()
        return [dict(r) for r in rows]

    def get_quadrant_nais(
        self,
        bounds: tuple[float, float, float, float] | None = None,
        quadrant: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if bounds is not None:
            xmin, ymin, xmax, ymax = bounds
            clauses.append("cx >= ? AND cx <= ? AND cy >= ? AND cy <= ?")
            params.extend([xmin, xmax, ymin, ymax])
        if quadrant is not None:
            clauses.append("quadrant = ?")
            params.append(quadrant)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(f"SELECT * FROM quadrant_nais {where_sql} ORDER BY nai_id", params).fetchall()
        return [dict(r) for r in rows]

    def get_corridor_trafficability(self, mc_id: str, vehicle_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            """SELECT t.*, m.name AS mc_name, m.length_km, m.corridor_type, m.min_width_m, m.slope_p90_deg
               FROM mc_vehicle_trafficability t
               JOIN mobility_corridors m ON t.mc_id = m.mc_id
               WHERE t.mc_id=? AND t.vehicle_id=?""",
            (mc_id, vehicle_id),
        ).fetchone()
        return dict(row) if row else None
