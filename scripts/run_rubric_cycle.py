#!/usr/bin/env python3
"""Run 10-Category (100-Point) Procedural Threat Template Grading Cycle & Update Scorecard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.layer9_rubric import grade_all_procedural_templates

HISTORY_PATH = ROOT / "out" / "rubric" / "rubric_history.json"
SCORECARD_MD_PATH = Path("out/qa_artifacts/rubric_scorecard.md")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Grade all procedural threat templates on 10-category 100-pt rubric")
    p.add_argument("--iteration-note", default="Scheduled rubric evaluation", help="Note for this rubric iteration")
    args = p.parse_args(argv)

    result = grade_all_procedural_templates()
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    history: list[dict] = json.loads(HISTORY_PATH.read_text()) if HISTORY_PATH.exists() else []
    iter_idx = len(history)
    record = {
        "iteration": iter_idx,
        "note": args.iteration_note,
        **result,
    }
    history.append(record)
    HISTORY_PATH.write_text(json.dumps(history, indent=2))

    # Write concise, scannable Markdown Scorecard
    lines = [
        "# Procedural Threat Template 10-Category (100-Point) Rubric Scorecard",
        "",
        f"**Current Iteration:** `Iter {iter_idx}` ({result['timestamp']}) — _{args.iteration_note}_",
        f"**Templates Graded:** `{result['template_count']}` | **Mean Score:** `{result['avg_score']} / 100` | **Lowest Score:** `{result['min_score']} / 100` | **Hard Redlines:** `{result['total_redlines']}` | **Target Convergence (>=92.0 & >=8.5/cat & 0 Redlines):** `{'MET' if result['convergence_met'] else 'IN PROGRESS'}`",
        "",
        "## Iteration Progression",
        "",
        "| Iter | Timestamp | Mean Score | Min Score | Min Cat Avg | Redlines | Convergence | Note |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for h in history:
        lines.append(
            f"| Iter {h['iteration']} | `{h['timestamp']}` | **{h['avg_score']}** | **{h['min_score']}** | {h['min_cat_avg']} | {h['total_redlines']} | {'MET' if h['convergence_met'] else 'No'} | {h['note']} |"
        )

    lines.extend([
        "",
        f"## 10-Category Breakdown (Iteration {iter_idx})",
        "",
        "| Category | Avg Score (/10) | Status |",
        "|---|---|---|",
    ])
    for cid, val in result["category_averages"].items():
        st = "PASS (>=8.5)" if val >= 8.5 else "NEEDS WORK (<8.5)"
        lines.append(f"| `{cid}` | **{val:.2f}** | {st} |")

    lines.extend([
        "",
        f"## Per-Template Scores (Iteration {iter_idx})",
        "",
        "| Template | Kind | Raw | Final | Grade | Redlines | Lowest Category (Detail) |",
        "|---|---|---|---|---|---|---|",
    ])
    for t in sorted(result["templates"], key=lambda x: x["final_score"]):
        worst = min(t["categories"], key=lambda c: c["score"])
        rl = ", ".join(t["redlines"]) if t["redlines"] else "None"
        lines.append(
            f"| `{t['template_id']}` | {t['kind']} | {t['raw_score']} | **{t['final_score']}** | `{t['grade_letter']}` | {rl} | `{worst['category_id']}`={worst['score']} ({worst['detail']}) |"
        )

    SCORECARD_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCORECARD_MD_PATH.write_text("\n".join(lines) + "\n")

    print(
        f"[Iter {iter_idx}] Templates={result['template_count']} | Avg={result['avg_score']}/100 | "
        f"Min={result['min_score']}/100 | MinCatAvg={result['min_cat_avg']}/10 | "
        f"Redlines={result['total_redlines']} | Converged={result['convergence_met']}"
    )
    for t in sorted(result["templates"], key=lambda x: x["final_score"])[:5]:
        print(f"  - {t['template_id']:38s} -> {t['final_score']:5.1f} ({t['grade_letter']}) | Redlines={t['redlines']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
