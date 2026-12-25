/* 81st MBCT (ISV) NTC Digital IPB Workbench — Zero-CDN Vanilla ES2020 */
(function (root) {
  "use strict";

  function roundHalfToEven(n) {
    const f = Math.floor(n);
    const diff = n - f;
    if (Math.abs(diff - 0.5) < 1e-9) {
      return f % 2 === 0 ? f : f + 1;
    }
    return Math.round(n);
  }

  function utm11nToMgrs(x, y, digits = 8) {
    const sq = y >= 3900000.0 ? "NV" : "NU";
    const eRem = ((x % 100000.0) + 100000.0) % 100000.0;
    const nRem = ((y % 100000.0) + 100000.0) % 100000.0;
    if (digits === 6) {
      const e3 = roundHalfToEven(eRem / 100.0) % 1000;
      const n3 = roundHalfToEven(nRem / 100.0) % 1000;
      return `${sq} ${String(e3).padStart(3, "0")} ${String(n3).padStart(3, "0")}`;
    }
    const e4 = roundHalfToEven(eRem / 10.0) % 10000;
    const n4 = roundHalfToEven(nRem / 10.0) % 10000;
    return `11S ${sq} ${String(e4).padStart(4, "0")} ${String(n4).padStart(4, "0")}`;
  }

  function computeLiveRcpDelta(phaseResult, bdaOverrides) {
    const units = (phaseResult && phaseResult.sittemp && phaseResult.sittemp.units) || [];
    const baseRedSlant = Number(phaseResult.red_slant_pct || 100.0);
    const baseBlueSlant = Number(phaseResult.blue_slant_pct || 100.0);
    const baseBlueWcp = Number(phaseResult.wargame && phaseResult.wargame.rcp ? phaseResult.wargame.rcp.blue_total_wcp : 100.0);
    const baseRedWcp = Number(phaseResult.wargame && phaseResult.wargame.rcp ? phaseResult.wargame.rcp.red_total_wcp : 100.0);

    let origSum = 0.0;
    let adjSum = 0.0;
    let activeDfFans = 0;
    for (const u of units) {
      const orig = Number(u.bda_pct ?? 100.0);
      const ov = bdaOverrides && Object.prototype.hasOwnProperty.call(bdaOverrides, u.unit_id)
        ? Number(bdaOverrides[u.unit_id])
        : orig;
      origSum += orig;
      adjSum += ov;
      if (ov > 15.0 && Array.isArray(u.df_fan_xy) && u.df_fan_xy.length >= 4) {
        activeDfFans += 1;
      }
    }
    const scale = origSum > 1e-6 ? adjSum / origSum : 1.0;
    const adjRedSlant = Number(Math.max(0.0, Math.min(100.0, baseRedSlant * scale)).toFixed(1));
    const adjRedWcp = Math.max(1.0, baseRedWcp * scale);
    const adjRcpRatio = Number((baseBlueWcp / adjRedWcp).toFixed(2));
    return {
      redSlantPct: adjRedSlant,
      blueSlantPct: baseBlueSlant,
      blueWcp: Number(baseBlueWcp.toFixed(1)),
      redWcp: Number(adjRedWcp.toFixed(1)),
      rcpRatio: adjRcpRatio,
      activeDfFans,
    };
  }

  root.IPB_UTILS = {
    roundHalfToEven,
    utm11nToMgrs,
    computeLiveRcpDelta,
  };

  if (typeof document === "undefined") {
    return;
  }

  const W = 1140;
  const H = 1080;
  const SVG_NS = "http://www.w3.org/2000/svg";

  const state = {
    data: null,
    liveMode: false,
    view: "map",
    theme: "light",
    phaseIdx: 0,
    ecoaKey: "E2_OPT1_CENTRAL_VS_OPT2_WHALE",
    wgKey: "",
    orbatKey: "BDE_81_MBCT",
    ttKey: "",
    selectedUnitId: null,
    bdaOverrides: {},
    clientPins: {},
    pinMode: false,
    layers: {
      hillshade: true,
      grid: true,
      nais: true,
      asym: true,
      df_fans: true,
      ada_fans: false,
      graphics: true,
      blue_aa: true,
      bypass: true,
      key_terrain: true,
      units: true,
    },
    zoom: 1.0,
    panX: 0,
    panY: 0,
  };

  function el(id) {
    return document.getElementById(id);
  }

  function svgEl(tag, attrs = {}, textContent = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== null && v !== undefined) {
        node.setAttribute(k, String(v));
      }
    }
    if (textContent !== null) {
      node.textContent = String(textContent);
    }
    return node;
  }

  function utmToPx(x, y) {
    const [xmin, ymin, xmax, ymax] = state.data.meta.bounds;
    return [((x - xmin) / (xmax - xmin)) * W, ((ymax - y) / (ymax - ymin)) * H];
  }

  function pxToUtm(px, py) {
    const [xmin, ymin, xmax, ymax] = state.data.meta.bounds;
    return [xmin + (px / W) * (xmax - xmin), ymax - (py / H) * (ymax - ymin)];
  }

  function getActivePhase() {
    const phases = (state.data.campaign && state.data.campaign.phase_results) || [];
    if (!phases.length) return null;
    const idx = Math.max(0, Math.min(phases.length - 1, state.phaseIdx));
    return phases[idx];
  }

  function effectiveUnitXY(u) {
    if (state.clientPins[u.unit_id]) {
      return state.clientPins[u.unit_id];
    }
    return [u.x, u.y];
  }

  function effectiveUnitBda(u) {
    if (Object.prototype.hasOwnProperty.call(state.bdaOverrides, u.unit_id)) {
      return Number(state.bdaOverrides[u.unit_id]);
    }
    return Number(u.bda_pct);
  }

  function renderMap() {
    const svg = el("tacticalSvg");
    const pr = getActivePhase();
    if (!svg || !pr) return;

    svg.innerHTML = "";
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

    const vbW = W / state.zoom;
    const vbH = H / state.zoom;
    const vx = Math.max(-W * 0.25, Math.min(W * 0.75, state.panX));
    const vy = Math.max(-H * 0.25, Math.min(H * 0.75, state.panY));
    svg.setAttribute("viewBox", `${vx.toFixed(1)} ${vy.toFixed(1)} ${vbW.toFixed(1)} ${vbH.toFixed(1)}`);

    // 1. Exact 1140x1080 Hillshade Basemap (proportional xMidYMid meet scaling)
    if (state.layers.hillshade && state.data.basemap_data_uri) {
      svg.appendChild(
        svgEl("image", {
          id: "hillshadeImg",
          href: state.data.basemap_data_uri,
          x: 0,
          y: 0,
          width: W,
          height: H,
          preserveAspectRatio: "xMidYMid meet",
        })
      );
    } else {
      svg.appendChild(svgEl("rect", { x: 0, y: 0, width: W, height: H, fill: "#e2e8f0" }));
    }

    // 2. 5 km UTM 11N Grid
    if (state.layers.grid) {
      const gGrid = svgEl("g", { opacity: "0.35" });
      const [xmin, ymin, xmax, ymax] = state.data.meta.bounds;
      for (let gx = Math.ceil(xmin / 5000) * 5000; gx <= xmax; gx += 5000) {
        const [px] = utmToPx(gx, ymin);
        gGrid.appendChild(svgEl("line", { x1: px.toFixed(1), y1: 0, x2: px.toFixed(1), y2: H, stroke: "#334155", "stroke-width": 0.8 }));
        gGrid.appendChild(svgEl("text", { x: (px + 4).toFixed(1), y: 14, fill: "#0f172a", "font-size": 10, "font-weight": 700 }, String(gx / 1000)));
      }
      for (let gy = Math.ceil(ymin / 5000) * 5000; gy <= ymax; gy += 5000) {
        const [, py] = utmToPx(xmin, gy);
        gGrid.appendChild(svgEl("line", { x1: 0, y1: py.toFixed(1), x2: W, y2: py.toFixed(1), stroke: "#334155", "stroke-width": 0.8 }));
        gGrid.appendChild(svgEl("text", { x: 4, y: (py - 4).toFixed(1), fill: "#0f172a", "font-size": 10, "font-weight": 700 }, String(gy / 1000)));
      }
      svg.appendChild(gGrid);
    }

    // 3. Quadrant NAIs (60 from DB 4)
    if (state.layers.nais) {
      const gNai = svgEl("g", {});
      for (const n of state.data.quadrant_nais) {
        const [x0, y1] = utmToPx(n.xmin, n.ymin);
        const [x1, y0] = utmToPx(n.xmax, n.ymax);
        if (x1 < 0 || x0 > W || y1 < 0 || y0 > H) continue;
        gNai.appendChild(
          svgEl("rect", {
            x: x0.toFixed(1),
            y: y0.toFixed(1),
            width: Math.max(1, x1 - x0).toFixed(1),
            height: Math.max(1, y1 - y0).toFixed(1),
            fill: "none",
            stroke: "#0284c7",
            "stroke-width": 0.85,
            "stroke-dasharray": "4,3",
            opacity: "0.62",
          })
        );
        gNai.appendChild(
          svgEl("text", {
            x: (x0 + 4).toFixed(1),
            y: (y0 + 12).toFixed(1),
            fill: "#0369a1",
            "font-size": 9,
            "font-weight": 700,
            opacity: "0.75",
          }, n.nai_code)
        );
      }
      svg.appendChild(gNai);
    }

    // 4. ISV >18 deg Asymmetric Corridors (DB 3)
    if (state.layers.asym) {
      const gAsym = svgEl("g", {});
      for (const mc of state.data.asym_corridors) {
        const pts = (mc.pts_xy || []).map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ");
        if (!pts) continue;
        gAsym.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#059669", "stroke-width": 2.4, "stroke-dasharray": "6,4", opacity: "0.8" }));
      }
      svg.appendChild(gAsym);
    }

    // 5. Masked ADA & DF Fans (collapsing when unit BDA <= 15%)
    const units = (pr.sittemp && pr.sittemp.units) || [];
    if (state.layers.ada_fans) {
      const gAda = svgEl("g", {});
      for (const u of units) {
        if (effectiveUnitBda(u) <= 15.0 || !u.ada_fan_xy || u.ada_fan_xy.length < 4) continue;
        const pts = u.ada_fan_xy.map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ");
        gAda.appendChild(svgEl("polygon", { points: pts, fill: "#0369a1", "fill-opacity": "0.08", stroke: "#0369a1", "stroke-width": 1.0, "stroke-dasharray": "5,4" }));
      }
      svg.appendChild(gAda);
    }

    if (state.layers.df_fans) {
      const gDf = svgEl("g", {});
      for (const u of units) {
        if (effectiveUnitBda(u) <= 15.0 || !u.df_fan_xy || u.df_fan_xy.length < 4) continue;
        const pts = u.df_fan_xy.map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ");
        gDf.appendChild(svgEl("polygon", { points: pts, fill: "#dc2626", "fill-opacity": "0.15", stroke: "#b91c1c", "stroke-width": 0.9 }));
      }
      svg.appendChild(gDf);
    }

    // 6. Tactical Graphics (FEBA, Handover, Obstacle Belt, EA, Mission Arrows, Seams)
    if (state.layers.graphics && pr.sittemp && pr.sittemp.graphics) {
      const gGr = svgEl("g", {});
      for (const g of pr.sittemp.graphics) {
        if (!g.pts_xy || g.pts_xy.length < 2) continue;
        const pts = g.pts_xy.map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ");
        if (g.kind === "PL_FEBA") {
          gGr.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#991b1b", "stroke-width": 2.4, "stroke-dasharray": "10,5" }));
        } else if (g.kind === "PL_HANDOVER") {
          gGr.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#0f766e", "stroke-width": 2.0, "stroke-dasharray": "6,3,2,3" }));
        } else if (g.kind === "OBSTACLE_BELT" || g.kind === "AT_DITCH") {
          gGr.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#15803d", "stroke-width": 2.6, "stroke-dasharray": g.kind === "AT_DITCH" ? "" : "3,4" }));
        } else if (g.kind === "MINEFIELD_FIX" || g.kind === "MINEFIELD_TURN" || g.kind === "MINEFIELD_SCAT") {
          gGr.appendChild(svgEl("polygon", { points: pts, fill: "#16a34a", "fill-opacity": g.kind === "MINEFIELD_SCAT" ? "0.14" : "0.24", stroke: "#15803d", "stroke-width": 1.6, "stroke-dasharray": g.kind === "MINEFIELD_SCAT" ? "5,3" : "" }));
        } else if (g.kind === "EA") {
          gGr.appendChild(svgEl("polygon", { points: pts, fill: "#f59e0b", "fill-opacity": "0.14", stroke: "#b45309", "stroke-width": 1.6, "stroke-dasharray": "5,4" }));
        } else if (g.kind === "COUNTERATTACK_AXIS") {
          const hasCov = g.meta && Array.isArray(g.meta.ab2_covered_waypoints_xy) && g.meta.ab2_covered_waypoints_xy.length >= 2;
          const covPts = hasCov
            ? g.meta.ab2_covered_waypoints_xy.map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ")
            : pts;
          const catkEl = svgEl("polyline", { points: covPts, fill: "none", stroke: "#7c3aed", "stroke-width": 2.6, "stroke-dasharray": "8,4" });
          if (hasCov && g.meta.ab2_covered_exposed_frac !== undefined) {
            const cExp = Math.round(100 * g.meta.ab2_covered_exposed_frac);
            const fExp = g.meta.ab2_fast_exposed_frac !== undefined ? Math.round(100 * g.meta.ab2_fast_exposed_frac) : "?";
            const cLen = (Number(g.meta.ab2_covered_length_m || 0) / 1000).toFixed(1);
            const fLen = (Number(g.meta.ab2_fast_length_m || 0) / 1000).toFixed(1);
            const tt = document.createElementNS("http://www.w3.org/2000/svg", "title");
            tt.textContent = `AB2 Covered CATK Route: ${cLen}km (${cExp}% exposed) vs Fast: ${fLen}km (${fExp}% exposed)`;
            catkEl.appendChild(tt);
          }
          gGr.appendChild(catkEl);
        } else if (g.kind === "MISSION_TASK") {
          gGr.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#b91c1c", "stroke-width": 1.4, opacity: "0.75" }));
        }
      }
      svg.appendChild(gGr);
    }

    // 7. Blue Frontal ME AA & Wargame ISV Bypass Route + Optimal DML Star
    if (state.layers.blue_aa && pr.sittemp && pr.sittemp.reconstructed_aas) {
      const me = pr.sittemp.reconstructed_aas.find((a) => a.aa_id === pr.sittemp.main_effort_aa_id) || pr.sittemp.reconstructed_aas[0];
      if (me && me.waypoints_xy) {
        const pts = me.waypoints_xy.map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ");
        svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#475569", "stroke-width": 2.3, "stroke-dasharray": "8,5", opacity: "0.9" }));
      }
    }

    if (state.layers.bypass && pr.wargame && pr.wargame.bypass_audit) {
      const bp = pr.wargame.bypass_audit;
      if (bp.bypass_path_xy && bp.bypass_path_xy.length > 1) {
        const pts = bp.bypass_path_xy.map(([x, y]) => utmToPx(x, y).map((v) => v.toFixed(1)).join(",")).join(" ");
        svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#1d4ed8", "stroke-width": 3.4, "stroke-linecap": "round", "stroke-linejoin": "round" }));
      }
      if (bp.dismount_segments_xy && bp.dismount_segments_xy.length > 0) {
        const gDis = svgEl("g", {});
        for (const [dx, dy] of bp.dismount_segments_xy) {
          const [px, py] = utmToPx(dx, dy);
          gDis.appendChild(svgEl("circle", { cx: px.toFixed(1), cy: py.toFixed(1), r: 3.4, fill: "#10b981", stroke: "#064e3b", "stroke-width": 0.7 }));
        }
        svg.appendChild(gDis);
      }
    }

    // Optimal DML Star + First Contact X
    const placedBoxes = [];
    if (pr.wargame && pr.wargame.isv_exposure && pr.wargame.isv_exposure.optimal_dml_xy) {
      const [dx, dy] = pr.wargame.isv_exposure.optimal_dml_xy;
      const [px, py] = utmToPx(dx, dy);
      svg.appendChild(
        svgEl("polygon", {
          points: starPoints(px, py, 10, 4.5, 5),
          fill: "#eab308",
          stroke: "#0f172a",
          "stroke-width": 1.3,
        })
      );
      placedBoxes.push([px - 18, py - 18, px + 18, py + 18]);
    }

    // 8. Key Terrain Triangles
    if (state.layers.key_terrain) {
      const gKt = svgEl("g", {});
      for (const k of state.data.key_terrain) {
        const [px, py] = utmToPx(k.x, k.y);
        if (px < 0 || px > W || py < 0 || py > H) continue;
        gKt.appendChild(
          svgEl("polygon", {
            points: `${px},${py - 5} ${px - 5},${py + 4} ${px + 5},${py + 4}`,
            fill: "#0f172a",
            stroke: "#ffffff",
            "stroke-width": 0.9,
          })
        );
        gKt.appendChild(svgEl("text", { x: (px + 7).toFixed(1), y: (py + 3).toFixed(1), fill: "#0f172a", "font-size": 9.5, "font-weight": 800 }, k.designator));
        placedBoxes.push([px - 8, py - 8, px + 26, py + 8]);
      }
      svg.appendChild(gKt);
    }

    // 9. Units + Deterministic Collision-Free Labels
    if (state.layers.units) {
      const gUnits = svgEl("g", {});
      for (const u of units) {
        const [ux, uy] = effectiveUnitXY(u);
        const [px, py] = utmToPx(ux, uy);
        placedBoxes.push([px - 10, py - 10, px + 10, py + 10]);
      }

      const candOffsets = [
        [38, -22], [-38, -22], [38, 22], [-38, 22],
        [62, 0], [-62, 0], [0, -34], [0, 34],
      ];

      function pickLabelOffset(px, py, bw, bh) {
        let best = candOffsets[0];
        let bestScore = Infinity;
        for (const [ox, oy] of candOffsets) {
          const cx = px + ox;
          const cy = py + oy;
          const x0 = cx - bw / 2;
          const y0 = cy - bh / 2;
          const x1 = cx + bw / 2;
          const y1 = cy + bh / 2;
          let ov = 0;
          for (const [ax0, ay0, ax1, ay1] of placedBoxes) {
            const ix = Math.max(0, Math.min(x1, ax1) - Math.max(x0, ax0));
            const iy = Math.max(0, Math.min(y1, ay1) - Math.max(y0, ay0));
            ov += ix * iy;
          }
          const oob = x0 >= 4 && x1 <= W - 4 && y0 >= 4 && y1 <= H - 4 ? 0 : 1e9;
          const sc = oob + ov;
          if (sc === 0) return [ox, oy];
          if (sc < bestScore) {
            bestScore = sc;
            best = [ox, oy];
          }
        }
        return best;
      }

      for (const u of units) {
        const [ux, uy] = effectiveUnitXY(u);
        const [px, py] = utmToPx(ux, uy);
        const bda = effectiveUnitBda(u);
        const isDestroyed = bda <= 15.0;
        const isPinned = Boolean(state.clientPins[u.unit_id]) || u.status === "confirmed";
        const isSelected = state.selectedUnitId === u.unit_id;

        const g = svgEl("g", { class: "unit-node", "data-unit-id": u.unit_id, style: "cursor:pointer;" });
        if (isSelected) {
          g.appendChild(svgEl("circle", { cx: px.toFixed(1), cy: py.toFixed(1), r: 12.5, fill: "none", stroke: "#2563eb", "stroke-width": 2.4 }));
        }
        if (isDestroyed) {
          g.appendChild(svgEl("line", { x1: px - 6, y1: py - 6, x2: px + 6, y2: py + 6, stroke: "#475569", "stroke-width": 2.6 }));
          g.appendChild(svgEl("line", { x1: px + 6, y1: py - 6, x2: px - 6, y2: py + 6, stroke: "#475569", "stroke-width": 2.6 }));
        } else {
          const fill = isPinned ? "#fef08a" : "#ffffff";
          const stroke = isPinned ? "#ca8a04" : "#b91c1c";
          g.appendChild(
            svgEl("polygon", {
              points: `${px},${py - 7.5} ${px + 7.5},${py} ${px},${py + 7.5} ${px - 7.5},${py}`,
              fill,
              stroke,
              "stroke-width": 2.1,
            })
          );
        }

        const showLbl = isPinned || isDestroyed || isSelected || u.hvt_score >= 70.0 || ["MDF_1ST_ECH", "GUARD", "CAR", "DS_ARTY"].includes(u.doctrinal_slot);
        if (showLbl) {
          const txt = isDestroyed ? `${u.short_label} [${bda.toFixed(0)}%]` : isPinned ? `${u.short_label} [PIN]` : u.short_label;
          const bw = Math.max(66, txt.length * 5.7 + 10);
          const bh = 16;
          const [ox, oy] = pickLabelOffset(px, py, bw, bh);
          const cx = px + ox;
          const cy = py + oy;
          placedBoxes.push([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2]);
          const bg = isPinned ? "#fef9c3" : isDestroyed ? "#f1f5f9" : "#ffffff";
          const ec = isPinned ? "#ca8a04" : isDestroyed ? "#64748b" : "#fca5a5";
          const tc = isPinned ? "#713f12" : isDestroyed ? "#334155" : "#7f1d1d";
          g.appendChild(svgEl("line", { x1: px.toFixed(1), y1: py.toFixed(1), x2: cx.toFixed(1), y2: cy.toFixed(1), stroke: ec, "stroke-width": 1.0 }));
          g.appendChild(svgEl("rect", { x: (cx - bw / 2).toFixed(1), y: (cy - bh / 2).toFixed(1), width: bw.toFixed(1), height: bh, rx: 3, fill: bg, stroke: ec, "stroke-width": 1.0, opacity: "0.94" }));
          g.appendChild(svgEl("text", { x: cx.toFixed(1), y: (cy + 3.2).toFixed(1), "text-anchor": "middle", fill: tc, "font-size": 8.8, "font-weight": 700 }, txt));
        }

        g.addEventListener("click", (evt) => {
          evt.stopPropagation();
          state.selectedUnitId = u.unit_id;
          renderMap();
          renderInspector();
        });
        gUnits.appendChild(g);
      }
      svg.appendChild(gUnits);
    }

    el("mapBanner").textContent = `${pr.phase_label} | H+${pr.hour_h.toFixed(0)}h | ${pr.prep_state} / ${pr.adaptation_phase}`;
  }

  function starPoints(cx, cy, outerR, innerR, pts) {
    const out = [];
    for (let i = 0; i < pts * 2; i++) {
      const r = i % 2 === 0 ? outerR : innerR;
      const a = -Math.PI / 2 + (i * Math.PI) / pts;
      out.push(`${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`);
    }
    return out.join(" ");
  }

  function renderPhaseButtons() {
    const box = el("phaseList");
    const phases = (state.data.campaign && state.data.campaign.phase_results) || [];
    box.innerHTML = "";
    phases.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.className = "phase-btn" + (idx === state.phaseIdx ? " active" : "");
      btn.innerHTML = `
        <span class="p-title">${p.phase_code.replace(/_/g, " ")} (H+${Number(p.hour_h).toFixed(0)}h)</span>
        <span class="p-sub">Blue ${p.blue_slant_pct.toFixed(0)}% | Red ${p.red_slant_pct.toFixed(0)}% | RCP ${p.wargame.rcp.overall_force_ratio}:1</span>
      `;
      btn.addEventListener("click", () => {
        state.phaseIdx = idx;
        state.selectedUnitId = null;
        renderPhaseButtons();
        renderMap();
        renderInspector();
      });
      box.appendChild(btn);
    });
  }

  function renderInspector() {
    const pr = getActivePhase();
    if (!pr) return;

    const delta = computeLiveRcpDelta(pr, state.bdaOverrides);
    const exp = pr.wargame.isv_exposure;
    const byp = pr.wargame.bypass_audit;

    el("kpiGrid").innerHTML = `
      <div class="kpi-box"><div class="kpi-lbl">Live RCP Ratio</div><div class="kpi-val">${delta.rcpRatio}:1</div></div>
      <div class="kpi-box"><div class="kpi-lbl">Red / Blue Slant</div><div class="kpi-val">${delta.redSlantPct}% / ${delta.blueSlantPct}%</div></div>
      <div class="kpi-box"><div class="kpi-lbl">Frontal vs Bypass DF</div><div class="kpi-val">${exp.frontal_df_exposure_pct}% &rarr; ${byp.bypass_df_exposure_pct}%</div></div>
      <div class="kpi-box"><div class="kpi-lbl">Active DF Fans / DML</div><div class="kpi-val">${delta.activeDfFans} / ${exp.optimal_dml_mgrs.slice(-9)}</div></div>
    `;

    const dpHost = el("dpList");
    dpHost.innerHTML = "";
    for (const dp of pr.decision_points || []) {
      const sp = document.createElement("span");
      sp.className = "pill " + (dp.triggered ? "gold" : "");
      sp.title = `${dp.reason} -> ${dp.recommended_action}`;
      sp.textContent = (dp.triggered ? "TRIGGERED: " : "") + dp.dp_id;
      dpHost.appendChild(sp);
    }

    const units = (pr.sittemp && pr.sittemp.units) || [];
    if (!state.selectedUnitId && units.length) {
      state.selectedUnitId = units[0].unit_id;
    }

    const uHost = el("unitList");
    uHost.innerHTML = "";
    for (const u of units) {
      const bda = effectiveUnitBda(u);
      const row = document.createElement("div");
      row.className = "unit-list-item" + (u.unit_id === state.selectedUnitId ? " selected" : "");
      row.innerHTML = `<span><strong>${u.short_label}</strong> <small>(${u.doctrinal_slot})</small></span><span class="pill ${bda <= 15 ? "fail" : bda < 50 ? "gold" : "pass"}">${bda.toFixed(0)}%</span>`;
      row.addEventListener("click", () => {
        state.selectedUnitId = u.unit_id;
        renderMap();
        renderInspector();
      });
      uHost.appendChild(row);
    }

    const sel = units.find((u) => u.unit_id === state.selectedUnitId);
    const det = el("unitInspector");
    if (!sel) {
      det.innerHTML = "<p>Select a unit on the map or roster.</p>";
      return;
    }

    const [ux, uy] = effectiveUnitXY(sel);
    const curBda = effectiveUnitBda(sel);
    const mgrsStr = utm11nToMgrs(ux, uy, 8);
    const isPinned = Boolean(state.clientPins[sel.unit_id]) || sel.status === "confirmed";

    const subs = ((pr.sittemp && pr.sittemp.subunits) || []).filter((s) => s.parent_unit_id === sel.unit_id);
    let ab2TelemetryHtml = "";
    if (subs.length > 0 && subs[0].cover_score !== undefined) {
      const avgCov = Math.round(100 * subs.reduce((a, s) => a + Number(s.cover_score || 0), 0) / subs.length);
      const avgConc = Math.round(100 * subs.reduce((a, s) => a + Number(s.concealment_score || 0), 0) / subs.length);
      const fbAz = subs[0].fallback_az_deg !== undefined ? `${Number(subs[0].fallback_az_deg).toFixed(0)}&deg;` : "-";
      ab2TelemetryHtml += `BP Telemetry: Cov ${avgCov}% | Conc ${avgConc}% | Fallback ${fbAz}`;
    }
    const catkG = ((pr.sittemp && pr.sittemp.graphics) || []).find((g) => g.kind === "COUNTERATTACK_AXIS");
    if (catkG && catkG.meta && catkG.meta.ab2_covered_exposed_frac !== undefined) {
      const cExp = Math.round(100 * Number(catkG.meta.ab2_covered_exposed_frac));
      const fExp = catkG.meta.ab2_fast_exposed_frac !== undefined ? Math.round(100 * Number(catkG.meta.ab2_fast_exposed_frac)) : "-";
      ab2TelemetryHtml += `${ab2TelemetryHtml ? " | " : ""}CATK Cov ${cExp}% vs Fast ${fExp}% exp`;
    }

    det.innerHTML = `
      <div style="font-weight:800;font-size:13px;margin-bottom:4px;">${sel.designation}</div>
      <div style="font-size:11.5px;color:var(--ink-muted);margin-bottom:6px;">
        MGRS: <strong>${mgrsStr}</strong> | Status: <span class="pill ${isPinned ? "gold" : "blue"}">${isPinned ? "CONFIRMED PIN" : sel.status.toUpperCase()}</span>
      </div>
      <div style="font-size:11.5px;margin-bottom:${ab2TelemetryHtml ? "4px" : "8px"};">
        ${sel.equipment_summary} (${sel.qty_current}/${sel.qty_authorized}) | Elev ${sel.elev_m}m | Slope ${sel.slope_p90_deg}&deg; | HVT ${sel.hvt_score}
      </div>
      ${ab2TelemetryHtml ? `<div style="font-size:11px;color:#5b21b6;margin-bottom:8px;">${ab2TelemetryHtml}</div>` : ""}
      <label style="display:flex;justify-content:space-between;font-weight:700;font-size:11.5px;">
        <span>Simulate Unit BDA Slant (%)</span>
        <span id="bdaSliderVal">${curBda.toFixed(0)}% ${curBda <= 15 ? "(DF FAN COLLAPSED)" : ""}</span>
      </label>
      <input id="bdaSlider" type="range" min="0" max="100" step="5" value="${curBda.toFixed(0)}" style="width:100%;margin:4px 0 8px 0;" />
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button id="btnPinSelected" class="btn ${state.pinMode ? "active" : "warn"}">${state.pinMode ? "Click Map to Drop Pin..." : "Pin Sighting on Map"}</button>
        <button id="btnResetUnitBda" class="btn">Reset Slant</button>
      </div>
      <div id="cliCmdBox" class="cli-snippet"></div>
    `;

    const cmdText = state.liveMode
      ? `Live API active: POST /api/log-bda & POST /api/pin-sighting write directly to State SQLite.`
      : `python3 scripts/ipb_campaign_cli.py log-bda --campaign-id C3 --hour ${pr.hour_h.toFixed(0)} --unit ${sel.unit_id} --attrition-pct ${(100 - curBda).toFixed(0)}`;
    el("cliCmdBox").textContent = cmdText;

    el("bdaSlider").addEventListener("input", (e) => {
      const val = Number(e.target.value);
      state.bdaOverrides[sel.unit_id] = val;
      el("bdaSliderVal").textContent = `${val.toFixed(0)}% ${val <= 15 ? "(DF FAN COLLAPSED)" : ""}`;
      renderMap();
      renderInspector();
    });

    if (state.liveMode) {
      el("bdaSlider").addEventListener("change", async (e) => {
        const val = Number(e.target.value);
        await postLiveApi("/api/log-bda", {
          hour_h: pr.hour_h,
          unit_id: sel.unit_id,
          attrition_pct: Math.max(0, 100 - val),
        });
      });
    }

    el("btnPinSelected").addEventListener("click", () => {
      state.pinMode = !state.pinMode;
      el("tacticalSvgWrap").classList.toggle("pin-mode", state.pinMode);
      renderInspector();
    });

    el("btnResetUnitBda").addEventListener("click", () => {
      delete state.bdaOverrides[sel.unit_id];
      delete state.clientPins[sel.unit_id];
      renderMap();
      renderInspector();
    });
  }

  function renderEventTempView() {
    const etMap = state.data.event_temps || {};
    const keys = Object.keys(etMap).sort();
    if (!keys.length) return;
    if (!etMap[state.ecoaKey]) state.ecoaKey = keys[0];

    const selHost = el("ecoaSelector");
    selHost.innerHTML = "";
    for (const k of keys) {
      const b = document.createElement("button");
      b.className = "btn" + (k === state.ecoaKey ? " primary" : "");
      b.textContent = k;
      b.addEventListener("click", () => {
        state.ecoaKey = k;
        renderEventTempView();
      });
      selHost.appendChild(b);
    }

    const ev = etMap[state.ecoaKey];
    el("etNaiHost").innerHTML = (ev.active_nais || [])
      .map((n) => `
        <div class="card" style="margin-bottom:6px;">
          <div style="display:flex;justify-content:space-between;">
            <strong>${n.nai_code}: ${n.name}</strong>
            <span class="pill blue">${n.discrimination_type}</span>
          </div>
          <div style="font-size:11px;color:var(--ink-muted);margin-top:3px;">${n.mgrs} | PIR: ${n.pir_ref} | Asset: ${n.recommended_asset} (${n.collection_window})</div>
          <div style="font-size:11.5px;margin-top:4px;"><b>ECOA1:</b> ${n.ecoa1_indicator} <br/><b>ECOA2:</b> ${n.ecoa2_indicator}</div>
        </div>
      `)
      .join("");

    el("etTplHost").innerHTML = (ev.time_phase_lines || [])
      .map((t) => `
        <tr>
          <td><strong>${t.label}</strong><br/><small>${t.aa_id}</small></td>
          <td><span class="pill ${t.status === "BLOCKED_NO_GO" ? "fail" : "pass"}">${t.vehicle_short}</span></td>
          <td><span class="pill ${t.status === "BLOCKED_NO_GO" ? "fail" : "pass"}">${t.status}</span></td>
          <td>${t.mgrs}<br/><small>${t.effective_speed_kmh} km/h | H+${t.minutes_from_h0}m</small></td>
        </tr>
      `)
      .join("");

    el("etHptlHost").innerHTML = (ev.hptl || [])
      .map((h) => `
        <tr>
          <td>#${h.rank}</td>
          <td><strong>${h.short_label}</strong><br/><small>${h.equipment_summary}</small></td>
          <td>${h.payoff_score}</td>
          <td>${h.attack_guidance}<br/><small>${h.preferred_system} (${h.tss_window})</small></td>
        </tr>
      `)
      .join("");

    el("etMatrixSvgHost").innerHTML = ev.matrix_svg || "<p>No matrix SVG exported.</p>";
    el("etMatrixSvgHost").querySelectorAll("svg").forEach((s) => s.setAttribute("preserveAspectRatio", "xMidYMid meet"));
  }

  function renderWargameView() {
    const wgMap = state.data.wargames || {};
    const keys = Object.keys(wgMap).sort();
    if (!keys.length) return;
    if (!wgMap[state.wgKey]) state.wgKey = keys[keys.length - 1];

    const sel = el("wgSelector");
    sel.innerHTML = "";
    for (const k of keys) {
      const b = document.createElement("button");
      b.className = "btn" + (k === state.wgKey ? " primary" : "");
      b.textContent = k.replace(/_/g, " ");
      b.addEventListener("click", () => {
        state.wgKey = k;
        renderWargameView();
      });
      sel.appendChild(b);
    }

    const w = wgMap[state.wgKey];
    const rcp = w.rcp;
    el("wgSummaryHost").innerHTML = `
      <div class="metric-grid" style="margin-bottom:10px;">
        <div class="kpi-box"><div class="kpi-lbl">Overall RCP Ratio</div><div class="kpi-val">${rcp.overall_force_ratio}:1 (${rcp.blue_total_wcp} vs ${rcp.red_total_wcp})</div></div>
        <div class="kpi-box"><div class="kpi-lbl">Assessment</div><div class="kpi-val" style="font-size:13px;">${rcp.doctrinal_assessment}</div></div>
      </div>
      ${(rcp.pillars || [])
        .map((p) => {
          const tot = Math.max(1, p.blue_wcp + p.red_wcp);
          const bPct = ((p.blue_wcp / tot) * 100).toFixed(1);
          const rPct = (100 - Number(bPct)).toFixed(1);
          return `
            <div class="bar-row">
              <div class="bar-meta"><span>${p.pillar} (${p.ratio}x)</span><span>Blue ${p.blue_wcp} : Red ${p.red_wcp} [${p.advantage}]</span></div>
              <div class="bar-track"><div class="bar-blue" style="width:${bPct}%"></div><div class="bar-red" style="width:${rPct}%"></div></div>
            </div>
          `;
        })
        .join("")}
    `;

    const cf = rcp.counterfire;
    const exp = w.isv_exposure;
    const byp = w.bypass_audit;
    el("wgCfHost").innerHTML = `
      <div class="kpi-box" style="margin-bottom:8px;">
        <div class="kpi-lbl">Counterfire Duel (${cf.verdict})</div>
        <div style="font-size:12.5px;margin-top:4px;">
          <b>Blue ${cf.blue_system}:</b> ${cf.blue_range_km} km / ${cf.blue_dwell_s}s dwell<br/>
          <b>Red ${cf.red_system}:</b> ${cf.red_range_km} km / ${cf.red_dwell_s}s dwell<br/>
          <b>Deltas:</b> Range ${cf.range_delta_km >= 0 ? "+" : ""}${cf.range_delta_km} km | Dwell ${cf.dwell_delta_s >= 0 ? "+" : ""}${cf.dwell_delta_s}s
        </div>
      </div>
      <div class="kpi-box">
        <div class="kpi-lbl">ISV Frontal vs Dijkstra Bypass Audit (${byp.verdict})</div>
        <div style="font-size:12.5px;margin-top:4px;">
          <b>Frontal AA Exposure:</b> <span class="pill fail">${exp.frontal_df_exposure_pct}% DF</span> (${exp.risk_level})<br/>
          <b>Asymmetric Bypass Exposure:</b> <span class="pill pass">${byp.bypass_df_exposure_pct}% DF</span> | ${byp.bypass_length_km} km | Max Slope ${byp.max_slope_traversed_deg}&deg; | &gt;18&deg; Ridge: <b>${byp.uses_asymmetric_ridge}</b><br/>
          <b>Optimal ISV DML (0% DF):</b> ${exp.optimal_dml_mgrs} (${exp.dml_to_ea_km} km to EA)
        </div>
      </div>
    `;

    // Inline 96-Hr SVG Trend Chart from timeline_points
    const pts = (state.data.campaign && state.data.campaign.timeline_points) || [];
    const chartSvg = el("wgTimelineSvg");
    chartSvg.innerHTML = "";
    const cw = 900, ch = 220, ml = 48, mr = 48, mt = 20, mb = 30;
    const pw = cw - ml - mr, ph = ch - mt - mb;
    const maxH = Math.max(86, ...pts.map((p) => Number(p.hour_h)));
    const xOf = (h) => ml + (h / maxH) * pw;
    const yOf = (pct) => mt + (1 - Math.min(105, Math.max(0, pct)) / 105) * ph;

    chartSvg.setAttribute("viewBox", `0 0 ${cw} ${ch}`);
    chartSvg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    chartSvg.appendChild(svgEl("rect", { x: ml, y: mt, width: pw, height: ph, fill: "#f8fafc", stroke: "#cbd5e1" }));
    for (const th of [35, 48, 70]) {
      chartSvg.appendChild(svgEl("line", { x1: ml, y1: yOf(th), x2: cw - mr, y2: yOf(th), stroke: "#94a3b8", "stroke-dasharray": "4,4", "stroke-width": 1 }));
      chartSvg.appendChild(svgEl("text", { x: ml - 6, y: yOf(th) + 3, "text-anchor": "end", fill: "#475569", "font-size": 10 }, `${th}%`));
    }
    if (pts.length > 1) {
      const bLine = pts.map((p) => `${xOf(p.hour_h).toFixed(1)},${yOf(p.blue_slant_pct).toFixed(1)}`).join(" ");
      const rLine = pts.map((p) => `${xOf(p.hour_h).toFixed(1)},${yOf(p.red_slant_pct).toFixed(1)}`).join(" ");
      const fLine = pts.map((p) => `${xOf(p.hour_h).toFixed(1)},${yOf(p.frontal_df_pct).toFixed(1)}`).join(" ");
      const byLine = pts.map((p) => `${xOf(p.hour_h).toFixed(1)},${yOf(p.bypass_df_pct).toFixed(1)}`).join(" ");
      chartSvg.appendChild(svgEl("polyline", { points: bLine, fill: "none", stroke: "#1d4ed8", "stroke-width": 2.4 }));
      chartSvg.appendChild(svgEl("polyline", { points: rLine, fill: "none", stroke: "#b91c1c", "stroke-width": 2.4 }));
      chartSvg.appendChild(svgEl("polyline", { points: fLine, fill: "none", stroke: "#f97316", "stroke-width": 1.6, "stroke-dasharray": "5,3" }));
      chartSvg.appendChild(svgEl("polyline", { points: byLine, fill: "none", stroke: "#15803d", "stroke-width": 2.0, "stroke-dasharray": "3,2" }));
    }
    chartSvg.appendChild(svgEl("text", { x: cw / 2, y: ch - 6, "text-anchor": "middle", fill: "#334155", "font-size": 11, "font-weight": 700 }, "96-Hr NTC Campaign Timeline (Blue Slant = Blue | Red Slant = Red | Frontal DF = Orange | Bypass DF = Green)"));
  }

  function renderOrbatView() {
    const oMap = state.data.orbat_svgs || {};
    const tMap = state.data.threattemp_svgs || {};
    const oKeys = Object.keys(oMap);
    const tKeys = Object.keys(tMap);
    if (!oMap[state.orbatKey] && oKeys.length) state.orbatKey = oKeys[0];
    if (!tMap[state.ttKey] && tKeys.length) state.ttKey = tKeys[0];

    const oSel = el("orbatSelector");
    oSel.innerHTML = "";
    for (const k of oKeys) {
      const b = document.createElement("button");
      b.className = "btn" + (k === state.orbatKey ? " primary" : "");
      b.textContent = k;
      b.addEventListener("click", () => {
        state.orbatKey = k;
        renderOrbatView();
      });
      oSel.appendChild(b);
    }

    el("orbatSvgHost").innerHTML = oMap[state.orbatKey] || "";
    el("orbatSvgHost").querySelectorAll("svg").forEach((s) => s.setAttribute("preserveAspectRatio", "xMidYMid meet"));

    const tSel = el("ttSelector");
    tSel.innerHTML = "";
    for (const k of tKeys) {
      const b = document.createElement("button");
      b.className = "btn" + (k === state.ttKey ? " primary" : "");
      b.textContent = k.replace("__", " / ");
      b.addEventListener("click", () => {
        state.ttKey = k;
        renderOrbatView();
      });
      tSel.appendChild(b);
    }

    el("ttSvgHost").innerHTML = tMap[state.ttKey] || "";
    el("ttSvgHost").querySelectorAll("svg").forEach((s) => s.setAttribute("preserveAspectRatio", "xMidYMid meet"));

    const q = (el("vehFilterInput").value || "").trim().toLowerCase();
    const rows = (state.data.vehicles || []).filter((v) =>
      !q ||
      v.vehicle_id.toLowerCase().includes(q) ||
      v.short_name.toLowerCase().includes(q) ||
      v.faction.toLowerCase().includes(q) ||
      v.primary_weapon.toLowerCase().includes(q)
    );
    el("vehicleTableBody").innerHTML = rows
      .map((v) => `
        <tr>
          <td><span class="pill ${v.faction === "BLUE" ? "blue" : "red"}">${v.faction}</span> <strong>${v.short_name}</strong></td>
          <td>${v.category} / ${v.mobility_class}</td>
          <td>${v.max_slope_deg}&deg; / ${v.road_tether_m ?? "Free"}m</td>
          <td>DF ${v.df_eff_range_m || 0}m | ATGM ${v.atgm_range_m || 0}m | IF ${v.if_max_range_m || 0}m | ADA ${v.ada_range_m || 0}m</td>
          <td>${v.dwell_limber_s ? v.dwell_limber_s + "s" : "-"}</td>
          <td>${v.primary_weapon}</td>
        </tr>
      `)
      .join("");
  }

  function renderDoctrineView() {
    el("doctempTableBody").innerHTML = (state.data.doctemp_recon_standoffs || [])
      .map((d) => `
        <tr>
          <td><strong>${d.doctemp_id}</strong><br/><small>${d.name}</small></td>
          <td>${d.bn_to_obs_km ?? "-"} km</td>
          <td>${d.feba_to_btg_recon_km ?? "-"} km</td>
          <td>${d.btg_to_dtg_recon_km ?? "-"} km</td>
          <td>${d.total_depth_km} km</td>
          <td><small>${d.source_ref}</small></td>
        </tr>
      `)
      .join("");

    el("callTableBody").innerHTML = (state.data.call_vs_mbct || [])
      .map((c) => `
        <tr>
          <td><strong>${c.aa_id}</strong><br/><small>${c.call_id}</small></td>
          <td><b>${c.call_lesson}</b><br/><small>${c.historical_killbox_risk}</small></td>
          <td>${c.day1_unadapted_opportunity}</td>
          <td>${c.enemy_vote_adaptation}</td>
        </tr>
      `)
      .join("");

    const ql = state.data.qa_ledger || {};
    const cards = [];
    for (const r of ql.phase1 || []) {
      cards.push({ tag: "PHASE 1", id: r.ecoa_id, ok: r.all_hard_gates_passed, note: `${r.solve_ms}ms | MC ${r.mc_intercept_rate}%` });
    }
    for (const r of ql.phase2 || []) {
      cards.push({ tag: "PHASE 2", id: r.event_id, ok: r.all_hard_gates_passed, note: `${r.solve_ms}ms | NAIs ${r.active_nais}` });
    }
    for (const r of ql.phase3 || []) {
      cards.push({ tag: "PHASE 3", id: r.wg_id, ok: r.all_hard_gates_passed, note: `${r.solve_ms}ms | RCP ${r.force_ratio}:1` });
    }
    for (const r of (ql.phase4 && ql.phase4.scenarios) || []) {
      cards.push({ tag: "PHASE 4", id: r.scenario_id, ok: r.all_hard_gates_passed, note: `Blue ${r.final_blue_slant_pct}% / Red ${r.final_red_slant_pct}%` });
    }
    el("qaLedgerHost").innerHTML = cards
      .map((c) => `
        <div class="kpi-box">
          <div class="kpi-lbl">${c.tag}</div>
          <div style="font-weight:800;font-size:12px;">${c.id}</div>
          <div style="margin-top:4px;"><span class="pill ${c.ok ? "pass" : "fail"}">${c.ok ? "HARD PASS" : "FAIL"}</span> <small>${c.note}</small></div>
        </div>
      `)
      .join("");
  }

  function switchView(viewName) {
    state.view = viewName;
    document.querySelectorAll(".nav-tab").forEach((t) => t.classList.toggle("active", t.dataset.view === viewName));
    document.querySelectorAll(".view-panel").forEach((p) => p.classList.toggle("active", p.id === `view-${viewName}`));
    if (viewName === "map") {
      renderMap();
      renderInspector();
    } else if (viewName === "eventtemp") {
      renderEventTempView();
    } else if (viewName === "wargame") {
      renderWargameView();
    } else if (viewName === "orbat") {
      renderOrbatView();
    } else if (viewName === "doctrine") {
      renderDoctrineView();
    }
  }

  async function postLiveApi(endpoint, bodyObj) {
    if (!state.liveMode) return;
    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bodyObj),
      });
      if (!resp.ok) return;
      const updated = await resp.json();
      if (updated && updated.phase_result) {
        const phases = state.data.campaign.phase_results || [];
        const idx = phases.findIndex((p) => p.phase_idx === updated.phase_result.phase_idx);
        if (idx >= 0) {
          phases[idx] = updated.phase_result;
          state.phaseIdx = idx;
        }
        state.bdaOverrides = {};
        state.clientPins = {};
        renderPhaseButtons();
        renderMap();
        renderInspector();
      }
    } catch (_) {
      /* Safe fallback in offline/disconnected browser */
    }
  }

  async function detectLiveServer() {
    if (!window.location.protocol.startsWith("http")) return;
    try {
      const r = await fetch("/api/health");
      if (r.ok) {
        const info = await r.json();
        if (info && info.mode === "live") {
          state.liveMode = true;
          const badge = el("modeBadge");
          badge.textContent = `LIVE API: ${info.campaign_id}`;
          badge.classList.add("live");
        }
      }
    } catch (_) {
      /* Offline fallback */
    }
  }

  function wireMapEvents() {
    const wrap = el("tacticalSvgWrap");
    const svg = el("tacticalSvg");
    let dragging = false;
    let moved = false;
    let lastX = 0, lastY = 0;

    wrap.addEventListener("wheel", (e) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.15 : 0.87;
      state.zoom = Math.max(1.0, Math.min(6.0, state.zoom * factor));
      if (state.zoom === 1.0) {
        state.panX = 0;
        state.panY = 0;
      }
      renderMap();
    }, { passive: false });

    wrap.addEventListener("mousedown", (e) => {
      if (state.pinMode) return;
      dragging = true;
      moved = false;
      lastX = e.clientX;
      lastY = e.clientY;
    });

    window.addEventListener("mousemove", (e) => {
      const rect = svg.getBoundingClientRect();
      if (e.target === svg || svg.contains(e.target)) {
        const ctm = svg.getScreenCTM();
        if (ctm) {
          const pt = svg.createSVGPoint();
          pt.x = e.clientX;
          pt.y = e.clientY;
          const svgP = pt.matrixTransform(ctm.inverse());
          const [ux, uy] = pxToUtm(svgP.x, svgP.y);
          const [xmin, ymin, xmax, ymax] = state.data.meta.bounds;
          if (ux >= xmin && ux <= xmax && uy >= ymin && uy <= ymax) {
            const nai = state.data.quadrant_nais.find((n) => ux >= n.xmin && ux <= n.xmax && uy >= n.ymin && uy <= n.ymax);
            el("coordStatus").textContent = `MGRS: ${utm11nToMgrs(ux, uy, 8)} | UTM 11N: ${ux.toFixed(0)}E ${uy.toFixed(0)}N | Quadrant: ${nai ? nai.nai_code + " (" + nai.name + ")" : "Outside Box"}`;
          }
        }
      }
      if (!dragging) return;
      const dx = e.clientX - lastX;
      const dy = e.clientY - lastY;
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      lastX = e.clientX;
      lastY = e.clientY;
      const scale = Math.max(rect.width, 1) / (W / state.zoom);
      state.panX -= dx / scale;
      state.panY -= dy / scale;
      renderMap();
    });

    window.addEventListener("mouseup", () => {
      dragging = false;
    });

    svg.addEventListener("click", async (e) => {
      if (moved || !state.pinMode || !state.selectedUnitId) return;
      const ctm = svg.getScreenCTM();
      if (!ctm) return;
      const pt = svg.createSVGPoint();
      pt.x = e.clientX;
      pt.y = e.clientY;
      const svgP = pt.matrixTransform(ctm.inverse());
      const [ux, uy] = pxToUtm(svgP.x, svgP.y);
      state.clientPins[state.selectedUnitId] = [Math.round(ux), Math.round(uy)];
      state.pinMode = false;
      wrap.classList.remove("pin-mode");
      renderMap();
      renderInspector();
      if (state.liveMode) {
        const pr = getActivePhase();
        await postLiveApi("/api/pin-sighting", {
          hour_h: pr ? pr.hour_h : 24,
          unit_id: state.selectedUnitId,
          x: Math.round(ux),
          y: Math.round(uy),
        });
      }
    });

    el("btnZoomIn").addEventListener("click", () => {
      state.zoom = Math.min(6.0, state.zoom * 1.3);
      renderMap();
    });
    el("btnZoomOut").addEventListener("click", () => {
      state.zoom = Math.max(1.0, state.zoom / 1.3);
      if (state.zoom === 1.0) { state.panX = 0; state.panY = 0; }
      renderMap();
    });
    el("btnResetZoom").addEventListener("click", () => {
      state.zoom = 1.0;
      state.panX = 0;
      state.panY = 0;
      renderMap();
    });
  }

  function wireLayerToggles() {
    const defs = [
      ["hillshade", "Fort Irwin LiDAR Hillshade"],
      ["grid", "5 km UTM 11N Grid"],
      ["nais", "60 Quadrant NAIs (DB 4)"],
      ["asym", "ISV >18° Asymmetric Routes"],
      ["df_fans", "Masked Red DF / ATGM Fans"],
      ["ada_fans", "Masked Red ADA Dome (RF)"],
      ["graphics", "FEBA / Handover / Obs / EA"],
      ["blue_aa", "Blue Frontal ME AA"],
      ["bypass", "Dijkstra ISV Bypass + DML"],
      ["key_terrain", "Key Terrain (K1-K15)"],
      ["units", "OPFOR Unit Symbols & Pins"],
    ];
    const host = el("layerToggles");
    host.innerHTML = "";
    for (const [key, label] of defs) {
      const lbl = document.createElement("label");
      lbl.className = "layer-row";
      lbl.innerHTML = `<span><input type="checkbox" ${state.layers[key] ? "checked" : ""}/>${label}</span>`;
      lbl.querySelector("input").addEventListener("change", (e) => {
        state.layers[key] = e.target.checked;
        renderMap();
      });
      host.appendChild(lbl);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    state.data = window.__IPB_DATA__;
    if (!state.data) return;

    const params = new URLSearchParams(window.location.search);
    const qView = params.get("view");
    const qTheme = params.get("theme");
    const qPhase = params.get("phase");
    const qEcoa = params.get("ecoa");
    const qWg = params.get("wg");
    const qOrbat = params.get("orbat");

    if (qTheme && ["light", "dark", "redlens"].includes(qTheme)) {
      state.theme = qTheme;
    }
    document.body.setAttribute("data-theme", state.theme);
    el("themeSelect").value = state.theme;

    if (qPhase !== null && !Number.isNaN(Number(qPhase))) {
      state.phaseIdx = Number(qPhase);
    }
    if (qEcoa) {
      const matched = Object.keys(state.data.event_temps || {}).find((k) => k.startsWith(qEcoa));
      if (matched) state.ecoaKey = matched;
    }
    if (qWg && state.data.wargames && state.data.wargames[qWg]) {
      state.wgKey = qWg;
    }
    if (qOrbat && state.data.orbat_svgs && state.data.orbat_svgs[qOrbat]) {
      state.orbatKey = qOrbat;
    }

    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    el("themeSelect").addEventListener("change", (e) => {
      state.theme = e.target.value;
      document.body.setAttribute("data-theme", state.theme);
    });

    el("vehFilterInput").addEventListener("input", renderOrbatView);

    wireLayerToggles();
    renderPhaseButtons();
    wireMapEvents();
    detectLiveServer();

    switchView(qView && ["map", "eventtemp", "wargame", "orbat", "doctrine"].includes(qView) ? qView : "map");
  });
})(typeof globalThis !== "undefined" ? globalThis : window);
