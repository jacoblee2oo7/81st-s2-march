"""Unit & Integration Tests for Layer 9 10-Category Rubric & Auto-Shifted Tactical Cartography."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer4_solver.tactical_cartography import (
    _box_overlap_area,
    clean_aa_display_polyline,
    compute_auto_shifted_viewport,
    draw_quadrant_nais,
    place_non_overlapping_callouts,
)
from ipb_compiler.layer9_rubric import grade_all_procedural_templates


class TestRubricAndCartography(unittest.TestCase):
    def test_auto_shifted_viewport_frames_100pct_units_tightly(self) -> None:
        static_bounds = (522000.0, 3890000.0, 560000.0, 3926000.0)
        granite_units = [(544000.0, 3918500.0), (546500.0, 3920500.0), (541000.0, 3916500.0), (548000.0, 3919000.0)]
        vp = compute_auto_shifted_viewport(granite_units, [(545000.0, 3919500.0)], static_bounds, target_aspect=1.20)
        vx0, vy0, vx1, vy1 = vp
        sx, sy = vx1 - vx0, vy1 - vy0
        self.assertLess(sx, 26000.0)
        self.assertAlmostEqual(sx / sy, 1.20, places=1)
        for ux, uy in granite_units:
            self.assertGreaterEqual((ux - vx0) / sx, 0.05)
            self.assertGreaterEqual((vx1 - ux) / sx, 0.05)
            self.assertGreaterEqual((uy - vy0) / sy, 0.05)
            self.assertGreaterEqual((vy1 - uy) / sy, 0.05)

    def test_clean_aa_display_polyline_removes_hairpins(self) -> None:
        zigzag = [
            (530000.0, 3905000.0),
            (535000.0, 3906000.0),
            (532000.0, 3905500.0),  # hairpin backtrack!
            (538000.0, 3907000.0),
            (543000.0, 3909000.0),
        ]
        cleaned = clean_aa_display_polyline(zigzag, (525000.0, 3900000.0, 550000.0, 3915000.0))
        self.assertGreaterEqual(len(cleaned), 2)
        for a, b, c in zip(cleaned[:-2], cleaned[1:-1], cleaned[2:]):
            v1 = (b[0] - a[0], b[1] - a[1])
            v2 = (c[0] - b[0], c[1] - b[1])
            cos_t = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2))
            self.assertGreaterEqual(cos_t, -0.35)

    def test_241st_242nd_243rd_ordinals_fixed_in_db(self) -> None:
        with IPBFoundationDB() as db:
            rows = db.conn.execute(
                "SELECT unit_id, designation, short_label FROM orbat_units WHERE unit_id IN ('BN_241_TK','BN_242_TK','BN_243_TK') ORDER BY unit_id"
            ).fetchall()
            labels = {r["unit_id"]: (r["designation"], r["short_label"]) for r in rows}
            self.assertEqual(labels["BN_241_TK"], ("241st Tank Battalion", "241st Tank BN"))
            self.assertEqual(labels["BN_242_TK"], ("242nd Tank Battalion", "242nd Tank BN"))
            self.assertEqual(labels["BN_243_TK"], ("243rd Tank Battalion", "243rd Tank BN"))

    def test_10_category_rubric_scores_bounded_and_clean(self) -> None:
        res = grade_all_procedural_templates()
        self.assertEqual(res["template_count"], 14)
        self.assertEqual(res["orbat_typos"], [])
        self.assertGreaterEqual(res["avg_score"], 85.0)
        for t in res["templates"]:
            self.assertEqual(len(t["categories"]), 10)
            self.assertTrue(t["meta_present"], msg=f"Missing .meta.json for {t['template_id']}")
            self.assertEqual(t["redlines"], [], msg=f"Unexpected redlines for {t['template_id']}: {t['redlines']}")
            if t["kind"] == "SITTEMP":
                c02 = next(c for c in t["categories"] if c["category_id"] == "C02_DOCTRINAL_SPACING_GEOMETRY")
                self.assertEqual(c02["score"], 10.0, msg=f"C02 failed for {t['template_id']}: {c02}")

    def test_callouts_avoid_leader_through_symbol_and_box(self) -> None:
        vp = (530000.0, 3898000.0, 554000.0, 3918000.0)
        cluster = [
            {"unit_id": f"U{i}", "x": 542000.0 + (i % 3) * 900.0, "y": 3908000.0 + (i // 3) * 900.0, "line1": f"21{i}th BN", "line2": "12/18 | 80%"}
            for i in range(6)
        ]
        reserved = [(c["x"] - 400.0, c["y"] - 400.0, c["x"] + 400.0, c["y"] + 500.0) for c in cluster]
        _, metrics = place_non_overlapping_callouts(cluster, reserved, vp, font_pt=7.4)
        self.assertEqual(metrics["callout_overlap_count"], 0)
        self.assertEqual(metrics["symbol_overlap_count"], 0)
        self.assertEqual(metrics["leader_box_crossings"], 0)

    def test_quadrant_nai_pills_avoid_forbidden_unit_boxes(self) -> None:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        vp = (530000.0, 3890000.0, 556000.0, 3912000.0)
        fig, ax = plt.subplots()
        with IPBFoundationDB() as db:
            nais = db.get_quadrant_nais()
            forbidden = []
            for n in nais:
                nx0, ny0, nx1, ny1 = float(n["xmin"]), float(n["ymin"]), float(n["xmax"]), float(n["ymax"])
                if nx1 >= vp[0] and nx0 <= vp[2] and ny1 >= vp[1] and ny0 <= vp[3]:
                    ix0, iy1 = max(vp[0], nx0), min(vp[3], ny1)
                    forbidden.append((ix0, iy1 - 2000.0, ix0 + 3500.0, iy1))
            _, nai_boxes = draw_quadrant_nais(ax, db, vp, forbidden_boxes=forbidden)
        plt.close(fig)
        self.assertGreater(len(nai_boxes), 0)
        for nb in nai_boxes:
            for fb in forbidden:
                self.assertEqual(_box_overlap_area(nb, fb), 0.0)


if __name__ == "__main__":
    unittest.main()
