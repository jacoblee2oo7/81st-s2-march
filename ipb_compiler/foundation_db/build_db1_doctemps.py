"""DB 1 Builder: Unclipped Doctrinal Templates, Echelon Norms, Battlefield Spacing & Contact Layers."""

from __future__ import annotations

import sqlite3


def populate_db1(conn: sqlite3.Connection) -> dict[str, int]:
    """Populate all DB 1 doctrinal geometry and spacing tables."""

    echelons = [
        # (echelon_id, label, faction, def_w_min, def_w_max, def_d_min, def_d_max, off_w_min, off_w_max, off_d_min, off_d_max, bp_min_m, bp_max_m, ref, notes)
        ("PLT", "OPFOR Tactical Platoon", "OPFOR", 0.3, 0.4, 0.2, 0.3, 0.2, 0.3, 0.3, 0.4, 150.0, 250.0, "VOL_6 p31 / TC 7-100.2", "3-4 vehicles; keyholed ridge/wadi intervals"),
        ("CO", "OPFOR Maneuver Company / Battery", "OPFOR", 1.0, 1.5, 0.8, 1.0, 0.5, 1.0, 1.0, 1.5, 200.0, 500.0, "VOL_6 p31 / Ghost p187", "Individual BPs spaced 200-500m in Lazy-W or wedge"),
        ("MIBN_AGMR", "OPFOR Battalion / AGMR", "OPFOR", 3.0, 5.0, 2.5, 4.0, 1.5, 2.5, 4.0, 6.0, 1500.0, 3000.0, "VOL_6 p31 / Ghost p187", "BNs staggered 1.5-3km apart across Battle Zone"),
        ("BTG_RECON_CO", "BTG Reconnaissance Company", "OPFOR", 4.0, 8.0, 5.5, 6.5, 4.0, 8.0, 5.5, 6.5, 1000.0, 2000.0, "Ghost NTC Book p178 (2.23)", "6km internal depth: LP/OP -> 1km -> BRDM-2D -> 2km -> BMP-2D -> 3km -> YW381D/TUAS"),
        ("DTG_RECON", "DTG Recon & SPF Detachment", "OPFOR", 6.0, 15.0, 3.8, 4.5, 6.0, 15.0, 3.8, 4.5, 1000.0, 2000.0, "Ghost NTC Book p177 (2.22)", "4km internal depth: LRS -> 1km -> LP/OP -> 1km -> BRDM-2D -> 2km -> BMP-2D; non-linear"),
        ("BTG", "OPFOR Battalion Tactical Group (BTG)", "OPFOR", 10.0, 15.0, 25.0, 30.0, 4.0, 6.0, 20.0, 25.0, 3000.0, 5000.0, "Ghost NTC Book p187 / VOL_6 p31", "Unclipped full BTG battlespace from DTG Recon front (-17km) to Support Zone rear (+10km)"),
        ("DTG", "OPFOR Division Tactical Group (DTG)", "OPFOR", 25.0, 40.0, 40.0, 60.0, 12.0, 18.0, 35.0, 55.0, 5000.0, 10000.0, "TC 7-100.2 Ch.2", "Higher-HQ fires, SA-17/NEBO, DTG Recon, 2nd Echelon (12-18km behind 1st)"),
        ("BDE", "OPFOR Separate Brigade / DIVARTY", "OPFOR", 15.0, 25.0, 20.0, 35.0, 8.0, 14.0, 18.0, 30.0, 4000.0, 8000.0, "AnB1D1 EOoB 26-01 / TC 7-100.2", "Separate Tank/FA/MRL Brigade or DIVARTY headquarters"),
        ("OSC", "Operational Strategic Command (OSC-South)", "OPFOR", 80.0, 120.0, 100.0, 160.0, 40.0, 70.0, 80.0, 140.0, 15000.0, 30000.0, "AnB1D1 EOoB 26-01 / TC 7-100.2", "Theater-operational HQ controlling multi-division axes, deep MRL/SSM, and 1 MTZD Reserve"),
        ("BLUE_MBCT_BN", "Blue 81st MBCT Infantry BN (ISV)", "BLUE", 3.0, 5.0, 3.0, 5.0, 2.0, 4.5, 4.0, 8.0, 400.0, 900.0, "ATP 3-21.20 / 81st MBCT SOP", "High-speed ISV dash + 2.5km dismount standoff for Rifle Cos & Javelin"),
        ("BLUE_MBCT_CO", "Blue 81st MBCT Rifle / Recon / FA Co", "BLUE", 1.2, 2.0, 1.0, 1.8, 0.8, 1.5, 1.5, 2.5, 250.0, 600.0, "ATP 3-21.10 / 81st MBCT SOP", "16x M1301 ISV Rifle Co, MFRC Plt/Trp, or 6-gun M777A2 Bty"),
        ("BLUE_MBCT_PLT", "Blue 81st MBCT Rifle / Recon / Javelin Plt", "BLUE", 0.4, 0.7, 0.3, 0.5, 0.3, 0.6, 0.4, 0.8, 150.0, 300.0, "ATP 3-21.8 / 81st MBCT SOP", "4x M1301 ISV + 3x 9-pax Rifle Squads + Javelin teams"),
        ("BLUE_MBCT_BDE", "Blue 81st MBCT Brigade (3x ISV BN + MFRC)", "BLUE", 10.0, 15.0, 12.0, 18.0, 8.0, 14.0, 18.0, 28.0, 2000.0, 5000.0, "81st MBCT SOP / CALL MBCT", "First Mobile BCT at NTC; exploits >18 deg foot saddles & wadis around valley EAs"),
    ]
    conn.executemany(
        """INSERT INTO echelon_geometry_norms (
            echelon_id, label, faction, def_frontage_min_km, def_frontage_max_km,
            def_depth_min_km, def_depth_max_km, off_frontage_min_km, off_frontage_max_km,
            off_depth_min_km, off_depth_max_km, internal_bp_spacing_min_m, internal_bp_spacing_max_m,
            source_ref, notes
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        echelons,
    )

    templates = [
        # (id, name, cat, subtype, ech, td_min, td_max, tf_min, tf_max, bn_obs_min, bn_obs_max, btg_rec_min, btg_rec_max, dtg_rec_min, dtg_rec_max, bz_sz_min, bz_sz_max, h_ds, h_fs, ref, summary)
        (
            "BTG_AREA_DEFENSE",
            "BTG Area Defense (Disruption / Battle / Support Zones)",
            "DEFENSE",
            "AREA_DEFENSE",
            "BTG",
            25.0, 30.0, 10.0, 15.0,
            1.5, 2.0, 5.0, 5.0, 10.0, 10.0, 3.0, 5.0,
            0.75, 0.90,
            "Ghost NTC Book p187 (2.32) & p188 (2.33); TC 7-100.2 Ch.4",
            "DTG Recon sits 10km ahead of BTG Recon, which screens 5km forward of the 1.5-2km complex obstacle belt; 1st-echelon BNs stagger 1.5-3km in Battle Zone with Support Zone 3-5km in rear.",
        ),
        (
            "BTG_MANEUVER_DEFENSE",
            "BTG Maneuver Defense (Sequential Defile Delay & Spoiling CATK)",
            "DEFENSE",
            "MANEUVER_DEFENSE",
            "BTG",
            25.0, 31.0, 10.0, 15.0,
            1.5, 2.5, 5.0, 7.0, 10.0, 10.0, 5.0, 7.0,
            0.80, 0.90,
            "Ghost NTC Book p189 (2.34); TC 7-100.2 Ch.4 (4-65 to 4-89)",
            "Trades Disruption/Forward terrain across 5-7km bounds (Disruption -> Contact -> Shielding -> Reserve Forces) into Support Zone (5-7km) while fires cue sequential disengagement.",
        ),
        (
            "SEC_ZONE_COUNTER_RECON",
            "Security Zone & Counter-Reconnaissance (Day 1-2 Screen/Guard)",
            "SECURITY",
            "SECURITY_ZONE",
            "BTG",
            16.0, 22.0, 11.0, 16.0,
            0.8, 1.5, 3.0, 5.0, 8.0, 12.0, 3.2, 5.0,
            0.78, 0.88,
            "TC 7-100.2 Ch.5 & CALL NTC Day 1-2 Counter-Recon",
            "Screen (S) forward of PL Contact cues Guard (G) across 3-5km Security Zone; standalone ATGM Reserve (ATR) stays strictly locked behind PL Handover (+3.2-5km behind Guard) as MBZ overwatch.",
        ),
        (
            "BTG_INTEGRATED_ATTACK",
            "BTG Integrated Attack (DTG/BTG Recon -> Fixing -> Assault -> Exploit)",
            "OFFENSE",
            "INTEGRATED_ATTACK",
            "BTG",
            22.0, 38.0, 4.5, 7.5,
            1.0, 2.0, 2.0, 5.0, 12.0, 25.0, 2.0, 5.0,
            0.80, 0.85,
            "Ghost NTC Book p180 (2.25) & 81st SBCT Battle Book S35-38",
            "DTG Recon deploys 6-12h prior (2-4h before BTG Recon); Fixing Cos advance down parallel AoAs (2-5km lateral) followed 15min later (2-5km) by Assault, Exploitation, Support & Reserve.",
        ),
        (
            "BTG_DISPERSED_ATTACK",
            "BTG Dispersed Attack (Multi-Axis Seams, Feint & Bypass)",
            "OFFENSE",
            "DISPERSED_ATTACK",
            "BTG",
            20.0, 32.0, 10.0, 15.0,
            0.8, 1.5, 3.0, 6.0, 10.0, 18.0, 2.5, 5.5,
            0.85, 0.92,
            "TC 7-100.2 Ch.3 (3-74 to 3-86) & SBCT Battle Book S39-42",
            "Distributes non-linear detachments across wide 10-15km frontage to probe Blue internal seams without telegraphing a single breach concentration.",
        ),
        (
            "MIBN_RECON_ATTACK",
            "MIBN Reconnaissance Attack (Fixing/Security/Action Echelons)",
            "OFFENSE",
            "RECON_ATTACK",
            "MIBN_AGMR",
            8.0, 14.0, 3.0, 5.5,
            0.5, 1.0, 2.0, 4.0, 4.0, 8.0, 2.0, 4.0,
            0.85, 0.90,
            "Ghost NTC Book p179 (2.24); TC 7-100.2 (3-193)",
            "3x Recon PLTs establish contact at H-Hour (-90m launch), 1x Security PLT fixes flanks, 3x Action PLTs strike/fix moving or dispersed Blue element while Reserve awaits DP trigger.",
        ),
        (
            "BTG_RECON_COMPANY",
            "BTG Reconnaissance Company Formation Array",
            "RECON",
            "BTG_RECON",
            "BTG_RECON_CO",
            6.0, 6.5, 4.0, 8.0,
            0.0, 0.0, 0.0, 0.0, 6.0, 10.0, 3.0, 3.5,
            0.85, 0.90,
            "Ghost NTC Book p178 (2.23)",
            "Standard 6km deep reconnaissance formation: LP/OPs (0-1km), BRDM-2D (1-3km), BMP-2D + SA-18 (3km), YW381D + 2x TUAS GCS (+6km rear).",
        ),
        (
            "DTG_RECON_DETACHMENT",
            "DTG Recon & Special Purpose Detachment Array",
            "RECON",
            "DTG_RECON",
            "DTG_RECON",
            4.0, 4.5, 6.0, 15.0,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 2.0, 2.5,
            0.90, 0.90,
            "Ghost NTC Book p177 (2.22)",
            "Non-linear air/ground-inserted DTG eyes (4km depth): LRS team (front) -> 1km -> LP/OP + Sapper -> 1km -> BRDM-2D -> 2km -> BMP-2D + SA-18; cannot be reconstituted if destroyed.",
        ),
    ]
    conn.executemany(
        """INSERT INTO doctemp_templates (
            doctemp_id, name, category, subtype, echelon_id,
            total_depth_min_km, total_depth_max_km, total_frontage_min_km, total_frontage_max_km,
            bn_to_obstacle_min_km, bn_to_obstacle_max_km, feba_to_btg_recon_min_km, feba_to_btg_recon_max_km,
            btg_recon_to_dtg_recon_min_km, btg_recon_to_dtg_recon_max_km, bz_to_sz_min_km, bz_to_sz_max_km,
            hasty_depth_scale, hasty_frontage_scale, source_ref, summary
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        templates,
    )

    spacing_rules = [
        # Area Defense (Ghost p187)
        ("AD_01", "BTG_AREA_DEFENSE", "DTG_RECON", "BTG_RECON", "FORWARD_OF", 10.0, 10.0, None, None, 1, "Ghost p187 (2.32)", "DTG Recon screens 10 km forward of BTG Recon."),
        ("AD_02", "BTG_AREA_DEFENSE", "BTG_RECON", "OBSTACLE_BELT", "FORWARD_OF", 5.0, 5.0, None, None, 1, "Ghost p187 (2.32)", "BTG Recon sits 5 km forward of primary complex obstacle belt."),
        ("AD_03", "BTG_AREA_DEFENSE", "OBSTACLE_BELT", "1ST_MANEUVER_BN", "FORWARD_OF", 1.5, 2.0, None, None, 1, "Ghost p187 (2.32)", "Primary AT mine/ditch belt emplaced 1.5-2.0 km forward of 1st-echelon BN (6.5-7.0 km total from BN to BTG Recon; 16.5-17.0 km to DTG Recon)."),
        ("AD_04", "BTG_AREA_DEFENSE", "AGMR_BN_1", "AGMR_BN_2", "LATERAL_BETWEEN", 1.5, 3.0, None, None, 1, "Ghost p187 (2.32)", "Lazy-W battle zone geometry staggers AGMR/BN elements 1.5-3.0 km laterally/echelon."),
        ("AD_05", "BTG_AREA_DEFENSE", "MDF_CO_BP", "MDF_CO_BP_ADJ", "LATERAL_BETWEEN", 0.2, 0.5, None, None, 1, "Ghost p187 (2.32)", "Individual platoon/company BPs spaced 200-500 m apart in keyhole hides."),
        ("AD_06", "BTG_AREA_DEFENSE", "BATTLE_ZONE_REAR", "SUPPORT_ZONE", "FORWARD_OF", 3.0, 5.0, None, None, 1, "Ghost p187 (2.32)", "Support Zone (2S19, 9P148D AT Reserve, BM-21/Type 63, TOC) trails Battle Zone rear by 3-5 km."),
        ("AD_07", "BTG_AREA_DEFENSE", "SUPPORT_ZONE", "BTG_RESERVE", "FORWARD_OF", 2.0, 4.0, None, None, 1, "Ghost p187 (2.32)", "BTG Reserve positioned in Support/Rear to reinforce or counterattack."),
        ("AD_08", "BTG_AREA_DEFENSE", "1ST_ECHELON_BTG", "2ND_ECHELON_BTG", "FORWARD_OF", 12.0, 18.0, 35.0, 50.0, 1, "VOL_6 p10 / TC 7-100", "2nd Echelon trails 12-18 km behind 1st Echelon (35-50 min commitment window @ 20 km/h)."),
        # Maneuver Defense (Ghost p189)
        ("MD_01", "BTG_MANEUVER_DEFENSE", "DISRUPTION_ZONE", "CONTACT_FORCE", "FORWARD_OF", 8.0, 10.0, None, None, 1, "Ghost p189 (2.34)", "Disruption Zone (Disruption Force + obstacles) extends ~10 km forward of main Contact Force."),
        ("MD_02", "BTG_MANEUVER_DEFENSE", "DISRUPTION_FORCE", "CONTACT_FORCE", "FORWARD_OF", 5.0, 7.0, None, None, 1, "Ghost p189 (2.34)", "Disruption Force fights 5-7 km forward of Contact Force Primary BP."),
        ("MD_03", "BTG_MANEUVER_DEFENSE", "CONTACT_FORCE", "SHIELDING_FORCE", "FORWARD_OF", 5.0, 7.0, None, None, 1, "Ghost p189 (2.34)", "Battle Zone sub-bounds (Contact -> Shielding -> Subsequent BPs) step 5-7 km."),
        ("MD_04", "BTG_MANEUVER_DEFENSE", "SHIELDING_FORCE", "RESERVE_SUPPORT", "FORWARD_OF", 5.0, 7.0, None, None, 1, "Ghost p189 (2.34)", "Support/Reserve Force trails Shielding Force by 5-7 km to cover 2nd/3rd bounds."),
        ("MD_05", "BTG_MANEUVER_DEFENSE", "DTG_RECON", "BTG_RECON", "FORWARD_OF", 10.0, 10.0, None, None, 1, "Ghost p187/189", "DTG Recon screens 10 km ahead of BTG Recon."),
        # Security Zone (TC 7-100.2 Ch.5)
        ("SZ_01", "SEC_ZONE_COUNTER_RECON", "DTG_RECON", "NORTH_SCREEN", "FORWARD_OF", 4.0, 10.0, None, None, 1, "TC 7-100.2 Ch.5", "DTG deep eyes operate 4-10 km ahead of BTG forward screen."),
        ("SZ_02", "SEC_ZONE_COUNTER_RECON", "BTG_SCREEN_S", "COUNTER_RECON_GUARD_G", "FORWARD_OF", 3.0, 5.0, None, None, 1, "TC 7-100.2 Ch.5", "Forward Screen (S) operates 3-5 km ahead of Counter-Recon Guard (G) to strip Blue MFRC."),
        ("SZ_03", "SEC_ZONE_COUNTER_RECON", "COUNTER_RECON_GUARD_G", "PL_HANDOVER", "FORWARD_OF", 3.2, 5.0, None, None, 1, "TC 7-100.2 / CALL NTC", "Guard fights 3.2-5.0 km forward of Main Battle Zone Handover Line before breaking contact."),
        ("SZ_04", "SEC_ZONE_COUNTER_RECON", "MBZ_ATR_HANDOVER", "PL_HANDOVER", "HANDOVER_LOCK", 0.1, 3.0, None, None, 1, "TC 7-100.2 Ch.5 / CALL", "HARD LOCK: Standalone BTG ATGM Reserve stays strictly behind PL Handover (>=0.1 km rear) — NEVER forward in Security Zone flat."),
        ("SZ_05", "SEC_ZONE_COUNTER_RECON", "EW_UAS_JUMP_CP", "BLUE_FLOT", "REAR_OF", 8.0, 15.0, None, None, 1, "CALL CEMA NTC", "EW/UAS GCS & BTG Jump CP stay behind PL Handover in 0% Blue FLOT LOS terrain shadow."),
        # Integrated Attack (Ghost p180)
        ("IA_01", "BTG_INTEGRATED_ATTACK", "DTG_RECON", "MAIN_ATTACK_BODY", "LEAD_TIME", 12.0, 25.0, 360.0, 720.0, 1, "Ghost p180 (2.25)", "DTG Recon infiltrates H-6 to H-12 hours (12-25 km+) prior to main assault element."),
        ("IA_02", "BTG_INTEGRATED_ATTACK", "BTG_RECON", "FIXING_FORCE", "FORWARD_OF", 2.0, 5.0, 30.0, 90.0, 1, "Ghost p180 (2.25)", "BTG Recon crosses 2-4 hours after DTG Recon (H-120 to H-30 before Fixing contact), 2-5 km ahead."),
        ("IA_03", "BTG_INTEGRATED_ATTACK", "AOA_1", "AOA_2", "LATERAL_BETWEEN", 2.0, 5.0, None, None, 1, "Ghost p180 (2.25)", "Fixing Forces deploy across parallel AoA 1 / AoA 2 / AoA 3 spaced 2-5 km apart."),
        ("IA_04", "BTG_INTEGRATED_ATTACK", "FIXING_FORCE", "ASSAULT_FORCE", "FORWARD_OF", 2.0, 5.0, 15.0, 20.0, 1, "Ghost p180 (2.25)", "Assault Force follows Fixing Force by 2-5 km (15 min movement interval)."),
        ("IA_05", "BTG_INTEGRATED_ATTACK", "ASSAULT_FORCE", "EXPLOITATION_FORCE", "FORWARD_OF", 2.0, 5.0, 15.0, 20.0, 1, "Ghost p180 (2.25)", "Exploitation Force trails Assault Force by 2-5 km (15 min) for breach follow-through."),
        ("IA_06", "BTG_INTEGRATED_ATTACK", "EXPLOITATION_FORCE", "RESERVE_SUPPORT", "FORWARD_OF", 2.0, 5.0, 15.0, 20.0, 1, "Ghost p180 (2.25)", "Support/TOC/Reserve trails Exploitation Force by 2-5 km (15 min)."),
        # Dispersed Attack
        ("DA_01", "BTG_DISPERSED_ATTACK", "DTG_RECON", "DISPERSED_DETACHMENTS", "FORWARD_OF", 10.0, 18.0, 180.0, 360.0, 1, "TC 7-100.2 (3-74)", "DTG/SPF probes Blue internal BN seams 10-18 km ahead of dispersed attack axes."),
        ("DA_02", "BTG_DISPERSED_ATTACK", "NORTH_BYPASS_DET", "SOUTH_FEINT_DET", "LATERAL_BETWEEN", 4.0, 10.0, None, None, 1, "SBCT BB S39-42", "Wide lateral separation forces Blue reserve split between feint & bypass."),
        # Recon Attack (Ghost p179)
        ("RA_01", "MIBN_RECON_ATTACK", "RECON_ELEMENTS", "ACTION_ELEMENT", "FORWARD_OF", 2.0, 4.0, 30.0, 60.0, 1, "Ghost p179 (2.24)", "3x Recon PLTs depart H-90, gain contact by H-Hour ahead of 3x Action PLTs."),
        ("RA_02", "MIBN_RECON_ATTACK", "ACTION_ELEMENT", "RESERVE_IFC", "FORWARD_OF", 2.0, 4.0, 15.0, 30.0, 1, "Ghost p179 (2.24)", "Reserve & 2S19 Support Force follow 2-4 km behind Action Element."),
        # Internal Recon Formations (Ghost p177 & p178)
        ("BR_01", "BTG_RECON_COMPANY", "LP_OP", "BRDM_2D", "FORWARD_OF", 1.0, 1.0, None, None, 1, "Ghost p178 (2.23)", "BTG Recon LP/OPs sit 1 km forward of BRDM-2D scout section."),
        ("BR_02", "BTG_RECON_COMPANY", "BRDM_2D", "BMP_2D_SA18", "FORWARD_OF", 2.0, 2.0, None, None, 1, "Ghost p178 (2.23)", "BRDM-2D scouts operate 2 km forward of heavy BMP-2D + SA-18 patrol."),
        ("BR_03", "BTG_RECON_COMPANY", "BMP_2D_SA18", "YW381D_TUAS", "FORWARD_OF", 3.0, 3.0, None, None, 1, "Ghost p178 (2.23)", "YW381D & 2x TUAS GCS anchor 3 km rear (6 km total BTG Recon internal depth)."),
        ("DR_01", "DTG_RECON_DETACHMENT", "LRS_TEAM", "LP_OP_SAPPER", "FORWARD_OF", 1.0, 1.0, None, None, 1, "Ghost p177 (2.22)", "DTG LRS foot team leads 1 km ahead of LP/OP & Sapper team."),
        ("DR_02", "DTG_RECON_DETACHMENT", "LP_OP_SAPPER", "BRDM_2D", "FORWARD_OF", 1.0, 1.0, None, None, 1, "Ghost p177 (2.22)", "LP/OP leads 1 km ahead of BRDM-2D section."),
        ("DR_03", "DTG_RECON_DETACHMENT", "BRDM_2D", "BMP_2D_SA18", "FORWARD_OF", 2.0, 2.0, None, None, 1, "Ghost p177 (2.22)", "BRDM-2D operates 2 km forward of BMP-2D/SA-18 extraction (4 km total DTG internal depth)."),
    ]
    conn.executemany(
        """INSERT INTO doctemp_spacing_rules (
            rule_id, doctemp_id, from_element, to_element, relation_type,
            min_km, max_km, min_minutes, max_minutes, hard_constraint, citation, notes
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        spacing_rules,
    )

    contact_layers = [
        # Area Defense full unclipped contact sequence
        ("BTG_AREA_DEFENSE", "VISUAL_RECON", 1, -17.0, -13.0, "DTG Recon (LRS/UAS)", "Observes Blue TAA exit & early march columns"),
        ("BTG_AREA_DEFENSE", "ELECTROMAGNETIC", 2, -14.0, -5.0, "DTG MMBJ / Leer-3 EW", "DF & selective VHF/GPS disruption in Disruption Zone"),
        ("BTG_AREA_DEFENSE", "VISUAL_RECON", 3, -7.0, -4.0, "BTG Recon / CSOP", "Strips Blue CAV screen and cues long-range fires"),
        ("BTG_AREA_DEFENSE", "INDIRECT", 4, -6.5, -1.5, "120mm Mortars / 2S19", "Suppresses Blue march columns & breach staging"),
        ("BTG_AREA_DEFENSE", "OBSTACLE", 5, -2.0, -1.5, "UMZ / Complex AT Belt", "Canals lead elements into 50m bait gap"),
        ("BTG_AREA_DEFENSE", "DIRECT", 6, -3.5, 0.5, "AGMR / MDF & ATGM OW", "Interlocking 3.5-5.5km crossfire in EA"),
        ("BTG_AREA_DEFENSE", "AIR_ADA", 7, 1.0, 8.0, "SA-15/22 & MANPADS", "Denies Blue UAS BDA and Rotary Wing attack"),
        # Security Zone sequence
        ("SEC_ZONE_COUNTER_RECON", "VISUAL_RECON", 1, -12.0, -5.0, "DTG OP / UAS", "Early identification of MFRC & BN axis split"),
        ("SEC_ZONE_COUNTER_RECON", "ELECTROMAGNETIC", 2, -9.0, 2.0, "Leer-3 / VHF DF", "Pinpoints Blue MFRC & BN CPs before PL Contact"),
        ("SEC_ZONE_COUNTER_RECON", "DIRECT", 3, -5.0, 0.5, "Screen (S) -> Guard (G)", "Forces Blue deployment & denies pass observation"),
        ("SEC_ZONE_COUNTER_RECON", "INDIRECT", 4, -4.0, 3.0, "120mm MTR / DS 152mm", "Covers Guard break-contact & hits ISV dismount pockets"),
        ("SEC_ZONE_COUNTER_RECON", "DIRECT", 5, 3.2, 6.5, "MBZ Handover ATGM (ATR)", "Engages Blue pursuit ONLY behind PL Handover"),
        # Integrated Attack sequence
        ("BTG_INTEGRATED_ATTACK", "VISUAL_RECON", 1, -25.0, -12.0, "DTG Recon", "Finds Blue security gaps 6-12h ahead"),
        ("BTG_INTEGRATED_ATTACK", "ELECTROMAGNETIC", 2, -10.0, 0.0, "BTG EW / UAS", "Jams Blue FM/GPS prior to H-Hour"),
        ("BTG_INTEGRATED_ATTACK", "INDIRECT", 3, -5.0, 2.0, "2S19 / BM-21 Prep", "Suppresses Blue BPs from H-60 to H+20"),
        ("BTG_INTEGRATED_ATTACK", "DIRECT", 4, -2.0, 5.0, "Fixing -> Assault -> Exploit", "Wave attacks spaced 2-5km (15 min) down AoAs"),
        ("BTG_INTEGRATED_ATTACK", "AIR_ADA", 5, 0.0, 6.0, "2S6M / SA-18 / SA-15", "Travels with Assault/Exploit against Apache/UAS"),
    ]
    conn.executemany(
        """INSERT INTO doctemp_contact_layers (
            doctemp_id, contact_form, seq_order, typical_km_from_feba_min, typical_km_from_feba_max, primary_actor, tactical_effect
        ) VALUES (?,?,?,?,?,?,?)""",
        contact_layers,
    )

    dsm_rules = [
        ("DSM_AD_1", "BTG_AREA_DEFENSE", "DP 1", "Blue crosses 5km BTG Recon line / enters complex obstacle", "Fire 152mm/120mm prep & close 50m bait gap", "SUPPORT_ZONE", "Ghost p187"),
        ("DSM_AD_2", "BTG_AREA_DEFENSE", "DP 2", "Blue attrited >=25% in EA OR penetrates Lazy-W BN seam", "Commit TK/BTG Reserve CAR along counterattack route", "BTG_RESERVE", "Ghost p187/188"),
        ("DSM_SZ_1", "SEC_ZONE_COUNTER_RECON", "DP 1", "Guard fixes Blue MFRC OR suffers >=30% attrition", "Pop 120mm smoke; Guard bounds E across PL Handover", "COUNTER_RECON_GUARD_G", "TC 7-100.2 Ch.5"),
        ("DSM_SZ_2", "SEC_ZONE_COUNTER_RECON", "DP 2", "Blue pursuit crosses PL Handover OR bypasses via N basin", "Trigger MBZ ATR (u5) + 152mm RFC salvo on pass mouth", "MBZ_ATR_HANDOVER", "TC 7-100.2 Ch.5"),
        ("DSM_MD_1", "BTG_MANEUVER_DEFENSE", "DP 1", "20% attrition at Disruption/Contact BP", "Disengage under 2S19 smoke; bound 5-7km rearward to Shielding BP", "CONTACT_FORCE", "Ghost p189"),
        ("DSM_IA_1", "BTG_INTEGRATED_ATTACK", "DP 1", "H-60/H-20 IDF prep suppresses Blue BPs on AoA 1-3", "Launch Assault Force to breach / envelop AoA gap", "ASSAULT_FORCE", "Ghost p180"),
        ("DSM_IA_2", "BTG_INTEGRATED_ATTACK", "DP 2", "Assault penetrates Blue BZ / >=25% Blue attrition", "Commit Exploitation Force 15 min behind toward Deep OBJ", "EXPLOITATION_FORCE", "Ghost p180"),
    ]
    conn.executemany(
        """INSERT INTO doctemp_dsm_rules (
            dsm_id, doctemp_id, dp_label, trigger_condition, branch_action, target_element, citation
        ) VALUES (?,?,?,?,?,?,?)""",
        dsm_rules,
    )

    return {
        "echelon_geometry_norms": len(echelons),
        "doctemp_templates": len(templates),
        "doctemp_spacing_rules": len(spacing_rules),
        "doctemp_contact_layers": len(contact_layers),
        "doctemp_dsm_rules": len(dsm_rules),
    }
