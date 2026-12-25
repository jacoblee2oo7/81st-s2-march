"""Runtime Campaign SQLite State Store for 96-Hr NTC Operations, Live BDA & Confirmed Sightings."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import mgrs_to_utm11n, utm11n_to_mgrs

DEFAULT_STATE_DB_PATH = Path(__file__).resolve().parents[2] / "db" / "campaign_state.sqlite"
_SCHEMA_PATH = Path(__file__).resolve().with_name("campaign_schema.sql")
_CAMPAIGN_CORE_BOUNDS = (522000.0, 3890000.0, 560000.0, 3926000.0)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CampaignStateStore:
    """Mutable runtime store keeping BDA logs, confirmed sightings, and campaign snapshots separate from DB 1-4."""

    def __init__(self, db_path: str | Path = DEFAULT_STATE_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.executescript(_SCHEMA_PATH.read_text())
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "CampaignStateStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def integrity_check(self) -> dict[str, Any]:
        fk_errors = [dict(r) for r in self.conn.execute("PRAGMA foreign_key_check;").fetchall()]
        tables = ["campaign_runs", "bda_events", "confirmed_sightings", "campaign_phase_snapshots"]
        counts = {t: int(self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}
        return {"fk_errors": fk_errors, "table_counts": counts, "ok": len(fk_errors) == 0}

    def create_campaign(
        self,
        campaign_id: str,
        name: str,
        blue_unit_id: str = "BDE_81_MBCT",
        blue_aa_ids: list[str] | None = None,
        main_effort_aa_id: str = "AA_BLUE_OPT2_WHALE_HOOK",
        enemy_adaptation_phase: str = "UNADAPTED_DAY1",
        overwrite: bool = False,
    ) -> dict[str, Any]:
        if enemy_adaptation_phase not in ("UNADAPTED_DAY1", "ADAPTED_MBCT"):
            raise ValueError(f"Unsupported enemy_adaptation_phase: {enemy_adaptation_phase}")
        aas = blue_aa_ids or ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"]
        now = _utc_now()
        if overwrite:
            self.conn.execute("DELETE FROM campaign_runs WHERE campaign_id=?", (campaign_id,))
        self.conn.execute(
            """INSERT INTO campaign_runs
               (campaign_id, name, blue_unit_id, blue_aa_ids_json, main_effort_aa_id,
                current_phase_idx, current_hour_h, enemy_adaptation_phase, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 0, 0.0, ?, ?, ?)""",
            (campaign_id, name, blue_unit_id, json.dumps(aas), main_effort_aa_id, enemy_adaptation_phase, now, now),
        )
        self.conn.commit()
        return self.get_campaign(campaign_id)

    def get_campaign(self, campaign_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM campaign_runs WHERE campaign_id=?", (campaign_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown campaign_id: {campaign_id}")
        d = dict(row)
        d["blue_aa_ids"] = json.loads(d["blue_aa_ids_json"])
        return d

    def update_campaign_state(
        self,
        campaign_id: str,
        current_phase_idx: int | None = None,
        current_hour_h: float | None = None,
        enemy_adaptation_phase: str | None = None,
        blue_aa_ids: list[str] | None = None,
        main_effort_aa_id: str | None = None,
    ) -> dict[str, Any]:
        cur = self.get_campaign(campaign_id)
        p_idx = cur["current_phase_idx"] if current_phase_idx is None else int(current_phase_idx)
        hr = cur["current_hour_h"] if current_hour_h is None else float(current_hour_h)
        adapt = cur["enemy_adaptation_phase"] if enemy_adaptation_phase is None else enemy_adaptation_phase
        aas = cur["blue_aa_ids"] if blue_aa_ids is None else blue_aa_ids
        me_aa = cur["main_effort_aa_id"] if main_effort_aa_id is None else main_effort_aa_id
        self.conn.execute(
            """UPDATE campaign_runs
               SET current_phase_idx=?, current_hour_h=?, enemy_adaptation_phase=?,
                   blue_aa_ids_json=?, main_effort_aa_id=?, updated_at=?
               WHERE campaign_id=?""",
            (p_idx, hr, adapt, json.dumps(aas), me_aa, _utc_now(), campaign_id),
        )
        self.conn.commit()
        return self.get_campaign(campaign_id)

    def log_bda(
        self,
        db: IPBFoundationDB,
        campaign_id: str,
        hour_h: float,
        unit_id: str,
        vehicle_id: str | None = None,
        destroyed_qty: int = 0,
        damaged_qty: int = 0,
        attrition_pct: float | None = None,
        source: str = "MFRC_CONTACT",
        mgrs: str | None = None,
        notes: str = "",
    ) -> int:
        self.get_campaign(campaign_id)
        db.get_orbat_unit(unit_id)
        if vehicle_id is not None:
            db.get_vehicle(vehicle_id)
        if destroyed_qty < 0 or damaged_qty < 0:
            raise ValueError("destroyed_qty and damaged_qty must be >= 0")
        if attrition_pct is not None and not (0.0 <= float(attrition_pct) <= 100.0):
            raise ValueError("attrition_pct must be between 0 and 100")

        cur = self.conn.execute(
            """INSERT INTO bda_events
               (campaign_id, hour_h, unit_id, vehicle_id, destroyed_qty, damaged_qty, attrition_pct, source, mgrs, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                campaign_id,
                float(hour_h),
                unit_id,
                vehicle_id,
                int(destroyed_qty),
                int(damaged_qty),
                float(attrition_pct) if attrition_pct is not None else None,
                source,
                mgrs,
                notes,
                _utc_now(),
            ),
        )
        self.conn.execute(
            "UPDATE campaign_runs SET current_hour_h=MAX(current_hour_h, ?), updated_at=? WHERE campaign_id=?",
            (float(hour_h), _utc_now(), campaign_id),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def pin_sighting(
        self,
        db: IPBFoundationDB,
        campaign_id: str,
        hour_h: float,
        unit_id: str,
        x: float | None = None,
        y: float | None = None,
        mgrs: str | None = None,
        confidence: str = "CONFIRMED",
        source: str = "MFRC_SCOUT",
        notes: str = "",
    ) -> dict[str, Any]:
        self.get_campaign(campaign_id)
        db.get_orbat_unit(unit_id)
        if confidence not in ("CONFIRMED", "PROBABLE", "SUSPECTED"):
            raise ValueError(f"Unsupported sighting confidence: {confidence}")

        if mgrs is not None and (x is None or y is None):
            px, py = mgrs_to_utm11n(mgrs)
            mgrs_out = utm11n_to_mgrs(px, py, digits=8)
        elif x is not None and y is not None:
            px, py = float(x), float(y)
            mgrs_out = utm11n_to_mgrs(px, py, digits=8)
        else:
            raise ValueError("pin_sighting requires either mgrs or both x and y")

        xmin, ymin, xmax, ymax = _CAMPAIGN_CORE_BOUNDS
        if not (xmin <= px <= xmax and ymin <= py <= ymax):
            raise ValueError(f"Sighting ({px:.1f}, {py:.1f}) outside CAMPAIGN_CORE bounds {_CAMPAIGN_CORE_BOUNDS}")

        # Auto-match Quadrant NAI containing (px, py)
        matched_nai: str | None = None
        best_dist = float("inf")
        for n in db.get_quadrant_nais():
            if float(n["xmin"]) <= px <= float(n["xmax"]) and float(n["ymin"]) <= py <= float(n["ymax"]):
                d = math.hypot(px - float(n["cx"]), py - float(n["cy"]))
                if d < best_dist:
                    best_dist = d
                    matched_nai = str(n["nai_code"])

        # Deactivate prior sightings for same unit in campaign
        self.conn.execute(
            "UPDATE confirmed_sightings SET active=0 WHERE campaign_id=? AND unit_id=?",
            (campaign_id, unit_id),
        )
        now = _utc_now()
        cur = self.conn.execute(
            """INSERT INTO confirmed_sightings
               (campaign_id, hour_h, unit_id, x, y, mgrs, confidence, nai_code, source, active, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (campaign_id, float(hour_h), unit_id, round(px, 1), round(py, 1), mgrs_out, confidence, matched_nai, source, notes, now),
        )
        self.conn.execute(
            "UPDATE campaign_runs SET current_hour_h=MAX(current_hour_h, ?), updated_at=? WHERE campaign_id=?",
            (float(hour_h), now, campaign_id),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM confirmed_sightings WHERE sighting_id=?", (int(cur.lastrowid),)).fetchone()
        return dict(row)

    def get_active_pins(
        self,
        campaign_id: str,
        allowed_unit_ids: set[str] | list[str] | None = None,
    ) -> dict[str, tuple[float, float]]:
        rows = self.conn.execute(
            """SELECT unit_id, x, y FROM confirmed_sightings
               WHERE campaign_id=? AND confidence='CONFIRMED' AND active=1
               ORDER BY sighting_id""",
            (campaign_id,),
        ).fetchall()
        allowed = set(allowed_unit_ids) if allowed_unit_ids is not None else None
        pins: dict[str, tuple[float, float]] = {}
        for r in rows:
            uid = str(r["unit_id"])
            if allowed is None or uid in allowed:
                pins[uid] = (float(r["x"]), float(r["y"]))
        return pins

    def list_active_sightings(self, campaign_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM confirmed_sightings WHERE campaign_id=? AND active=1 ORDER BY sighting_id",
            (campaign_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def list_bda_events(
        self,
        campaign_id: str,
        max_hour_h: float | None = None,
        exclusive: bool = False,
    ) -> list[dict[str, Any]]:
        if max_hour_h is None:
            rows = self.conn.execute(
                "SELECT * FROM bda_events WHERE campaign_id=? ORDER BY hour_h, event_id",
                (campaign_id,),
            ).fetchall()
        else:
            op = "<" if exclusive else "<="
            rows = self.conn.execute(
                f"SELECT * FROM bda_events WHERE campaign_id=? AND hour_h {op} ? ORDER BY hour_h, event_id",
                (campaign_id, float(max_hour_h)),
            ).fetchall()
        return [dict(r) for r in rows]

    def compute_bda_state(
        self,
        db: IPBFoundationDB,
        campaign_id: str,
        max_hour_h: float | None = None,
        exclusive: bool = False,
    ) -> dict[str, Any]:
        """Fold baseline DB 2b ORBAT equipment + runtime bda_events into exact surviving quantities & slants."""
        self.get_campaign(campaign_id)
        all_units = [r[0] for r in db.conn.execute("SELECT unit_id FROM orbat_units ORDER BY unit_id").fetchall()]
        children_map: dict[str, list[str]] = {u: [] for u in all_units}
        for uid, puid in db.conn.execute("SELECT unit_id, parent_unit_id FROM orbat_units").fetchall():
            if puid and puid in children_map:
                children_map[puid].append(uid)

        desc_leaves: dict[str, list[str]] = {}
        for uid in all_units:
            leaves: list[str] = []
            stack = [uid]
            while stack:
                cur_u = stack.pop()
                ch = children_map.get(cur_u, [])
                if not ch:
                    leaves.append(cur_u)
                else:
                    stack.extend(ch)
            desc_leaves[uid] = sorted(leaves)

        leaf_cur: dict[tuple[str, str], int] = {}
        leaf_auth: dict[tuple[str, str], int] = {}
        leaf_vids: dict[str, list[str]] = {}
        for eq in db.conn.execute("SELECT unit_id, vehicle_id, qty_current, qty_authorized FROM orbat_unit_equipment").fetchall():
            luid, vid = str(eq["unit_id"]), str(eq["vehicle_id"])
            leaf_cur[(luid, vid)] = int(eq["qty_current"])
            leaf_auth[(luid, vid)] = int(eq["qty_authorized"])
            leaf_vids.setdefault(luid, []).append(vid)

        events = self.list_bda_events(campaign_id, max_hour_h=max_hour_h, exclusive=exclusive)
        for ev in events:
            t_uid = str(ev["unit_id"])
            t_vid = ev["vehicle_id"]
            att_pct = ev["attrition_pct"]
            loss_eq = int(ev["destroyed_qty"]) + int(round(0.5 * int(ev["damaged_qty"])))
            leaves = desc_leaves.get(t_uid, [t_uid])

            if t_vid is not None:
                keys = [(luid, t_vid) for luid in leaves if (luid, t_vid) in leaf_cur]
            else:
                keys = [(luid, vid) for luid in leaves for vid in leaf_vids.get(luid, []) if (luid, vid) in leaf_cur]

            if not keys:
                continue

            if att_pct is not None and float(att_pct) > 0.0:
                factor = max(0.0, 1.0 - float(att_pct) / 100.0)
                before_tot = sum(leaf_cur[k] for k in keys)
                for k in keys:
                    leaf_cur[k] = max(0, int(round(leaf_cur[k] * factor)))
                if before_tot > 0 and sum(leaf_cur[k] for k in keys) == before_tot:
                    best_k = max(keys, key=lambda kk: leaf_cur[kk])
                    leaf_cur[best_k] = max(0, leaf_cur[best_k] - 1)

            if loss_eq > 0:
                tot_avail = sum(leaf_cur[k] for k in keys)
                to_remove = min(loss_eq, tot_avail)
                if to_remove > 0:
                    # Proportional integer reduction + deterministic greedy remainder
                    rem = to_remove
                    orig = {k: leaf_cur[k] for k in keys}
                    for k in keys:
                        if orig[k] <= 0 or tot_avail <= 0:
                            continue
                        cut = min(orig[k], (to_remove * orig[k]) // tot_avail)
                        leaf_cur[k] -= cut
                        rem -= cut
                    while rem > 0:
                        k_max = max(keys, key=lambda kk: leaf_cur[kk])
                        if leaf_cur[k_max] <= 0:
                            break
                        leaf_cur[k_max] -= 1
                        rem -= 1

        unit_veh_cur: dict[tuple[str, str], int] = {}
        unit_slant_pct: dict[str, float] = {}
        for uid in all_units:
            tot_c = 0
            tot_a = 0
            vid_sums: dict[str, int] = {}
            for luid in desc_leaves[uid]:
                for vid in leaf_vids.get(luid, []):
                    qc = leaf_cur.get((luid, vid), 0)
                    qa = leaf_auth.get((luid, vid), 0)
                    tot_c += qc
                    tot_a += qa
                    vid_sums[vid] = vid_sums.get(vid, 0) + qc
            for vid, qsum in vid_sums.items():
                unit_veh_cur[(uid, vid)] = qsum
            unit_slant_pct[uid] = round(100.0 * tot_c / tot_a, 1) if tot_a > 0 else 100.0

        destroyed_units = sorted([uid for uid, pct in unit_slant_pct.items() if pct <= 15.0])
        return {
            "campaign_id": campaign_id,
            "event_count": len(events),
            "unit_vehicle_current": unit_veh_cur,
            "unit_slant_pct": unit_slant_pct,
            "root_slant_pct": dict(unit_slant_pct),
            "destroyed_units": destroyed_units,
        }

    def save_phase_snapshot(
        self,
        campaign_id: str,
        phase_idx: int,
        phase_code: str,
        hour_h: float,
        red_root_unit_id: str,
        doctemp_id: str,
        adaptation_phase: str,
        red_slant_pct: float,
        blue_slant_pct: float,
        rcp_ratio: float,
        frontal_df_pct: float,
        bypass_df_pct: float,
        active_dp_triggers: list[str],
        sittemp_json_path: str | None = None,
        wargame_json_path: str | None = None,
    ) -> int:
        cur = self.conn.execute(
            """INSERT INTO campaign_phase_snapshots
               (campaign_id, phase_idx, phase_code, hour_h, red_root_unit_id, doctemp_id,
                adaptation_phase, red_slant_pct, blue_slant_pct, rcp_ratio,
                frontal_df_pct, bypass_df_pct, active_dp_triggers_json,
                sittemp_json_path, wargame_json_path, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                campaign_id,
                int(phase_idx),
                phase_code,
                float(hour_h),
                red_root_unit_id,
                doctemp_id,
                adaptation_phase,
                float(red_slant_pct),
                float(blue_slant_pct),
                float(rcp_ratio),
                float(frontal_df_pct),
                float(bypass_df_pct),
                json.dumps(active_dp_triggers),
                sittemp_json_path,
                wargame_json_path,
                _utc_now(),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_phase_snapshots(self, campaign_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM campaign_phase_snapshots WHERE campaign_id=? ORDER BY phase_idx, snapshot_id",
            (campaign_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["active_dp_triggers"] = json.loads(d["active_dp_triggers_json"])
            out.append(d)
        return out
