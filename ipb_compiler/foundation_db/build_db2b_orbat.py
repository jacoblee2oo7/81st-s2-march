"""DB 2b Builder: Recursive Enemy ORBAT Line-and-Block Hierarchy + Leaf Equipment Allocations."""

from __future__ import annotations

import sqlite3
from typing import Any


def populate_db2b_orbat(conn: sqlite3.Connection) -> dict[str, int]:
    """Populate `orbat_units` and leaf-only `orbat_unit_equipment` grounded in AnB1D1 & 81st MBCT Binder."""
    units: list[tuple[Any, ...]] = []
    equip: list[tuple[str, str, int, int, str]] = []
    sort_counter = 0

    def add_unit(
        unit_id: str,
        parent_id: str | None,
        designation: str,
        short_label: str,
        echelon_id: str,
        branch_type: str,
        functional_default: str,
        wff: str,
        *,
        faction: str = "OPFOR",
        force_id: str | None = None,
        command_rel: str = "ORGANIC",
        bda_pct: int = 100,
        source_ref: str = "AnB1D1 EOoB 26-01 / 81st S2 Binder",
        notes: str = "",
    ) -> None:
        nonlocal sort_counter
        sort_counter += 10
        units.append(
            (
                unit_id,
                parent_id,
                designation,
                short_label,
                faction,
                echelon_id,
                force_id,
                branch_type,
                functional_default,
                wff,
                command_rel,
                100,
                bda_pct,
                sort_counter,
                source_ref,
                notes,
            )
        )

    def add_eq(unit_id: str, vehicle_id: str, qty_curr: int, qty_auth: int, role_note: str = "") -> None:
        equip.append((unit_id, vehicle_id, qty_auth, qty_curr, role_note))

    # =========================================================================
    # ROOT: OSC-SOUTH
    # =========================================================================
    add_unit(
        "OSC_SOUTH",
        None,
        "Operational Strategic Command - South (OSC-South)",
        "OSC-SOUTH",
        "OSC",
        "HQ_CMD",
        "C2",
        "COMMAND_CONTROL",
        bda_pct=72,
        source_ref="AnB1D1 Slide 1 / 81st MBCT EOoB",
        notes="Theater-level OPFOR command directing 2 MECH, 1 MTZD Reserve, 3 MECH IFV & operational fires.",
    )

    # =========================================================================
    # CHILD 1: 2nd MECH DIV (APC) — DTG
    # =========================================================================
    add_unit(
        "DIV_2_MECH",
        "OSC_SOUTH",
        "2nd Mechanized Division (APC) — DTG Main Effort",
        "2 MECH DIV (DTG)",
        "DTG",
        "MECH_APC",
        "ACTION",
        "MOVEMENT_MANEUVER",
        bda_pct=65,
        source_ref="AnB1D1 Slides 2-3 / S2 Binder Tab 2A-2C",
        notes="Axis 2 Center/West/East Division Tactical Group (~65% D-1 -> 48% D+1 -> 33% D+2).",
    )

    # --- 21st MECH (APC) BTG — FULL BATTALION -> COMPANY / BATTERY / PLT BREAKDOWN ---
    add_unit(
        "BTG_21_MECH_APC",
        "DIV_2_MECH",
        "21st Mechanized (APC) BTG — Center Sector",
        "21st MECH APC BTG",
        "BTG",
        "MECH_APC",
        "ACTION",
        "MOVEMENT_MANEUVER",
        force_id="MECH_APC_21",
        bda_pct=72,
        source_ref="S2 Binder Mod 1 / Tab 2B",
        notes="Center corridor BTR-80A BTG reinforced by 214 TK BN, 2411 TK Co, 251 FA BN, 2511 Prima & 2 DIV AT.",
    )

    # 211th APC BN
    add_unit("BN_211_APC", "BTG_21_MECH_APC", "211th Mechanized APC Battalion (1st OoM)", "211th APC BN", "MIBN_AGMR", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=73)
    add_unit("CO_1_211_APC", "BN_211_APC", "1/211 APC Company (Whale Gap)", "1/211 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=76)
    add_eq("CO_1_211_APC", "BTR_80A", 13, 17, "Whale Gap Forward Defense")
    add_unit("CO_2_211_APC", "BN_211_APC", "2/211 APC Company (Central BP)", "2/211 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=76)
    add_eq("CO_2_211_APC", "BTR_80A", 13, 17, "Central Battle Zone BP")
    add_unit("CO_3_211_APC", "BN_211_APC", "3/211 APC Company (Guard / Screen Support)", "3/211 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=67)
    add_eq("CO_3_211_APC", "BTR_80A", 12, 18, "Forward Security Zone Guard")
    add_unit("BTY_211_MTR", "BN_211_APC", "211 Mortar Battery (2B11 120mm)", "211 Mortar Bty", "CO", "MORTAR", "ENABLING", "FIRES", bda_pct=100)
    add_eq("BTY_211_MTR", "MTR_2B11", 6, 6, "BN Organic 120mm Indirect Support")
    add_unit("PLT_211_ATEN", "BN_211_APC", "211 AT / Engr Platoon", "211 AT/EN Plt", "PLT", "ATGM", "ENABLING", "PROTECTION", bda_pct=100)
    add_eq("PLT_211_ATEN", "ATGM_KORNET", 4, 4, "Whale Gap Kill Zone Overmatch")
    add_eq("PLT_211_ATEN", "ENG_IMR3M", 1, 1, "BN Mobility / C-Mobility")

    # 212th APC BN
    add_unit("BN_212_APC", "BTG_21_MECH_APC", "212th Mechanized APC Battalion (2nd OoM)", "212th APC BN", "MIBN_AGMR", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=80)
    add_unit("CO_1_212_APC", "BN_212_APC", "1/212 APC Company (OBJ Tigers)", "1/212 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=82)
    add_eq("CO_1_212_APC", "BTR_80A", 14, 17, "Main Battle Zone East")
    add_unit("CO_2_212_APC", "BN_212_APC", "2/212 APC Company (Lateral BP)", "2/212 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=82)
    add_eq("CO_2_212_APC", "BTR_80A", 14, 17, "Lazy-W Mutual Support BP")
    add_unit("CO_3_212_APC", "BN_212_APC", "3/212 APC Company (Subsequent BP)", "3/212 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=78)
    add_eq("CO_3_212_APC", "BTR_80A", 14, 18, "Subsequent Battle Position")
    add_unit("BTY_212_MTR", "BN_212_APC", "212 Mortar Battery (2B11 120mm)", "212 Mortar Bty", "CO", "MORTAR", "ENABLING", "FIRES", bda_pct=100)
    add_eq("BTY_212_MTR", "MTR_2B11", 6, 6, "BN 120mm Suppression")
    add_unit("PLT_212_ATEN", "BN_212_APC", "212 AT / Engr Platoon", "212 AT/EN Plt", "PLT", "ATGM", "ENABLING", "PROTECTION", bda_pct=100)
    add_eq("PLT_212_ATEN", "ATGM_KORNET", 4, 4, "Corridor Flank AT Overwatch")

    # 213th APC BN
    add_unit("BN_213_APC", "BTG_21_MECH_APC", "213th Mechanized APC Battalion (Depth)", "213th APC BN", "MIBN_AGMR", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=76)
    add_unit("CO_1_213_APC", "BN_213_APC", "1/213 APC Company (South Shoulder)", "1/213 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=88)
    add_eq("CO_1_213_APC", "BTR_80A", 15, 17, "South Corridor Blocking BP")
    add_unit("CO_2_213_APC", "BN_213_APC", "2/213 APC Company (Hidden Valley)", "2/213 APC Co", "CO", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=88)
    add_eq("CO_2_213_APC", "BTR_80A", 15, 17, "Hidden Valley Flank Tie-In")
    add_unit("CO_3_213_APC", "BN_213_APC", "3/213 APC Company (Support Zone Reserve)", "3/213 APC Co", "CO", "MECH_APC", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=78)
    add_eq("CO_3_213_APC", "BTR_80A", 14, 18, "Rear Counterattack / Reconstitution")
    add_unit("BTY_213_MTR", "BN_213_APC", "213 Mortar Battery (2B11 120mm)", "213 Mortar Bty", "CO", "MORTAR", "ENABLING", "FIRES", bda_pct=100)
    add_eq("BTY_213_MTR", "MTR_2B11", 6, 6, "BN 120mm Mortar Support")
    add_unit("PLT_213_ATEN", "BN_213_APC", "213 AT / Engr Platoon", "213 AT/EN Plt", "PLT", "ATGM", "ENABLING", "PROTECTION", bda_pct=100)
    add_eq("PLT_213_ATEN", "ATGM_KORNET", 4, 4, "Pass Overwatch ATGM")

    # 214th Tank BN (+)
    add_unit("BN_214_TK", "BTG_21_MECH_APC", "214th Tank Battalion (+2411 TK Co)", "214th Tank BN (+)", "MIBN_AGMR", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=80)
    add_unit("CO_1_214_TK", "BN_214_TK", "1/214 Tank Company (DS 211 BN)", "1/214 TK Co [DS]", "CO", "ARMOR", "ACTION", "MOVEMENT_MANEUVER", command_rel="DS", bda_pct=90)
    add_eq("CO_1_214_TK", "T_90A", 9, 10, "Direct Support 211 APC BN")
    add_unit("CO_2_214_TK", "BN_214_TK", "2/214 Tank Company (DS 212 BN)", "2/214 TK Co [DS]", "CO", "ARMOR", "ACTION", "MOVEMENT_MANEUVER", command_rel="DS", bda_pct=80)
    add_eq("CO_2_214_TK", "T_90A", 8, 10, "Direct Support 212 APC BN")
    add_unit("CO_3_214_TK", "BN_214_TK", "3/214 Tank Company (DS 213 BN)", "3/214 TK Co [DS]", "CO", "ARMOR", "ACTION", "MOVEMENT_MANEUVER", command_rel="DS", bda_pct=73)
    add_eq("CO_3_214_TK", "T_90A", 8, 11, "Direct Support 213 APC BN")
    add_unit("CO_2411_TK_ATT", "BN_214_TK", "2411 Tank Company (+) [Att fm 24 TK]", "2411 TK Co (CAR)", "CO", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", command_rel="ATTACHED", bda_pct=80)
    add_eq("CO_2411_TK_ATT", "T_90A", 8, 10, "BTG Counterattack Reserve (CAR)")

    # 21st Recon Co & CSOPs
    add_unit("CO_21_REC", "BTG_21_MECH_APC", "21st Recon Company & CSOPs (Screen)", "21st Recon Co", "BTG_RECON_CO", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=65)
    add_unit("PLT_21_REC_MAIN", "CO_21_REC", "21st Recon Plt (BRM-3K / BRDM-2)", "21st Recon Plt", "PLT", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=65)
    add_eq("PLT_21_REC_MAIN", "BRM_3K", 2, 3, "GSR / Heavy Recon")
    add_eq("PLT_21_REC_MAIN", "BTR_80A", 7, 11, "Mounted Recon Patrols")
    add_eq("PLT_21_REC_MAIN", "BRDM_2", 4, 6, "Forward Route Screen")
    add_unit("PLT_21_CSOP", "CO_21_REC", "21st CSOP Det (1/2/3 — Peaks/Passes)", "21st CSOP Det", "PLT", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=75)
    add_eq("PLT_21_CSOP", "ATGM_KORNET", 4, 6, "Ridge-line CSOP Overwatch")
    add_eq("PLT_21_CSOP", "UAS_ZALA", 2, 2, "Tactical Recon UAS")

    # 21st FA BN (+)
    add_unit("BN_21_FA", "BTG_21_MECH_APC", "21st SP FA BN (+) [w/ 251 FA & 2511 Prima]", "21st FA BN (+)", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", bda_pct=78)
    add_unit("BTY_1_21_FA", "BN_21_FA", "1/21 SP FA Battery (2S19M1)", "1/21 2S19 Bty", "CO", "ARTILLERY", "ENABLING", "FIRES", bda_pct=67)
    add_eq("BTY_1_21_FA", "SPH_2S19M1", 4, 6, "Central Sector 152mm Fires")
    add_unit("BTY_2_21_FA", "BN_21_FA", "2/21 SP FA Battery (2S19M1)", "2/21 2S19 Bty", "CO", "ARTILLERY", "ENABLING", "FIRES", bda_pct=67)
    add_eq("BTY_2_21_FA", "SPH_2S19M1", 4, 6, "Counter-Battery / EAs")
    add_unit("BTY_3_21_FA", "BN_21_FA", "3/21 SP FA + Grad Battery", "3/21 FA + Grad", "CO", "ARTILLERY", "ENABLING", "FIRES", bda_pct=58)
    add_eq("BTY_3_21_FA", "SPH_2S19M1", 4, 6, "Krasnopol Precision Group")
    add_eq("BTY_3_21_FA", "MRL_BM21", 3, 6, "Area Suppression Volley")
    add_unit("BN_251_FA_ATT", "BN_21_FA", "251st SP FA BN [Att fm 25 FA BDE]", "251 FA BN [Att]", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", command_rel="ATTACHED", bda_pct=89)
    add_eq("BN_251_FA_ATT", "SPH_2S19M1", 16, 18, "Divisional Arty Reinforcement")
    add_unit("BTY_2511_PRIMA", "BN_21_FA", "2511 Prima MRL & Zoopark [Att]", "2511 Prima/Radar", "CO", "MRL", "ENABLING", "FIRES", command_rel="ATTACHED", bda_pct=67)
    add_eq("BTY_2511_PRIMA", "MRL_9A51", 4, 6, "Long-Range 50-Tube Rocket Salvo")
    add_eq("BTY_2511_PRIMA", "CBR_ZOOPARK1", 2, 3, "Counter-Battery Radar")

    # 21st AD BN (+)
    add_unit("BN_21_AD", "BTG_21_MECH_APC", "21st Air Defense BN (+SA-17/22)", "21st AD BN (+)", "MIBN_AGMR", "ADA", "ENABLING", "PROTECTION", bda_pct=62)
    add_unit("BTY_21_SA17", "BN_21_AD", "21D SA-17 Buk Battery", "SA-17 Buk Bty", "CO", "ADA", "ENABLING", "PROTECTION", bda_pct=50)
    add_eq("BTY_21_SA17", "ADA_BUK_SA17", 3, 6, "Medium-Range SAM Umbrella")
    add_unit("BTY_21_SHORAD", "BN_21_AD", "21st SHORAD (Pantsir / 2S6M / SA-18)", "SHORAD / SA-22", "CO", "ADA", "ENABLING", "PROTECTION", bda_pct=55)
    add_eq("BTY_21_SHORAD", "ADA_PANTSIR_S1", 2, 4, "C-UAS & RW SHORAD")
    add_eq("BTY_21_SHORAD", "ADA_2S6M", 4, 6, "SPAAW Point Defense")
    add_eq("BTY_21_SHORAD", "ADA_IGLA_SA18", 12, 24, "Dismounted MANPADS")

    # 21st AT BN (+) (ATR)
    add_unit("BN_21_AT", "BTG_21_MECH_APC", "21st Anti-Tank BN (+) [ATR Handover]", "21st AT BN (ATR)", "MIBN_AGMR", "ATGM", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=56)
    add_unit("CO_21_AT_ORG", "BN_21_AT", "21st AT Company (Organic ATR)", "21st AT Co (ATR)", "CO", "ATGM", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=75)
    add_eq("CO_21_AT_ORG", "BRDM_2", 2, 4, "Mobile AT Carrier")
    add_eq("CO_21_AT_ORG", "ATGM_KORNET", 4, 4, "PL Handover Overmatch")
    add_unit("CO_2DIV_AT_1", "BN_21_AT", "2 DIV AT Co 1 [Att fm 2 MECH DIV]", "2 DIV AT Co [Att]", "CO", "ATGM", "RESERVE", "MOVEMENT_MANEUVER", command_rel="ATTACHED", bda_pct=75)
    add_eq("CO_2DIV_AT_1", "BRDM_2", 2, 4, "MBZ Flank AT Carrier")
    add_eq("CO_2DIV_AT_1", "ATGM_KORNET", 4, 4, "5.5km MBZ Anti-Armor")

    # 21st Engr & 21st EW Det
    add_unit("CO_21_EN", "BTG_21_MECH_APC", "21st Engineer / Mine Warfare Co", "21st Engr Co", "CO", "ENGINEER", "ENABLING", "PROTECTION", bda_pct=100)
    add_eq("CO_21_EN", "ENG_IMR3M", 4, 4, "Mobility / Ditching / Survivability")
    add_eq("CO_21_EN", "ENG_UMZ", 4, 4, "1.5-2km Complex Scatterable Mines")

    add_unit("DET_21_EW", "BTG_21_MECH_APC", "21st EW / UAS Det [Att fm 280 IW]", "21st EW/UAS [Att]", "PLT", "EW_IW", "ENABLING", "INTELLIGENCE", command_rel="ATTACHED", bda_pct=100)
    add_eq("DET_21_EW", "EW_LEER3", 2, 2, "Cellular / GPS / UAS C2 Jammer")
    add_eq("DET_21_EW", "UAS_ORLAN10", 2, 2, "Deep ISR & Fires Spotting")

    # --- 22nd MECH (APC) BTG — WEST (BN-level leaves) ---
    add_unit("BTG_22_MECH_APC", "DIV_2_MECH", "22nd Mechanized (APC) BTG — West Sector", "22nd MECH APC BTG", "BTG", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", force_id="MECH_APC_21", bda_pct=63)
    for bn_id, lbl, curr, auth, bda in [
        ("BN_221_APC", "221st APC BN", 42, 52, 81),
        ("BN_222_APC", "222nd APC BN", 46, 52, 88),
        ("BN_223_APC", "223rd APC BN", 44, 52, 85),
    ]:
        add_unit(bn_id, "BTG_22_MECH_APC", lbl, lbl, "MIBN_AGMR", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=bda)
        add_eq(bn_id, "BTR_80A", curr, auth, "West Axis Maneuver BN")
    add_unit("BN_224_TK", "BTG_22_MECH_APC", "224th Tank Battalion", "224th Tank BN", "MIBN_AGMR", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=90)
    add_eq("BN_224_TK", "T_90A", 28, 31, "DS Companies + CAR")
    add_unit("CO_22_REC", "BTG_22_MECH_APC", "22nd Recon Company", "22nd Recon Co", "BTG_RECON_CO", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=73)
    add_eq("CO_22_REC", "BRDM_2", 6, 8, "West Corridor Screen")
    add_eq("CO_22_REC", "BRM_3K", 2, 3, "GSR Patrol")
    add_unit("BN_22_FA", "BTG_22_MECH_APC", "22nd + 252nd SP FA Group", "22/252 FA BN", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", bda_pct=88)
    add_eq("BN_22_FA", "SPH_2S19M1", 32, 36, "152mm SP Group")
    add_eq("BN_22_FA", "MRL_9A51", 5, 6, "2521 Prima Bty")
    add_unit("BN_22_AD", "BTG_22_MECH_APC", "22nd Air Defense BN", "22nd AD BN", "MIBN_AGMR", "ADA", "ENABLING", "PROTECTION", bda_pct=70)
    add_eq("BN_22_AD", "ADA_2S6M", 4, 6, "SHORAD")
    add_eq("BN_22_AD", "ADA_PANTSIR_S1", 3, 4, "2621 AD Bty")
    add_unit("CO_22_EN", "BTG_22_MECH_APC", "22nd Engineer Company", "22nd Engr Co", "CO", "ENGINEER", "ENABLING", "PROTECTION", bda_pct=75)
    add_eq("CO_22_EN", "ENG_UMZ", 3, 4, "Minefields")
    add_eq("CO_22_EN", "ENG_IMR3M", 3, 4, "Obstacles / Mobility")

    # --- 23rd MECH (APC) BTG — EAST (BN-level leaves) ---
    add_unit("BTG_23_MECH_APC", "DIV_2_MECH", "23rd Mechanized (APC) BTG — East Sector", "23rd MECH APC BTG", "BTG", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", force_id="MECH_APC_21", bda_pct=72)
    for bn_id, lbl, curr, auth, bda in [
        ("BN_231_APC", "231st APC BN", 42, 52, 81),
        ("BN_232_APC", "232nd APC BN", 46, 52, 88),
        ("BN_233_APC", "233rd APC BN", 44, 52, 85),
    ]:
        add_unit(bn_id, "BTG_23_MECH_APC", lbl, lbl, "MIBN_AGMR", "MECH_APC", "ACTION", "MOVEMENT_MANEUVER", bda_pct=bda)
        add_eq(bn_id, "BTR_80A", curr, auth, "East Axis Maneuver BN")
    add_unit("BN_234_TK", "BTG_23_MECH_APC", "234th Tank Battalion", "234th Tank BN", "MIBN_AGMR", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=90)
    add_eq("BN_234_TK", "T_90A", 28, 31, "DS Companies + CAR")
    add_unit("CO_23_REC", "BTG_23_MECH_APC", "23rd Recon Company", "23rd Recon Co", "BTG_RECON_CO", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=73)
    add_eq("CO_23_REC", "BRDM_2", 6, 8, "East Corridor Screen")
    add_eq("CO_23_REC", "BRM_3K", 2, 3, "GSR Patrol")
    add_unit("BN_23_FA", "BTG_23_MECH_APC", "23rd + 253rd SP FA Group", "23/253 FA BN", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", bda_pct=88)
    add_eq("BN_23_FA", "SPH_2S19M1", 32, 36, "152mm SP Group")
    add_eq("BN_23_FA", "MRL_9A51", 5, 6, "2531 Prima Bty")
    add_unit("BN_23_AD", "BTG_23_MECH_APC", "23rd Air Defense BN", "23rd AD BN", "MIBN_AGMR", "ADA", "ENABLING", "PROTECTION", bda_pct=70)
    add_eq("BN_23_AD", "ADA_2S6M", 4, 6, "SHORAD")
    add_eq("BN_23_AD", "ADA_PANTSIR_S1", 3, 4, "2631 AD Bty")
    add_unit("CO_23_EN", "BTG_23_MECH_APC", "23rd Engineer Company", "23rd Engr Co", "CO", "ENGINEER", "ENABLING", "PROTECTION", bda_pct=75)
    add_eq("CO_23_EN", "ENG_UMZ", 3, 4, "Minefields")
    add_eq("CO_23_EN", "ENG_IMR3M", 3, 4, "Obstacles / Mobility")

    # --- 24th TANK BTG — EXPLOITATION RESERVE (FULL BN -> CO BREAKDOWN) ---
    add_unit(
        "BTG_24_TANK",
        "DIV_2_MECH",
        "24th Tank BTG — Division Exploitation Reserve",
        "24th TANK BTG",
        "BTG",
        "ARMOR",
        "RESERVE",
        "MOVEMENT_MANEUVER",
        force_id="TANK_24",
        bda_pct=65,
        source_ref="S2 Binder Mod 4 / ICWG Slide 6",
        notes="Heavy T-90A twin-wedge armor reserve committed on DP 3 exploitation or counterattack.",
    )
    def _ord_suffix(n_str: str) -> str:
        n = int(n_str)
        if 10 <= (n % 100) <= 20:
            return "th"
        return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")

    for bn_num, cos_spec, bda in [
        ("241", [("1/241 TK Co", 7, 10), ("2/241 TK Co", 7, 10), ("3/241 TK Co", 7, 11)], 68),
        ("242", [("1/242 TK Co", 8, 10), ("2/242 TK Co", 8, 10), ("3/242 TK Co", 7, 11)], 74),
        ("243", [("1/243 TK Co", 6, 10), ("2/243 TK Co", 7, 10), ("3/243 TK Co", 6, 11)], 61),
    ]:
        bn_id = f"BN_{bn_num}_TK"
        sfx = _ord_suffix(bn_num)
        add_unit(bn_id, "BTG_24_TANK", f"{bn_num}{sfx} Tank Battalion", f"{bn_num}{sfx} Tank BN", "MIBN_AGMR", "ARMOR", "ACTION", "MOVEMENT_MANEUVER", bda_pct=bda)
        for idx, (clbl, cur, auth) in enumerate(cos_spec, 1):
            cid = f"CO_{idx}_{bn_num}_TK"
            add_unit(cid, bn_id, clbl, clbl, "CO", "ARMOR", "ACTION", "MOVEMENT_MANEUVER", bda_pct=round(100 * cur / auth))
            add_eq(cid, "T_90A", cur, auth, "Heavy Wedge Armor")
    add_unit("BN_24_MECH", "BTG_24_TANK", "24th Mechanized Escort BN", "24th Mech BN", "MIBN_AGMR", "MECH_APC", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=76)
    add_eq("BN_24_MECH", "BTR_80A", 34, 46, "Tank-Accompanying Infantry")
    add_eq("BN_24_MECH", "BMP_2", 10, 12, "Escort IFVs")
    add_unit("CO_24_REC", "BTG_24_TANK", "24th Tank Recon Company", "24th Recon Co", "BTG_RECON_CO", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=67)
    add_eq("CO_24_REC", "BRM_3K", 2, 2, "Heavy Armor Recon")
    add_eq("CO_24_REC", "BRDM_2", 2, 4, "Route Recon")
    add_unit("BN_24_FA", "BTG_24_TANK", "24th SP Artillery BN", "24th FA BN", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", bda_pct=67)
    add_eq("BN_24_FA", "SPH_2S19M1", 12, 18, "Mobile Armor Fires")
    add_eq("BN_24_FA", "MRL_BM21", 4, 6, "Assault Prep Rockets")
    add_eq("BN_24_FA", "CBR_ZOOPARK1", 0, 1, "Destroyed in v3 Slide 6 BDA")
    add_unit("BN_24_AD", "BTG_24_TANK", "24th Air Defense BN", "24th AD BN", "MIBN_AGMR", "ADA", "ENABLING", "PROTECTION", bda_pct=58)
    add_eq("BN_24_AD", "ADA_2S6M", 4, 6, "Escort SPAAW")
    add_eq("BN_24_AD", "ADA_TOR_SA15", 3, 6, "Mobile SAM")
    add_unit("CO_24_EN_EW", "BTG_24_TANK", "24th Breaching Engr & EW Co", "24th Engr/EW", "CO", "ENGINEER", "ENABLING", "PROTECTION", bda_pct=86)
    add_eq("CO_24_EN_EW", "ENG_IMR3M", 2, 2, "Breach Lane Clearing")
    add_eq("CO_24_EN_EW", "ENG_UMZ", 2, 3, "Flank Scatterable Mines")
    add_eq("CO_24_EN_EW", "EW_BORISOGLEBSK2", 2, 2, "Mobile Tactical EW")

    # --- 2nd MECH DIV Enablers (MOD 5) ---
    add_unit("BDE_25_FA", "DIV_2_MECH", "25th FA Brigade (DIVARTY GS)", "25th FA BDE", "BDE", "ARTILLERY", "ENABLING", "FIRES", bda_pct=72)
    add_eq("BDE_25_FA", "SPH_2S19M1", 12, 18, "GS 152mm Battalion")
    add_eq("BDE_25_FA", "MRL_BM21", 3, 6, "Div MRL")
    add_eq("BDE_25_FA", "CBR_ZOOPARK1", 1, 1, "HPT Priority 2 Counter-Battery Radar")

    add_unit("BN_26_AD", "DIV_2_MECH", "26th Air Defense BN (Div IADS)", "26th AD BN", "MIBN_AGMR", "ADA", "ENABLING", "PROTECTION", bda_pct=35)
    add_eq("BN_26_AD", "ADA_PANTSIR_S1", 2, 5, "Div Point SHORAD")
    add_eq("BN_26_AD", "ADA_BUK_SA17", 2, 4, "Area SAM Umbrella")
    add_eq("BN_26_AD", "ADA_IGLA_SA18", 6, 12, "MANPADS Teams")

    add_unit("BN_2_REC", "DIV_2_MECH", "2nd Recon BN (DTG Deep Recon)", "2nd REC BN (DTG)", "DTG_RECON", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=72)
    add_eq("BN_2_REC", "BRM_3K", 6, 8, "DTG Heavy Recon Patrols (10km fwd of BTG)")
    add_eq("BN_2_REC", "BMP_3M", 8, 9, "DTG Recon Security")
    add_eq("BN_2_REC", "BTR_80A", 11, 15, "Deep LRP Insertion")
    add_eq("BN_2_REC", "UAS_ORLAN10", 6, 8, "Div Deep ISR UAS")
    add_eq("BN_2_REC", "UAS_ZALA", 3, 4, "Target Cueing UAS")

    add_unit("BN_280_IW", "DIV_2_MECH", "280th IW / Electronic Warfare BN", "280th IW/EW BN", "MIBN_AGMR", "EW_IW", "ENABLING", "INTELLIGENCE", bda_pct=90)
    add_eq("BN_280_IW", "EW_ZHITEL", 3, 3, "SATCOM / GPS Jamming (100%)")
    add_eq("BN_280_IW", "EW_BORISOGLEBSK2", 3, 3, "VHF/HF DF & Jamming")
    add_eq("BN_280_IW", "EW_LEER3", 2, 3, "Cellular / sUAS C2 Attack")

    add_unit("BN_2_EN", "DIV_2_MECH", "2nd Engineer / Mine Warfare BN", "2nd EN/MW BN", "MIBN_AGMR", "ENGINEER", "ENABLING", "PROTECTION", bda_pct=50)
    add_eq("BN_2_EN", "ENG_IMR3M", 3, 6, "Fortification & Clearing")
    add_eq("BN_2_EN", "ENG_UMZ", 3, 6, "Divisional Dynamic Obstacles")

    # =========================================================================
    # CHILD 2: 1st MTZD DIV (RESERVE — CENTRAL RELIEF SEQUEL)
    # =========================================================================
    add_unit(
        "DIV_1_MTZD",
        "OSC_SOUTH",
        "1st Motorized Infantry Division (OSC Reserve / Relief)",
        "1st MTZD DIV (Res)",
        "DTG",
        "MOTORIZED",
        "RESERVE",
        "MOVEMENT_MANEUVER",
        bda_pct=70,
        source_ref="AnB1D1 Slide 8 / S2 Binder Mod 6 & 6B",
        notes="Operational relief force committed D+3/D+4 along Center Corridor (absorbs 21/22/23 MECH remnants).",
    )
    add_unit("BTG_11_MTZD", "DIV_1_MTZD", "11th Motorized BTG (West/Center)", "11th MTZD BTG", "BTG", "MOTORIZED", "ACTION", "MOVEMENT_MANEUVER", force_id="MTZD_12", bda_pct=66)
    add_eq("BTG_11_MTZD", "BTR_82", 36, 52, "Motorized Carriers")
    add_eq("BTG_11_MTZD", "HOW_2A65", 12, 18, "Towed 152mm Group")

    # 12th MTZD BTG — FULL BN -> CO BREAKDOWN
    add_unit("BTG_12_MTZD", "DIV_1_MTZD", "12th Motorized (APC) BTG — Center Sequel", "12th MTZD BTG", "BTG", "MOTORIZED", "ACTION", "MOVEMENT_MANEUVER", force_id="MTZD_12", bda_pct=66)
    for bn_num, ord_sfx in (("121", "st"), ("122", "nd"), ("123", "rd")):
        bn_id = f"BN_{bn_num}_MTZD"
        add_unit(bn_id, "BTG_12_MTZD", f"{bn_num}{ord_sfx} Motorized Battalion", f"{bn_num}{ord_sfx} MTZD BN", "MIBN_AGMR", "MOTORIZED", "ACTION", "MOVEMENT_MANEUVER", bda_pct=69)
        for c_idx, auth in [(1, 17), (2, 17), (3, 18)]:
            cid = f"CO_{c_idx}_{bn_num}_MTZD"
            add_unit(cid, bn_id, f"{c_idx}/{bn_num} MTZD Company", f"{c_idx}/{bn_num} MTZD Co", "CO", "MOTORIZED", "ACTION", "MOVEMENT_MANEUVER", bda_pct=69)
            add_eq(cid, "BTR_82", 12, auth, "Sequel Motorized Infantry")
        if bn_num in ("121", "122"):
            mid = f"BTY_{bn_num}_MTR"
            add_unit(mid, bn_id, f"{bn_num} Nona-K Mortar Bty", f"{bn_num} Mortar Bty", "CO", "MORTAR", "ENABLING", "FIRES", bda_pct=100)
            add_eq(mid, "MTR_2B16", 6, 6, "120mm Nona-K Support")
        if bn_num == "121":
            aid = "PLT_121_ATEN"
            add_unit(aid, bn_id, "121 AT / Engr Plt", "121 AT/EN Plt", "PLT", "ATGM", "ENABLING", "PROTECTION", bda_pct=100)
            add_eq(aid, "ATGM_KORNET", 4, 4, "Pass Tie-In ATGM")

    add_unit("BN_124_TK", "BTG_12_MTZD", "124th Tank BN (+1411 TK Co)", "124th Tank BN", "MIBN_AGMR", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=73)
    add_unit("CO_124_TK_MAIN", "BN_124_TK", "124th Tank BN Organic Cos", "124th TK Cos", "CO", "ARMOR", "ACTION", "MOVEMENT_MANEUVER", bda_pct=65)
    add_eq("CO_124_TK_MAIN", "T_72B3", 20, 31, "Direct Support 121-123 BNs")
    add_unit("CO_1411_TK_ATT", "BN_124_TK", "1411th Tank Co [Att fm 14 TK]", "1411 TK Co [Att]", "CO", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", command_rel="ATTACHED", bda_pct=100)
    add_eq("CO_1411_TK_ATT", "T_90A", 10, 10, "1 MTZD Reserve CAR")

    add_unit("CO_12_REC", "BTG_12_MTZD", "12th Recon Company (Crag/Pass)", "12th Recon Co", "BTG_RECON_CO", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=86)
    add_eq("CO_12_REC", "BRM_3K", 3, 3, "Granite/Drinkwater Recon")
    add_eq("CO_12_REC", "ATGM_KORNET", 6, 8, "High-Slope Overmatch")
    add_eq("CO_12_REC", "UAS_ORLAN10", 3, 3, "Crag/Ridge Cueing")

    add_unit("BN_125_FA", "BTG_12_MTZD", "125th Towed Artillery BN", "125th FA BN", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", bda_pct=67)
    add_eq("BN_125_FA", "HOW_2A65", 12, 18, "Towed 152mm (210s Limber)")
    add_eq("BN_125_FA", "MRL_BM21", 4, 6, "Rocket Support")

    add_unit("BN_12_AD", "BTG_12_MTZD", "12th Air Defense BN", "12th AD BN", "MIBN_AGMR", "ADA", "ENABLING", "PROTECTION", bda_pct=63)
    add_eq("BN_12_AD", "ADA_IGLA_SA18", 8, 12, "Crag MANPADS")
    add_eq("BN_12_AD", "ADA_2S6M", 2, 4, "SHORAD")

    add_unit("BTG_13_MTZD", "DIV_1_MTZD", "13th Motorized BTG (East Sequel)", "13th MTZD BTG", "BTG", "MOTORIZED", "ACTION", "MOVEMENT_MANEUVER", force_id="MTZD_12", bda_pct=66)
    add_eq("BTG_13_MTZD", "BTR_82", 36, 52, "Motorized Carriers")
    add_eq("BTG_13_MTZD", "HOW_2A65", 12, 18, "Towed 152mm Group")

    add_unit("BN_14_TK", "DIV_1_MTZD", "14th Tank BN (1 MTZD Armor Reserve)", "14th Tank BN", "MIBN_AGMR", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=71)
    add_eq("BN_14_TK", "T_90A", 22, 31, "Division Exploitation Reserve")
    add_unit("BDE_15_FA", "DIV_1_MTZD", "15th FA Brigade (1 MTZD DIVARTY)", "15th FA BDE", "BDE", "ARTILLERY", "ENABLING", "FIRES", bda_pct=67)
    add_eq("BDE_15_FA", "HOW_2A65", 24, 36, "Towed 152mm BNs")
    add_eq("BDE_15_FA", "MRL_BM21", 8, 12, "Div MRL")
    add_unit("BN_1_REC", "DIV_1_MTZD", "1st Recon BN (1 MTZD DTG Recon)", "1st REC BN (DTG)", "DTG_RECON", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=71)
    add_eq("BN_1_REC", "BRM_3K", 6, 8, "DTG Recon")
    add_eq("BN_1_REC", "UAS_ORLAN10", 4, 6, "DTG ISR")

    # =========================================================================
    # CHILD 3: 3rd MECH DIV (IFV) -> 111th MECH IFV BTG (NTC STANDARD BASELINE)
    # =========================================================================
    add_unit(
        "DIV_3_MECH_IFV",
        "OSC_SOUTH",
        "3rd Mechanized Division (IFV) — NTC Tracked Baseline",
        "3 MECH DIV (IFV)",
        "DTG",
        "MECH_IFV",
        "ACTION",
        "MOVEMENT_MANEUVER",
        bda_pct=85,
        source_ref="AnB1D1 Slide 4 / Ghost NTC Book p187",
        notes="Tracked BMP-3M + T-90M IFV Division baseline used for CALL/Ghost Book standard templates.",
    )
    add_unit("BN_3_REC", "DIV_3_MECH_IFV", "3rd Recon BN (3 MECH DTG Recon)", "3rd REC BN (DTG)", "DTG_RECON", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=100)
    add_eq("BN_3_REC", "BRM_3K", 8, 8, "10km Forward of BTG Recon")
    add_eq("BN_3_REC", "BMP_3M", 6, 6, "DTG Recon Extraction")
    add_eq("BN_3_REC", "UAS_ORLAN10", 6, 6, "Deep ISR")

    add_unit("BTG_111_MECH_IFV", "DIV_3_MECH_IFV", "111th MECH (IFV) BTG — NTC Standard Baseline", "111th MECH IFV BTG", "BTG", "MECH_IFV", "ACTION", "MOVEMENT_MANEUVER", force_id="MECH_IFV_111", bda_pct=100)
    for c_idx, role_desc in [
        (1, "North/Forward MRC"),
        (2, "Center/Main MRC"),
        (3, "South/Depth MRC"),
    ]:
        cid = f"CO_{c_idx}_111_MRC"
        add_unit(cid, "BTG_111_MECH_IFV", f"{c_idx}/111 Motorized Rifle Co (IFV)", f"{c_idx}/111 MRC (IFV)", "CO", "MECH_IFV", "ACTION", "MOVEMENT_MANEUVER", bda_pct=100)
        add_eq(cid, "BMP_3M", 10, 10, role_desc)
    add_unit("CO_111_TK_CAR", "BTG_111_MECH_IFV", "111th Tank Co (CAR / Reserve)", "111 TK Co (CAR)", "CO", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=100)
    add_eq("CO_111_TK_CAR", "T_90M", 10, 10, "Counterattack Reserve")
    add_unit("CO_111_REC", "BTG_111_MECH_IFV", "111th Recon Co (CSOP / Screen)", "111th Recon Co", "BTG_RECON_CO", "RECON", "ENABLING", "INTELLIGENCE", bda_pct=100)
    add_eq("CO_111_REC", "BRM_3K", 6, 6, "5km Forward of Obstacle Belt")
    add_eq("CO_111_REC", "UAS_ZALA", 2, 2, "Recce UAS")
    add_unit("PLT_111_ATGM", "BTG_111_MECH_IFV", "111th ATGM Platoon (ATR)", "111th ATGM Plt", "PLT", "ATGM", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=100)
    add_eq("PLT_111_ATGM", "ATGM_KORNET", 6, 6, "5.5km Anti-Armor Overwatch")
    add_unit("BTY_111_MTR", "BTG_111_MECH_IFV", "111th Mortar Battery (2B11 120mm)", "111th Mortar Bty", "CO", "MORTAR", "ENABLING", "FIRES", bda_pct=100)
    add_eq("BTY_111_MTR", "MTR_2B11", 6, 6, "Disruption / Battle Zone Smoke & HE")
    add_unit("BN_111_FA", "BTG_111_MECH_IFV", "111th SP Artillery BN (+MRL / Radar)", "111th FA BN (+)", "MIBN_AGMR", "ARTILLERY", "ENABLING", "FIRES", bda_pct=100)
    add_eq("BN_111_FA", "SPH_2S19M1", 12, 12, "Support Zone 152mm Group")
    add_eq("BN_111_FA", "MRL_BM21", 6, 6, "Volley Rocket Battery")
    add_eq("BN_111_FA", "CBR_ZOOPARK1", 1, 1, "Counter-Battery Radar")
    add_unit("BTY_111_ADA", "BTG_111_MECH_IFV", "111th Air Defense Battery", "111th AD Bty", "CO", "ADA", "ENABLING", "PROTECTION", bda_pct=100)
    add_eq("BTY_111_ADA", "ADA_TOR_SA15", 4, 4, "Tracked SHORAD Umbrella")
    add_eq("BTY_111_ADA", "ADA_IGLA_SA18", 6, 6, "Point MANPADS")
    add_unit("DET_111_EW", "BTG_111_MECH_IFV", "111th EW / UAS Detachment", "111th EW/UAS", "PLT", "EW_IW", "ENABLING", "INTELLIGENCE", bda_pct=100)
    add_eq("DET_111_EW", "EW_ZHITEL", 2, 2, "Terrain-Masked C2/GPS Jamming")
    add_eq("DET_111_EW", "UAS_ORLAN10", 2, 2, "Artillery Spotting UAS")
    add_unit("PLT_111_ENG", "BTG_111_MECH_IFV", "111th Engineer / Obstacle Platoon", "111th Engr Plt", "PLT", "ENGINEER", "ENABLING", "PROTECTION", bda_pct=100)
    add_eq("PLT_111_ENG", "ENG_UMZ", 2, 2, "1.5-2km Complex Obstacle Belt")
    add_eq("PLT_111_ENG", "ENG_IMR3M", 2, 2, "Survivability Dug-In BPs")

    # =========================================================================
    # CHILD 4: OSC-S OPERATIONAL FIRES & ARMOR RESERVE
    # =========================================================================
    add_unit("BDE_220_SP_FA", "OSC_SOUTH", "220th SP Field Artillery BDE (OSC-S)", "220th SP FA BDE", "BDE", "ARTILLERY", "ENABLING", "FIRES", bda_pct=100, source_ref="AnB1D1 Slide 12")
    add_eq("BDE_220_SP_FA", "SPH_2S19M1", 54, 54, "3x SP 152mm Battalions")
    add_eq("BDE_220_SP_FA", "CBR_ZOOPARK1", 2, 2, "Operational Counter-Battery")

    add_unit("BDE_230_MRL", "OSC_SOUTH", "230th MRL Brigade (OSC-S Deep Fires)", "230th MRL BDE", "BDE", "MRL", "ENABLING", "FIRES", bda_pct=100, source_ref="S2 Binder Mod 5")
    add_eq("BDE_230_MRL", "MRL_9A51", 18, 18, "Deep Area Rocket Salvos")

    add_unit("BDE_210_TK", "OSC_SOUTH", "210th Separate Tank BDE (Axis 1/2)", "210th Tank BDE", "BDE", "ARMOR", "RESERVE", "MOVEMENT_MANEUVER", bda_pct=67, source_ref="AnB1D1 Slide 11")
    add_eq("BDE_210_TK", "T_90A", 62, 93, "Operational Armor Strike")
    add_eq("BDE_210_TK", "BMP_3M", 20, 30, "Attached Motorized Rifle BN")

    # =========================================================================
    # ROOT 2 (BLUE): 81st MBCT (ISV — FIRST MOBILE BCT AT NTC)
    # Exact parity with BLUE_81_MBCT_ISV: 210 ISV, 120 Dismount, 48 Javelin, 12 M120, 18 M777A2, 24 Ghost-X (+6 TOW)
    # =========================================================================
    add_unit(
        "BDE_81_MBCT",
        None,
        "81st Mobile Brigade Combat Team (ISV — NTC Main Effort)",
        "81st MBCT (ISV)",
        "BLUE_MBCT_BDE",
        "INFANTRY_ISV",
        "C2",
        "COMMAND_CONTROL",
        faction="BLUE",
        force_id="BLUE_81_MBCT_ISV",
        bda_pct=100,
        source_ref="81st MBCT MTOE / S2 Binder Tab 4A",
        notes="3x ISV Infantry BNs, MFRC (1-82 CAV), 2-146 FA (155mm), 898 BEB, 181 BSB.",
    )
    for bn_id, bn_name, bn_short, axis_note in [
        ("BN_1_161_IN", "1-161 Infantry Battalion (ISV — West/North)", "1-161 IN (ISV)", "West / Granite Corridor"),
        ("BN_1_204_IN", "1-204 Infantry Battalion (ISV — Center ME)", "1-204 IN (ISV)", "Center Main Effort / Whale Hook"),
        ("BN_3_161_IN", "3-161 Infantry Battalion (ISV — East/South)", "3-161 IN (ISV)", "South / Alvord & Ties"),
    ]:
        add_unit(
            bn_id, "BDE_81_MBCT", bn_name, bn_short, "BLUE_MBCT_BN", "INFANTRY_ISV",
            "ACTION", "MOVEMENT_MANEUVER", faction="BLUE", source_ref="81st MBCT MTOE", notes=axis_note,
        )
        for c_ltr in ("A", "B", "C"):
            cid = f"CO_{c_ltr}_{bn_id[3:]}"
            add_unit(
                cid, bn_id, f"{c_ltr}/{bn_short.split(' ')[0]} Rifle Co (ISV)", f"{c_ltr}/{bn_short.split(' ')[0]} Co",
                "BLUE_MBCT_CO", "INFANTRY_ISV", "ACTION", "MOVEMENT_MANEUVER", faction="BLUE", source_ref="81st MBCT MTOE",
            )
            add_eq(cid, "M1301_ISV", 16, 16, "Mounted ISV Rifle Co (2.5km DML)")
            add_eq(cid, "MBCT_DISMOUNT_INF", 12, 12, "9-Pax Dismounted Rifle/Javelin Squads")
            add_eq(cid, "ATGM_JAVELIN", 4, 4, "Company Anti-Armor CLUs")
            add_eq(cid, "BLUE_UAS_GHOSTX", 2, 2, "Co Organic sUAS ISR")
        wid = f"CO_WPN_{bn_id[3:]}"
        add_unit(
            wid, bn_id, f"WPN/{bn_short.split(' ')[0]} Weapons Co (Mortar/AT)", f"WPN/{bn_short.split(' ')[0]} Co",
            "BLUE_MBCT_CO", "ATGM", "ENABLING", "FIRES", faction="BLUE", source_ref="81st MBCT MTOE",
        )
        add_eq(wid, "M1301_ISV", 6, 6, "Weapons Co Mobility")
        add_eq(wid, "ATGM_JAVELIN", 4, 4, "Long-Range Javelin Overwatch")
        add_eq(wid, "MTR_M120", 4, 4, "BN 120mm Organic Indirect")

    # 81st MFRC / 1-82 CAV Reconnaissance Co
    add_unit("CO_81_MFRC", "BDE_81_MBCT", "81st Multi-Functional Recon Co (MFRC / 1-82 CAV)", "81st MFRC", "BLUE_MBCT_CO", "CAV_RECON", "ENABLING", "INTELLIGENCE", faction="BLUE", source_ref="81st MBCT MTOE / Tab 4A")
    add_unit("PLT_1_MFRC_SCT", "CO_81_MFRC", "MFRC Forward Scout / TOW Platoon", "MFRC Scout/TOW", "BLUE_MBCT_PLT", "CAV_RECON", "ENABLING", "INTELLIGENCE", faction="BLUE", source_ref="81st MBCT MTOE")
    add_eq("PLT_1_MFRC_SCT", "M1301_ISV", 12, 12, "High-Speed Forward Screen")
    add_eq("PLT_1_MFRC_SCT", "MBCT_DISMOUNT_INF", 6, 6, "Saddle / Ridge Stay-Behind OPs")
    add_eq("PLT_1_MFRC_SCT", "ATGM_TOW", 6, 6, "Mounted Screen Anti-Armor")
    add_unit("PLT_2_MFRC_UAS", "CO_81_MFRC", "MFRC sUAS / Sensor Platoon", "MFRC sUAS Plt", "BLUE_MBCT_PLT", "UAS", "ENABLING", "INTELLIGENCE", faction="BLUE", source_ref="81st MBCT MTOE")
    add_eq("PLT_2_MFRC_UAS", "M1301_ISV", 12, 12, "Mobile C2 / Launchers")
    add_eq("PLT_2_MFRC_UAS", "MBCT_DISMOUNT_INF", 6, 6, "Foot Sensor Teams")
    add_eq("PLT_2_MFRC_UAS", "BLUE_UAS_GHOSTX", 6, 6, "Brigade Deep sUAS Reconnaissance")

    # 2-146 Field Artillery BN (DS 155mm M777A2)
    add_unit("BN_2_146_FA", "BDE_81_MBCT", "2-146 Field Artillery Battalion (DS M777A2 155mm)", "2-146 FA BN", "BLUE_MBCT_BN", "ARTILLERY", "ENABLING", "FIRES", faction="BLUE", source_ref="81st MBCT MTOE / Tab 4A")
    for bty in ("A", "B", "C"):
        bid = f"BTY_{bty}_2_146"
        add_unit(bid, "BN_2_146_FA", f"{bty}/2-146 M777A2 Battery (6 Guns)", f"{bty}/2-146 155mm", "BLUE_MBCT_CO", "ARTILLERY", "ENABLING", "FIRES", faction="BLUE", source_ref="81st MBCT MTOE")
        add_eq(bid, "HOW_M777A2", 6, 6, "DS 155mm (30km / 180s Dwell)")

    # 898th BEB & 181st BSB
    add_unit("BN_898_BEB", "BDE_81_MBCT", "898th Brigade Engineer BN (MI / Sapper / EW)", "898th BEB", "BLUE_MBCT_BN", "ENGINEER", "ENABLING", "PROTECTION", faction="BLUE", source_ref="81st MBCT MTOE")
    add_eq("BN_898_BEB", "M1301_ISV", 12, 12, "Combat Engineers / BICO / Signal")
    add_unit("BN_181_BSB", "BDE_81_MBCT", "181st Brigade Support Battalion (Sustainment)", "181st BSB", "BLUE_MBCT_BN", "CSS", "ENABLING", "SUSTAINMENT", faction="BLUE", source_ref="81st MBCT MTOE")
    add_eq("BN_181_BSB", "M1301_ISV", 12, 12, "Mobile Resupply / MEDEVAC ISVs")

    # Guard against any accidental non-leaf equipment rows before DB insert
    parent_ids = {u[1] for u in units if u[1] is not None}
    bad_leaves = [e[0] for e in equip if e[0] in parent_ids]
    if bad_leaves:
        raise ValueError(f"Zero-double-counting invariant violated on non-leaf unit(s): {sorted(set(bad_leaves))}")

    conn.executemany(
        """INSERT INTO orbat_units (
            unit_id, parent_unit_id, designation, short_label, faction, echelon_id, force_id,
            branch_type, functional_default, wff, command_rel, authorized_pct, current_bda_pct,
            sort_order, source_ref, notes
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        units,
    )
    conn.executemany(
        """INSERT INTO orbat_unit_equipment (
            unit_id, vehicle_id, qty_authorized, qty_current, role_note
        ) VALUES (?,?,?,?,?)""",
        equip,
    )
    return {
        "orbat_units": len(units),
        "orbat_unit_equipment": len(equip),
    }
