"""DB 4 Builder: Consolidated Avenues of Approach, CALL NTC Lessons & First-MBCT (ISV) Deltas."""

from __future__ import annotations

import importlib.util
import math
import sqlite3
from pathlib import Path
from typing import Any

QUADRANT_NAIS_PATH = Path(__import__("os").environ.get("NTC_CATALOG_LEGACY_DIR", "data/legacy_catalog")) / "quadrant_nais.py"


def populate_db4(conn: sqlite3.Connection) -> dict[str, int]:
    """Assemble full-theater AAs strictly from DB3 Mobility Corridors & map CALL + MBCT-ISV lessons."""

    aa_specs: list[dict[str, Any]] = [
        {
            "aa_id": "AA_BLUE_OPT1_CENTRAL",
            "name": "Blue AA1 Central: Bicycle Lake -> Debnam -> Razish -> Siberia -> Alpha Pass",
            "faction": "BLUE",
            "direction": "W->E->NE",
            "echelon": "BDE",
            "option": "OPT1_DUAL_CORRIDOR",
            "conceal": "LOW",
            "seq": [
                ("MC_BASIN_BICYCLE_LAKE", "INGRESS"),
                ("MC_MCOO_DEBNAM_PASS_ENTRANCE_CHANNEL", "KEY_CHOKE"),
                ("MC_BASIN_CRASH_RAZISH", "APPROACH"),
                ("MC_PASS_CLINT_EASTWOOD_PASS", "APPROACH"),
                ("MC_BASIN_CENTRAL_SIBERIA", "APPROACH"),
                ("MC_BASIN_BARASU_ALPHA_NE", "LATERAL_TURN"),
                ("MC_MCOO_ALPHA_PASS_BREACH_CHANNEL", "OBJECTIVE_EXIT"),
            ],
            "summary": "Classic Option 1 Central Corridor thrust: fast on hardball MSR Bull Run/Titanium, but funneled directly through Debnam, Crash Hill, Razish, and Alpha Pass kill sacks.",
        },
        {
            "aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
            "name": "Blue AA2 North: FOB Denver -> North Valley -> Iron Triangle -> Granite Pass",
            "faction": "BLUE",
            "direction": "SW->NE",
            "echelon": "BN",
            "option": "OPT1_DUAL_CORRIDOR",
            "conceal": "MODERATE",
            "seq": [
                ("MC_BASIN_BICYCLE_LAKE", "INGRESS"),
                ("MC_BASIN_NORTH_PIONEER_DRINKWATER", "APPROACH"),
                ("MC_BASIN_IRON_TRIANGLE_GRANITE", "APPROACH"),
                ("MC_PASS_GRANITE_PASS", "OBJECTIVE_EXIT"),
            ],
            "summary": "Northern flank/envelopment corridor skirting K8 CHOD Hill into Iron Triangle and Granite Pass.",
        },
        {
            "aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
            "name": "Blue AA3 Southern Hook: Langford -> TV Hill -> K4 Whale Gap -> Bitter Springs N -> School Bus -> Alpha Pass",
            "faction": "BLUE",
            "direction": "SW->E->N",
            "echelon": "BDE",
            "option": "OPT2_SOUTHERN_HOOK",
            "conceal": "MODERATE",
            "seq": [
                ("MC_BASIN_LANGFORD_SOUTH", "INGRESS"),
                ("MC_MCOO_TV_HILL_LANGFORD_CHOKE_GAP", "KEY_CHOKE"),
                ("MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "KEY_CHOKE"),
                ("MC_BASIN_BITTER_SPRINGS_NTURN", "LATERAL_TURN"),
                ("MC_MCOO_SCHOOL_BUS_WADI_INFILTRATION_CHANNEL", "APPROACH"),
                ("MC_BASIN_CENTRAL_SIBERIA", "APPROACH"),
                ("MC_BASIN_BARASU_ALPHA_NE", "APPROACH"),
                ("MC_MCOO_ALPHA_PASS_BREACH_CHANNEL", "OBJECTIVE_EXIT"),
            ],
            "summary": "Option 2 Southern Hook main highway: bypasses Razish/Debnam altogether via Langford -> K4 Whale Gap -> Bitter Springs north turn toward Barasu/Alpha.",
        },
        {
            "aa_id": "AA_BLUE_MBCT_VOD_NTURN",
            "name": "Blue MBCT Asymmetric Axis: YBR -> Valley of Death -> NAI 312 North Turn -> John Wayne / Siberia",
            "faction": "BLUE",
            "direction": "W->NE->N",
            "echelon": "BN",
            "option": "OPT2_MBCT_BYPASS",
            "conceal": "HIGH",
            "seq": [
                ("MC_BASIN_LANGFORD_SOUTH", "INGRESS"),
                ("MC_MCOO_YELLOW_BRICK_ROAD_DEFILADE_CHANNEL", "APPROACH"),
                ("MC_MCOO_VALLEY_OF_DEATH_DEFILADE_CUT", "KEY_CHOKE"),
                ("MC_BASIN_EAST_TIEFORT_NTURN", "LATERAL_TURN"),
                ("MC_PASS_JOHN_WAYNE_PASS", "OBJECTIVE_EXIT"),
                ("MC_MCOO_SIBERIAN_SADDLE_INFILTRATION_CHANNEL", "OBJECTIVE_EXIT"),
            ],
            "summary": "Signature 81st MBCT (ISV) bypass avoiding K4 Whale Gap entirely: uses Yellow Brick Road & Valley of Death defilade before hooking straight North across NAI 312 flat into Siberia.",
        },
        {
            "aa_id": "AA_BLUE_SOUTH_ALVORD_ENV",
            "name": "Blue Deep Southern Envelopment: MSR Nelson -> Alvord South Gap -> Porta Potti Wadi -> Barasu",
            "faction": "BLUE",
            "direction": "W->E->N",
            "echelon": "BN",
            "option": "SOUTHERN_ENVELOPMENT",
            "conceal": "HIGH",
            "seq": [
                ("MC_BASIN_LANGFORD_SOUTH", "INGRESS"),
                ("MC_BASIN_NELSON_SOUTH_WHALE", "APPROACH"),
                ("MC_MCOO_ALVORD_SOUTH_GAP_INFILTRATION_CHANNE", "KEY_CHOKE"),
                ("MC_MCOO_PORTA_POTTI_WADI_CANYON_CHANNEL", "LATERAL_TURN"),
                ("MC_BASIN_CENTRAL_SIBERIA", "OBJECTIVE_EXIT"),
            ],
            "summary": "High-speed southern skirt along MSR Nelson past The Whale's southern apron, enveloping behind 11th ACR Support Zone via Alvord & Porta Potti Wadi.",
        },
        {
            "aa_id": "AA_RED_CENTRAL_SPOILING",
            "name": "OPFOR AA1 Main/Spoiling: Siberia -> Clint Eastwood -> Razish -> Debnam",
            "faction": "OPFOR",
            "direction": "E->W",
            "echelon": "BDE",
            "option": "RED_INTEGRATED_ATK",
            "conceal": "LOW",
            "seq": [
                ("MC_BASIN_CENTRAL_SIBERIA", "INGRESS"),
                ("MC_PASS_CLINT_EASTWOOD_PASS", "KEY_CHOKE"),
                ("MC_BASIN_CRASH_RAZISH", "APPROACH"),
                ("MC_MCOO_DEBNAM_PASS_ENTRANCE_CHANNEL", "OBJECTIVE_EXIT"),
            ],
            "summary": "Donovian BTG Integrated Attack / Recon Attack thrust down Central Corridor to fix & rupture Blue exiting Debnam/RUBA.",
        },
        {
            "aa_id": "AA_RED_SOUTH_WHALE_CATK",
            "name": "OPFOR AA2 Whale Counterattack: Bitter Springs -> K4 Whale Gap -> Langford",
            "faction": "OPFOR",
            "direction": "NE->SW",
            "echelon": "BN",
            "option": "RED_DEFENSE_CATK",
            "conceal": "MODERATE",
            "seq": [
                ("MC_BASIN_BITTER_SPRINGS_NTURN", "INGRESS"),
                ("MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "KEY_CHOKE"),
                ("MC_MCOO_TV_HILL_LANGFORD_CHOKE_GAP", "APPROACH"),
                ("MC_BASIN_LANGFORD_SOUTH", "OBJECTIVE_EXIT"),
            ],
            "summary": "11th ACR Reserve (T-90M/APC) counterattack corridor shooting SW through Whale Gap into stalled Blue columns in No Name Valley.",
        },
        {
            "aa_id": "AA_RED_NORTH_GRANITE_REINF",
            "name": "OPFOR AA3 2nd Echelon Reinf: Alpha/Bravo -> Barasu -> Granite Pass -> Iron Triangle",
            "faction": "OPFOR",
            "direction": "NE->SW",
            "echelon": "BDE",
            "option": "RED_2ND_ECHELON",
            "conceal": "LOW",
            "seq": [
                ("MC_MCOO_ALPHA_PASS_BREACH_CHANNEL", "INGRESS"),
                ("MC_BASIN_BARASU_ALPHA_NE", "APPROACH"),
                ("MC_PASS_GRANITE_PASS", "KEY_CHOKE"),
                ("MC_BASIN_IRON_TRIANGLE_GRANITE", "OBJECTIVE_EXIT"),
            ],
            "summary": "Division 2nd Echelon / Sequel commitment corridor entering via Alpha/Bravo Passes and Granite Pass (12-18km behind 1st echelon).",
        },
    ]

    # Query DB 3 stats + DB 3x2 trafficability dynamically to compute every AA metric
    aa_rows = []
    seq_rows = []
    for spec in aa_specs:
        tot_km = 0.0
        worst_s90 = 0.0
        min_w = float("inf")
        limiting_mc = spec["seq"][0][0]
        isv_t, apc_t, ifv_t = 0.0, 0.0, 0.0

        for idx, (mc_id, role) in enumerate(spec["seq"], start=1):
            row = conn.execute(
                "SELECT length_km, slope_p90_deg, min_width_m FROM mobility_corridors WHERE mc_id=?",
                (mc_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"DB4 AA {spec['aa_id']} references unknown DB3 mc_id {mc_id}")
            lkm, s90, mw = float(row[0]), float(row[1]), float(row[2])
            tot_km += lkm
            worst_s90 = max(worst_s90, s90)
            if mw < min_w:
                min_w = mw
                limiting_mc = mc_id

            t_map = dict(
                conn.execute(
                    "SELECT vehicle_id, transit_time_min FROM mc_vehicle_trafficability WHERE mc_id=? AND vehicle_id IN ('M1301_ISV','BTR_80A','BMP_3M')",
                    (mc_id,),
                ).fetchall()
            )
            # If mounted ISV hits DISMOUNT_ONLY steep spur, use foot transit fallback (~60 min per 3km)
            isv_t += float(t_map.get("M1301_ISV", 20.0))
            apc_t += float(t_map.get("BTR_80A", 40.0))
            ifv_t += float(t_map.get("BMP_3M", 25.0))
            seq_rows.append((spec["aa_id"], idx, mc_id, role))

        aa_rows.append((
            spec["aa_id"],
            spec["name"],
            spec["faction"],
            spec["direction"],
            spec["echelon"],
            spec["option"],
            round(tot_km, 2),
            round(worst_s90, 2),
            round(min_w if min_w < float("inf") else 0.0, 1),
            limiting_mc,
            round(isv_t, 1),
            round(apc_t, 1),
            round(ifv_t, 1),
            spec["conceal"],
            spec["summary"],
        ))

    conn.executemany(
        """INSERT INTO avenues_of_approach (
            aa_id, name, faction, direction, supported_echelon, campaign_option,
            total_length_km, worst_slope_p90_deg, min_choke_width_m, limiting_choke_mc_id,
            isv_transit_min, apc_transit_min, ifv_transit_min, concealment_rating, summary
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        aa_rows,
    )
    conn.executemany(
        "INSERT INTO aa_corridor_sequence (aa_id, seq_order, mc_id, segment_role) VALUES (?,?,?,?)",
        seq_rows,
    )

    # 16 Authentic CALL / NTC 11th ACR Lessons
    call_lessons = [
        ("CALL_01", "Strip Blue Recon & Establish High-Ground DTG/BTG OPs 15-17km Forward", "RECON", "ALL", "UNIVERSAL_NTC", 0.96, "BTG_AREA_DEFENSE", "CALL NTC Reconnaissance Handbook / Ghost p187", "11th ACR places stay-behind DTG LRS/UAS teams on Crash Hill, Tiefort, and Olympus crags early to spot BCT axis commitment."),
        ("CALL_02", "Central Valley (Debnam -> Razish) Multi-BN Kill Sack", "MANEUVER", "ABCT", "ABCT_SBCT_LEGACY", 0.90, "BTG_AREA_DEFENSE", "CALL NTC Central Corridor Studies", "Rotational ABCT/SBCTs rolling straight up MSR Bull Run without clearing K8 CHOD Hill suffer heavy AT-10/Kornet crossfires in EA Iron."),
        ("CALL_03", "Whale Gap (K4) Canalization + Delayed CAR Counterattack", "MANEUVER", "ABCT", "ABCT_SBCT_LEGACY", 0.88, "BTG_MANEUVER_DEFENSE", "CALL NTC Southern Hook Studies", "Heavy forces stacking through the narrow K4 Whale Gap saddle face pre-registered 152mm prep + T-90M CATK off Bitter Springs."),
        ("CALL_04", "Complex Obstacle Belt + 50m Apparent Bait Lane", "OBSTACLES", "ABCT", "ABCT_SBCT_LEGACY", 0.92, "BTG_AREA_DEFENSE", "CALL NTC Countermobility TTP", "UMZ/mine belts 1.5-2km forward of BNs leave an enticing 50m unmined breach gap directly covered by interlocked Kornet/BMP-3M guns."),
        ("CALL_05", "90-Second RFC Shoot-and-Scoot & Towed vs SP Counterfire", "FIRES", "ALL", "UNIVERSAL_NTC", 0.95, "BTG_AREA_DEFENSE", "CALL NTC Fires / Counterfire TTP", "11th ACR 2S19s displace in <90s from Zoopark-1/Orlan-10 cueing; towed 2A65 guns need 210s to limber on MSR spurs."),
        ("CALL_06", "Security Zone ATGM Reserve (ATR) Held Behind PL Handover", "MANEUVER", "ALL", "UNIVERSAL_NTC", 0.94, "SEC_ZONE_COUNTER_RECON", "TC 7-100.2 Ch.5 / CALL Security Zone", "Guard forces break contact across PL Handover under smoke while standalone ATGM platoons stay masked behind the handover line."),
        ("CALL_07", "VHF Direction Finding & Emitter Targeting (Leer-3 / Zhitel)", "EW_C2", "ALL", "UNIVERSAL_NTC", 0.97, "SEC_ZONE_COUNTER_RECON", "CALL NTC CEMA / EMS Contested Ops", "Blue unmasked FM/PTT bursts and stationary BN TOCs draw artillery within 3-5 minutes of RF fix."),
        ("CALL_08", "Daylight Open-Playa Exposure (Bicycle Lake / Langford)", "MANEUVER", "SBCT", "ABCT_SBCT_LEGACY", 0.86, "BTG_INTEGRATED_ATTACK", "CALL NTC Movement to Contact", "Vehicular movement across zero-cover playas during daylight or thermal crossover enables 6-8km visual/drone cueing."),
        ("CALL_09", "Granite Pass / Alpha Pass Defile Column Compression", "MANEUVER", "SBCT", "ABCT_SBCT_LEGACY", 0.89, "BTG_AREA_DEFENSE", "CALL NTC Defile Operations", "Narrow <400m mountain passes elongate BN road marches 2-3x, stranding rear sustainment/arty behind stalled lead vehicles."),
        ("CALL_10", "Seam Exploitation Between Adjacent BNs / Dispersed Detachments", "MANEUVER", "ALL", "UNIVERSAL_NTC", 0.91, "BTG_DISPERSED_ATTACK", "CALL NTC Defense & Seam Lessons", "11th ACR scouts probe the lateral gap between Blue BN-1 and BN-2 (e.g. NAI 312 / John Wayne) to bypass strongpoints."),
        ("CALL_11", "Heavy Tank Wedge Templated Against Slow Breach Columns", "MANEUVER", "ABCT", "ABCT_SBCT_LEGACY", 0.84, "BTG_INTEGRATED_ATTACK", "CALL NTC Armor Counterattack TTP", "Assumes Blue spends 35-50 minutes reducing valley minefields with plows/MICLIC while Red CAR maneuvers off-road to strike."),
        ("CALL_12", "HE-VT & Thermal UAS Attrition of Stationary Staging/SBFs", "FIRES", "IBCT", "UNIVERSAL_NTC", 0.93, "BTG_AREA_DEFENSE", "CALL NTC Dismounted / IBCT Studies", "Once dismounted infantry concentrations or SBF ridges stabilize for >15 minutes, 120mm/152mm airburst and Lancet/FPV cue rapidly."),
        ("CALL_13", "Mountain Crag Dismount Screen Bypassing Wheeled BTR Screens", "RECON", "IBCT", "UNIVERSAL_NTC", 0.87, "SEC_ZONE_COUNTER_RECON", "CALL NTC Light-vs-Mech Asymmetry", "Mounted BTR-80A guards cannot climb >18 deg spurs, allowing light/foot recon to infiltrate flanks unless OPFOR inserts foot teams."),
        ("CALL_14", "Wheeled BTR-80A / 8x8 Pantsir Strict Road-Tether Vulnerability", "SUSTAINMENT", "ALL", "UNIVERSAL_NTC", 0.90, "SEC_ZONE_COUNTER_RECON", "CALL NTC 21st MECH APC Diagnostics", "21st MECH APC BTRs & heavy 8x8 ADA avoid rocky boulders and cluster <=1.2km off graded MSRs and flat Bitter Springs hardpack."),
        ("CALL_15", "Scatterable UMZ Rapid Reseal Behind Lead Breach", "OBSTACLES", "ABCT", "ABCT_SBCT_LEGACY", 0.85, "BTG_AREA_DEFENSE", "CALL NTC FASCAM/UMZ TTP", "UMZ minelayers fire scatterable AT mines behind Blue's lead company to isolate forward breach forces."),
        ("CALL_16", "SHORAD / SA-22 / Tor C-UAS Bubble Protecting Fires & C2", "ADA", "ALL", "UNIVERSAL_NTC", 0.92, "BTG_AREA_DEFENSE", "CALL NTC IADS & UAS Attrition", "Layered Tor-M2/Pantsir/Zhitel strips Blue sUAS BDA over Razish and Bitter Springs unless Blue executes SEAD/EA first."),
    ]
    conn.executemany(
        """INSERT INTO call_lessons (
            call_id, title, domain, legacy_bct_basis, applicability, ntc_frequency_weight, doctemp_id, citation, summary
        ) VALUES (?,?,?,?,?,?,?,?,?)""",
        call_lessons,
    )

    # AA <-> CALL Mappings (>=24)
    aa_call_maps = [
        ("AA_BLUE_OPT1_CENTRAL", "CALL_01", "MC_BASIN_CRASH_RAZISH", "Crash Hill & CHOD OPs track Debnam exit >12km out", "EXTREME", "Mask OPs behind Crash Hill; cue 2S19 before LD crossing"),
        ("AA_BLUE_OPT1_CENTRAL", "CALL_02", "MC_BASIN_CRASH_RAZISH", "Main valley forces funnel into EA Iron crossfire", "EXTREME", "Mass BMP-3M/Kornet on CHOD & Tiefort north shelves"),
        ("AA_BLUE_OPT1_CENTRAL", "CALL_04", "MC_BASIN_CRASH_RAZISH", "1.8km AT minebelt + 50m bait gap astride MSR Bull Run", "EXTREME", "Hold fire until lead platoon enters bait gap"),
        ("AA_BLUE_OPT1_CENTRAL", "CALL_08", "MC_BASIN_BICYCLE_LAKE", "Bicycle Lake flat exposes westbound/eastbound daylight moves", "HIGH", "Long-range UAS/GSR tracking at 10km"),
        ("AA_BLUE_OPT1_CENTRAL", "CALL_11", "MC_PASS_CLINT_EASTWOOD_PASS", "Clint Eastwood wadi stages T-90M CAR for lateral blow", "HIGH", "Counterattack W along N3908 once breach stalls"),
        ("AA_BLUE_OPT1_CENTRAL", "CALL_16", "MC_BASIN_CENTRAL_SIBERIA", "Dense Tor/Pantsir umbrella protects Razish-Siberia BZ", "HIGH", "Deny Blue sUAS BDA; intercept low-flying aviation"),
        ("AA_BLUE_OPT1_NORTH_GRANITE", "CALL_09", "MC_PASS_GRANITE_PASS", "Granite Pass narrows BN frontage, stretching tail to 4+ km", "EXTREME", "Register 152mm TRPs on Granite throat; block exit"),
        ("AA_BLUE_OPT1_NORTH_GRANITE", "CALL_10", "MC_BASIN_IRON_TRIANGLE_GRANITE", "Iron Triangle side draws permit sneaky seam probes", "MODERATE", "Deploy Kredo-1M & dismounted OPs on ridge spurs"),
        ("AA_BLUE_OPT1_NORTH_GRANITE", "CALL_05", "MC_BASIN_IRON_TRIANGLE_GRANITE", "Iron Triangle wadis mask 2S19/2A65 PAAs <90s displacement", "HIGH", "Shoot-and-scoot north-south between rocky draws"),
        ("AA_BLUE_OPT2_WHALE_HOOK", "CALL_03", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "K4 Whale Gap creates classic 300m-wide chokepoint", "EXTREME", "Channelize lead BN with obstacles; trigger CAR off Bitter Springs"),
        ("AA_BLUE_OPT2_WHALE_HOOK", "CALL_06", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "Day 1-2 Guard breaks contact east behind PL Whale Handover", "HIGH", "ATR Hot-3/Kornet covers K4 mouth from MBZ side"),
        ("AA_BLUE_OPT2_WHALE_HOOK", "CALL_14", "MC_BASIN_BITTER_SPRINGS_NTURN", "21st APC BTR-80A & Pantsir pack along Bitter Springs hardpack", "HIGH", "Anchor wheeled defenses <=1.2km off Bitter Springs / Nelson"),
        ("AA_BLUE_OPT2_WHALE_HOOK", "CALL_07", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "Tiefort-Whale Gap RF funnel creates strong VHF/EW chokepoint", "HIGH", "Mask Leer-3 behind Bitter Springs shoulder; DF lead CPs"),
        ("AA_BLUE_OPT2_WHALE_HOOK", "CALL_15", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "UMZ fires scatterable mines behind K4 lead elements", "HIGH", "Isolate lead CO east of K4 from follow-on CSS"),
        ("AA_BLUE_MBCT_VOD_NTURN", "CALL_13", "MC_MCOO_YELLOW_BRICK_ROAD_DEFILADE_CHANNEL", "Yellow Brick Road & VOD steep cuts defeat BTR-80A wheels", "MODERATE", "Wheeled OPFOR leaves saddle unguarded unless foot-screened"),
        ("AA_BLUE_MBCT_VOD_NTURN", "CALL_10", "MC_BASIN_EAST_TIEFORT_NTURN", "NAI 312 N-Turn basin opens 8km flat bypass straight to JW/Siberia", "HIGH", "Must extend Northern Screen to catch ISV turning north"),
        ("AA_BLUE_MBCT_VOD_NTURN", "CALL_12", "MC_MCOO_VALLEY_OF_DEATH_DEFILADE_CUT", "ISV dismount pockets along Tiefort wall vulnerable to HE-VT", "HIGH", "Pre-register 120mm airburst & Orlan thermal on wadi mouths"),
        ("AA_BLUE_MBCT_VOD_NTURN", "CALL_01", "MC_MCOO_SIBERIAN_SADDLE_INFILTRATION_CHANNEL", "DTG cliff OPs on Tiefort/JW watch saddle exit", "HIGH", "Cue rapid 2S19 fires when dismounts cross skyline"),
        ("AA_BLUE_SOUTH_ALVORD_ENV", "CALL_07", "MC_BASIN_NELSON_SOUTH_WHALE", "Fast southern dash forces Blue long-range VHF/relays", "MODERATE", "DF Southern Guard/EW links along Nelson highway"),
        ("AA_BLUE_SOUTH_ALVORD_ENV", "CALL_14", "MC_MCOO_PORTA_POTTI_WADI_CANYON_CHANNEL", "Porta Potti Wadi rock narrows block 8x8 wheeled OPFOR pursuit", "LOW", "ISV dismounts bypass wheeled OPFOR behind Whale southern toe"),
        ("AA_RED_CENTRAL_SPOILING", "CALL_08", "MC_PASS_CLINT_EASTWOOD_PASS", "OPFOR armored FD bursts W at 40km/h into Blue daylight assembly", "HIGH", "Fix Blue CAV at Crash Hill before Blue can set SBF"),
        ("AA_RED_CENTRAL_SPOILING", "CALL_05", "MC_BASIN_CENTRAL_SIBERIA", "RFC 2S19 + 9A51 fire 3-min prep from Siberia before displacement", "HIGH", "Destroy Blue dismount staging west of Razish"),
        ("AA_RED_SOUTH_WHALE_CATK", "CALL_03", "MC_MCOO_WHALE_GAP_PASSAGE_CHANNEL", "T-90M CATK drives SW through K4 against Blue southern wing", "HIGH", "Exploit exposed Blue flank south of Mt Olympus"),
        ("AA_RED_NORTH_GRANITE_REINF", "CALL_09", "MC_PASS_GRANITE_PASS", "2nd Echelon MTZD/Mech columns compress inside Granite Pass", "EXTREME", "Blue FASCAM/155mm interdicts 35-50 min commitment window"),
    ]
    conn.executemany(
        """INSERT INTO aa_call_mappings (
            aa_id, call_id, mc_id, tactical_effect, historical_killbox_risk, typical_11acr_response
        ) VALUES (?,?,?,?,?,?)""",
        aa_call_maps,
    )

    # First-MBCT-at-NTC Adaptation Deltas & "Enemy Gets a Vote" (18 concrete deltas)
    mbct_deltas = [
        ("D01", "AA_BLUE_OPT1_CENTRAL", "CALL_02", "ABCT stays below 15 deg in EA Iron valley floor", "MBCT dismounts 2.5km short and climbs >20 deg CHOD/Tiefort crag shoulders with Javelin", "Day 1: Red direct fire over-indexes center road; crag flanks open", "Adapted: Red pushes dismounted/BMP-3M outposts higher onto CHOD shelves", 0.90, 0.40, "HIGH"),
        ("D02", "AA_BLUE_OPT1_CENTRAL", "CALL_04", "ABCT brings heavy mine rollers/MICLIC straight into 50m bait gap", "MBCT infantry walks around complex AT belts via scree shoulders; only AT mines stop ISVs if undetected", "Day 1: Valley complex obstacles bypassed around flanks", "Adapted: Red widens UMZ scatterable minelaying across wadi mouths", 0.92, 0.35, "HIGH"),
        ("D03", "AA_BLUE_OPT1_CENTRAL", "CALL_11", "Red assumes 40-min ABCT valley breach before CAR arrives", "ISV BNs bypass at 48-55 km/h or infiltrate night ridges before tracked CAR closes", "Day 1: Slow valley CAR arrives late to an empty EA", "Adapted: Red stages smaller high-speed anti-ISV spoiling detachments forward", 0.90, 0.32, "HIGH"),
        ("D04", "AA_BLUE_OPT1_CENTRAL", "CALL_01", "Heavy thermal signatures of M1A2/Bradley detected easily on approach", "Compact M1301 ISV & dispersed foot pods carry far lower thermal/acoustic signature", "Day 1: Later Red visual detection until closer to CSOP", "Adapted: 11th ACR relies heavier on Orlan-10/ZALA thermal sweeps & Kredo-1M", 0.85, 1.15, "HIGH"),
        ("D05", "AA_BLUE_OPT1_NORTH_GRANITE", "CALL_09", "Dense 30-vehicle ABCT armor stacks bumper-to-bumper in Granite Pass", "9-pax ISVs use micro-terrain Dispersion Pods & bypass via West Granite trail", "Day 1: Fewer armored targets stacked on Granite main road", "Adapted: Red covers West Granite Saddle & scatters UMZ on flanking spurs", 0.88, 0.48, "HIGH"),
        ("D06", "AA_BLUE_OPT1_NORTH_GRANITE", "CALL_05", "Standard 152mm DPICM/AT fires aimed at armored columns", "Soft open-top ISVs take catastrophic losses from even 120mm HE-VT airburst", "Day 1: Unadapted enemy focuses ATGM/sabot over airburst HE-VT", "Adapted: 11th ACR switches fire priority to HE-VT/airburst vs dismount pockets", 0.75, 1.25, "HIGH"),
        ("D07", "AA_BLUE_OPT2_WHALE_HOOK", "CALL_03", "Southern Hook forces drive straight into K4 Whale Gap mouth (406/408)", "BN-1 hooks N around Tiefort (NAI 312) or dismounts up YBR/Mt Olympus before K4", "Day 1: Heavy Red ATGM/obstacles parked at K4 watch half the BDE disappear N", "Adapted: Red widens Guard/Screen north past NAI 312 & covers Mt Olympus south flank", 0.92, 0.40, "HIGH"),
        ("D08", "AA_BLUE_OPT2_WHALE_HOOK", "CALL_06", "Enemy assumes steady W->E pressure straight against Guard facing West", "Fast ISVs threaten northern/southern wrap behind Security Zone Guard before Handover", "Day 1: Guard gets outflanked before triggering DP-1 smoke bound", "Adapted: Guard pulls Trigger DP-1 earlier & pairs ATR ambush with flank UAS", 0.85, 1.10, "HIGH"),
        ("D09", "AA_BLUE_OPT2_WHALE_HOOK", "CALL_14", "Wheeled BTR-80A expects symmetrical road-tethered Stryker peer", "Unarmored ISVs move off-MSR on sand/wash routes BTR-80A hesitates to chase in dark", "Day 1: Wheeled 21st BTG blinded away from Nelson/Bitter Springs roads", "Adapted: 21st BTG pairs dismounted AT/recon teams off-road with road-tethered BTRs", 0.95, 1.18, "HIGH"),
        ("D10", "AA_BLUE_OPT2_WHALE_HOOK", "CALL_07", "Standard BCT TOCs have large antenna/generator thermal & RF footprints", "Mobile ISV BNs & MFRC rely heavily on dispersed VHF/SATCOM on the move", "Day 1: Fewer static BCT tent-TOC targets in open basins", "Adapted: 11th ACR shifts Leer-3/Zhitel/Lorandit toward mobile VHF bursts & MFRC nets", 0.95, 1.20, "HIGH"),
        ("D11", "AA_BLUE_OPT2_WHALE_HOOK", "CALL_15", "Scatterable mines aimed only at paved MSRs trap heavy tracks", "ISVs easily steer wide into soft washes around road-only minelets", "Day 1: Road cratering bypassed 500m laterally in sand", "Adapted: UMZ density shifts from centerline roads onto wash bottlenecks & exits", 0.88, 0.45, "MEDIUM"),
        ("D12", "AA_BLUE_MBCT_VOD_NTURN", "CALL_13", "Legacy BCTs treat YBR / Valley of Death as Slow-Go/No-Go obstacles", "ISVs ride to VOD edge & dismount foot Co through VOD -> wide 8km NAI 312 flat", "Day 1: Minimal OPFOR screen north of Tiefort/VOD -> clean flank turn!", "Adapted: 11th ACR inserts foot patrols & UMZ strips inside VOD East Outlet", 0.30, 1.18, "HIGH"),
        ("D13", "AA_BLUE_MBCT_VOD_NTURN", "CALL_10", "Historical 11th ACR centers VOD/Crash/Whale screens overlooking main valleys", "NAI 312 basin (E 44-52, N 01-05) offers a 4.6 deg p90 flat highway directly to Siberia", "Day 1: Exploitable asymmetric North Turn window while Red eyes face West", "Adapted: Northern Screen expands +14% north to cover NAI 312 -> JW turn", 0.35, 1.20, "HIGH"),
        ("D14", "AA_BLUE_MBCT_VOD_NTURN", "CALL_12", "Dismounted IBCT takes 4+ hours to approach Siberia from RUBA", "ISVs compress approach to <45 min before final 2.5km dismount assault", "Day 1: 11th ACR timeline estimates underestimate ISV tempo by 3-4x", "Adapted: Orlan-10 patrols shift forward + HE-VT TRPs lock onto 2.5km drop-off points", 0.65, 1.22, "HIGH"),
        ("D15", "AA_BLUE_MBCT_VOD_NTURN", "CALL_01", "DTG OPs focused mainly on Debnam & K4 Whale Gap", "Requires optical/thermal coverage across Tiefort eastern saddles & John Wayne flats", "Day 1: Saddle infiltration slips between OPs", "Adapted: DTG adds roving UAS/thermal eyes on North Outlet & John Wayne", 0.70, 1.15, "HIGH"),
        ("D16", "AA_BLUE_SOUTH_ALVORD_ENV", "CALL_07", "Extended southern hooks lose terrestrial FM retransmission behind The Whale", "Deep ISV envelopments require high-angle/UAS relay or strict PACE comms", "Day 1: High surprise if comms discipline holds", "Adapted: Leer-3/Zhitel targets southern flank retrans peaks", 0.85, 1.15, "MEDIUM"),
        ("D17", "AA_BLUE_SOUTH_ALVORD_ENV", "CALL_14", "Wheeled OPFOR Reserve assumes Blue needs wide MSR Nelson corridor", "MBCT threads Porta Potti Wadi canyon cut straight into Barasu's exposed rear", "Day 1: Alvord / Porta Potti practically unopposed by wheeled BTRs", "Adapted: 11th ACR stages light AT/engineer security blocking southern wadi exits", 0.40, 1.05, "MEDIUM"),
        ("D18", "AA_BLUE_OPT1_CENTRAL", "CALL_16", "Traditional BCT relies on DIV aviation + large fixed-wing ISR", "MBCT relies heavily on organic low-altitude sUAS vulnerable to Zhitel & Pantsir", "Day 1: Organic MFRC sUAS disrupted if flown unmasked into IADS core", "Adapted: Combined Zhitel EW + C-UAS bubbles specifically hunt quad/fixed sUAS links", 0.90, 1.18, "HIGH"),
    ]
    conn.executemany(
        """INSERT INTO mbct_isv_deltas (
            delta_id, aa_id, call_id, legacy_assumption, isv_mbct_reality,
            day1_unadapted_opportunity, enemy_vote_adaptation, weight_day1, weight_adapted, confidence
        ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        mbct_deltas,
    )

    # Ingest Official 60-NAI Quadrant Catalog (read-only import from Catalog source)
    nai_rows: list[tuple[Any, ...]] = []
    if QUADRANT_NAIS_PATH.exists():
        spec_q = importlib.util.spec_from_file_location("catalog_quadrant_nais", str(QUADRANT_NAIS_PATH))
        if spec_q and spec_q.loader:
            mod_q = importlib.util.module_from_spec(spec_q)
            spec_q.loader.exec_module(mod_q)
            kt_list = conn.execute("SELECT kt_id, x, y FROM key_terrain").fetchall()
            mc_list = conn.execute("SELECT mc_id, centroid_x, centroid_y FROM mobility_corridors").fetchall()

            for qn in getattr(mod_q, "QUADRANT_NAIS", []):
                cx, cy = float(qn["ctr"][0]), float(qn["ctr"][1])
                u0, u1, u2, u3 = (float(v) for v in qn["utm"])
                best_kt = min(kt_list, key=lambda k: (float(k[1]) - cx) ** 2 + (float(k[2]) - cy) ** 2, default=None)
                kt_id = best_kt[0] if best_kt and math.hypot(float(best_kt[1]) - cx, float(best_kt[2]) - cy) <= 6000.0 else None
                best_mc = min(mc_list, key=lambda m: (float(m[1]) - cx) ** 2 + (float(m[2]) - cy) ** 2, default=None)
                mc_id = best_mc[0] if best_mc and math.hypot(float(best_mc[1]) - cx, float(best_mc[2]) - cy) <= 5000.0 else None
                nid = int(qn["id"])
                nai_rows.append((
                    nid,
                    f"NAI {nid}",
                    str(qn["quad"]),
                    str(qn.get("quad_label") or qn["quad"]),
                    str(qn["name"]),
                    u0, u1, u2, u3,
                    cx, cy,
                    str(qn.get("corners", {}).get("ctr") or ""),
                    str(qn.get("elev") or ""),
                    str(qn.get("pir") or ""),
                    str(qn.get("ltiov") or ""),
                    str(qn.get("short_ind") or ""),
                    str(qn.get("terrain_los") or ""),
                    str(qn.get("call_hpt") or ""),
                    kt_id,
                    mc_id,
                ))
    conn.executemany(
        """INSERT INTO quadrant_nais (
            nai_id, nai_code, quadrant, quad_label, name,
            xmin, ymin, xmax, ymax, cx, cy, mgrs_ctr,
            elev_range, pir_ref, ltiov, short_indicator, terrain_los, call_hpt,
            nearest_kt_id, nearest_mc_id
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        nai_rows,
    )

    return {
        "avenues_of_approach": len(aa_rows),
        "aa_corridor_sequence": len(seq_rows),
        "call_lessons": len(call_lessons),
        "aa_call_mappings": len(aa_call_maps),
        "mbct_isv_deltas": len(mbct_deltas),
        "quadrant_nais": len(nai_rows),
    }
