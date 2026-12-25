#!/usr/bin/env python3
"""Live Local S2 Workbench Server (ThreadingHTTPServer over Phase 4/5 Engines)."""

from __future__ import annotations

import argparse
import json
import sys
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer6_campaign import CampaignEngine, CampaignStateStore
from ipb_compiler.layer6_campaign.state_store import DEFAULT_STATE_DB_PATH
from ipb_compiler.layer7_workbench.build_workbench import DEFAULT_WORKBENCH_DIR, build_workbench


def create_workbench_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    state_db_path: str | Path = DEFAULT_STATE_DB_PATH,
    campaign_id: str = "C3_LIVE_WORKBENCH",
    html_path: str | Path | None = None,
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer exposing the offline HTML bundle plus live BDA/Sighting API."""
    terrain = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    target_html = Path(html_path) if html_path else (DEFAULT_WORKBENCH_DIR / "ntc_81mbct_ipb_workbench.html")
    if not target_html.exists():
        res = build_workbench(target_html.parent)
        target_html = res["html"]

    state_db = Path(state_db_path)
    with IPBFoundationDB() as db, CampaignStateStore(state_db) as store:
        try:
            store.get_campaign(campaign_id)
        except KeyError:
            store.create_campaign(campaign_id, "81st MBCT (ISV) Live Workbench Campaign", overwrite=True)
            CampaignEngine(db, terrain, store).compile_current_phase(campaign_id, save_snapshot=True)

    lock = threading.Lock()
    html_bytes = target_html.read_bytes()

    class WorkbenchHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/index.html"):
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
                return

            if self.path == "/api/health":
                with lock, IPBFoundationDB() as db:
                    ok = db.integrity_audit()["ok"]
                self._send_json(HTTPStatus.OK, {"mode": "live", "campaign_id": campaign_id, "foundation_db_ok": ok})
                return

            if self.path == "/api/state":
                with lock, IPBFoundationDB() as db, CampaignStateStore(state_db) as store:
                    camp = store.get_campaign(campaign_id)
                    pr = CampaignEngine(db, terrain, store).compile_current_phase(campaign_id, save_snapshot=False)
                    snaps = store.list_phase_snapshots(campaign_id)
                self._send_json(
                    HTTPStatus.OK,
                    {"campaign": camp, "phase_result": asdict(pr), "snapshots": snaps},
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {self.path}"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                body = self._read_json_body()
                if self.path == "/api/log-bda":
                    with lock, IPBFoundationDB() as db, CampaignStateStore(state_db) as store:
                        eng = CampaignEngine(db, terrain, store)
                        res, diff = eng.apply_bda_and_recompile(
                            campaign_id=campaign_id,
                            hour_h=float(body.get("hour_h", 24.0)),
                            unit_id=str(body["unit_id"]),
                            vehicle_id=body.get("vehicle_id"),
                            destroyed_qty=int(body.get("destroyed_qty", 0)),
                            damaged_qty=int(body.get("damaged_qty", 0)),
                            attrition_pct=float(body["attrition_pct"]) if body.get("attrition_pct") is not None else None,
                            source=str(body.get("source", "WORKBENCH_UI")),
                            notes=str(body.get("notes", "")),
                        )
                    self._send_json(HTTPStatus.OK, {"phase_result": asdict(res), "diff": asdict(diff)})
                    return

                if self.path == "/api/pin-sighting":
                    with lock, IPBFoundationDB() as db, CampaignStateStore(state_db) as store:
                        eng = CampaignEngine(db, terrain, store)
                        res, diff = eng.apply_sighting_and_recompile(
                            campaign_id=campaign_id,
                            hour_h=float(body.get("hour_h", 24.0)),
                            unit_id=str(body["unit_id"]),
                            x=float(body["x"]) if body.get("x") is not None else None,
                            y=float(body["y"]) if body.get("y") is not None else None,
                            mgrs=body.get("mgrs"),
                            confidence=str(body.get("confidence", "CONFIRMED")),
                            source=str(body.get("source", "WORKBENCH_UI")),
                            notes=str(body.get("notes", "")),
                        )
                    self._send_json(HTTPStatus.OK, {"phase_result": asdict(res), "diff": asdict(diff)})
                    return

                if self.path == "/api/advance":
                    with lock, IPBFoundationDB() as db, CampaignStateStore(state_db) as store:
                        eng = CampaignEngine(db, terrain, store)
                        hr = float(body["hour_h"]) if body.get("hour_h") is not None else None
                        res = eng.advance_phase(campaign_id=campaign_id, new_hour_h=hr)
                    self._send_json(HTTPStatus.OK, {"phase_result": asdict(res)})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {self.path}"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return ThreadingHTTPServer((host, port), WorkbenchHandler)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run live local 81st MBCT (ISV) NTC IPB Workbench Server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--state-db", default=str(DEFAULT_STATE_DB_PATH))
    p.add_argument("--campaign-id", default="C3_LIVE_WORKBENCH")
    p.add_argument("--rebuild", action="store_true")
    args = p.parse_args(argv)

    if args.rebuild:
        build_workbench(DEFAULT_WORKBENCH_DIR)

    srv = create_workbench_server(args.host, args.port, args.state_db, args.campaign_id)
    print(f"Serving 81st MBCT IPB Workbench at http://{args.host}:{srv.server_port}/ (campaign={args.campaign_id})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
