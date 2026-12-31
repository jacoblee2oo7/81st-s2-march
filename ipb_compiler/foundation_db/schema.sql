-- ============================================================================
-- 81st MBCT (ISV) 4-Stage Relational IPB Foundation Database Schema (SQLite3)
-- Strict order:
--   DB 1: Doctrinal Templates, Echelon Norms & Battlefield Spacing (Unclipped)
--   DB 2: ODIN WEG + NTC Vehicle/Weapon Metrics & Force Task-Org
--   DB 3: Full-Theater Fort Irwin Mobility Corridors, Chokes & Trafficability
--   DB 4: Consolidated Avenues of Approach, CALL Lessons & MBCT-ISV Deltas
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ============================================================================
-- DB 1: DOCTRINAL TEMPLATES & BATTLEFIELD GEOMETRY / SPACING
-- ============================================================================

CREATE TABLE IF NOT EXISTS echelon_geometry_norms (
    echelon_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    faction TEXT NOT NULL CHECK (faction IN ('OPFOR', 'BLUE')),
    def_frontage_min_km REAL NOT NULL,
    def_frontage_max_km REAL NOT NULL,
    def_depth_min_km REAL NOT NULL,
    def_depth_max_km REAL NOT NULL,
    off_frontage_min_km REAL NOT NULL,
    off_frontage_max_km REAL NOT NULL,
    off_depth_min_km REAL NOT NULL,
    off_depth_max_km REAL NOT NULL,
    internal_bp_spacing_min_m REAL,
    internal_bp_spacing_max_m REAL,
    source_ref TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS doctemp_templates (
    doctemp_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('DEFENSE', 'OFFENSE', 'SECURITY', 'RECON')),
    subtype TEXT NOT NULL,
    echelon_id TEXT NOT NULL REFERENCES echelon_geometry_norms(echelon_id),
    total_depth_min_km REAL NOT NULL,
    total_depth_max_km REAL NOT NULL,
    total_frontage_min_km REAL NOT NULL,
    total_frontage_max_km REAL NOT NULL,
    bn_to_obstacle_min_km REAL,
    bn_to_obstacle_max_km REAL,
    feba_to_btg_recon_min_km REAL,
    feba_to_btg_recon_max_km REAL,
    btg_recon_to_dtg_recon_min_km REAL,
    btg_recon_to_dtg_recon_max_km REAL,
    bz_to_sz_min_km REAL,
    bz_to_sz_max_km REAL,
    hasty_depth_scale REAL NOT NULL DEFAULT 0.78,
    hasty_frontage_scale REAL NOT NULL DEFAULT 0.88,
    source_ref TEXT NOT NULL,
    summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doctemp_spacing_rules (
    rule_id TEXT PRIMARY KEY,
    doctemp_id TEXT NOT NULL REFERENCES doctemp_templates(doctemp_id) ON DELETE CASCADE,
    from_element TEXT NOT NULL,
    to_element TEXT NOT NULL,
    relation_type TEXT NOT NULL CHECK (
        relation_type IN ('FORWARD_OF', 'REAR_OF', 'LATERAL_BETWEEN', 'INTERNAL_DEPTH', 'LEAD_TIME', 'HANDOVER_LOCK')
    ),
    min_km REAL,
    max_km REAL,
    min_minutes REAL,
    max_minutes REAL,
    hard_constraint INTEGER NOT NULL DEFAULT 1 CHECK (hard_constraint IN (0, 1)),
    citation TEXT NOT NULL,
    notes TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doctemp_contact_layers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctemp_id TEXT NOT NULL REFERENCES doctemp_templates(doctemp_id) ON DELETE CASCADE,
    contact_form TEXT NOT NULL CHECK (
        contact_form IN ('VISUAL_RECON', 'ELECTROMAGNETIC', 'OBSTACLE', 'INDIRECT', 'DIRECT', 'AIR_ADA', 'URBAN_CIVIL', 'CBRN')
    ),
    seq_order INTEGER NOT NULL,
    typical_km_from_feba_min REAL NOT NULL,
    typical_km_from_feba_max REAL NOT NULL,
    primary_actor TEXT NOT NULL,
    tactical_effect TEXT NOT NULL,
    UNIQUE (doctemp_id, contact_form, seq_order)
);

CREATE TABLE IF NOT EXISTS doctemp_dsm_rules (
    dsm_id TEXT PRIMARY KEY,
    doctemp_id TEXT NOT NULL REFERENCES doctemp_templates(doctemp_id) ON DELETE CASCADE,
    dp_label TEXT NOT NULL,
    trigger_condition TEXT NOT NULL,
    branch_action TEXT NOT NULL,
    target_element TEXT NOT NULL,
    citation TEXT NOT NULL
);

-- ============================================================================
-- DB 2: VEHICLE & WEAPON SYSTEMS METRICS (ODIN WEG + NTC + 81ST MBCT ISV)
-- ============================================================================

CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    faction TEXT NOT NULL CHECK (faction IN ('OPFOR', 'BLUE')),
    category TEXT NOT NULL,
    mobility_class TEXT NOT NULL CHECK (
        mobility_class IN (
            'TRACKED_HEAVY', 'TRACKED_IFV', 'WHEELED_APC',
            'WHEELED_UNARMORED_ISV', 'WHEELED_TRUCK_TOWED',
            'DISMOUNT_FOOT', 'UAS_AIR'
        )
    ),
    data_provenance TEXT NOT NULL,
    odin_file TEXT,
    vismod_surrogate TEXT,
    crew_count INTEGER,
    dismount_count INTEGER DEFAULT 0,
    length_m REAL,
    width_m REAL,
    height_m REAL,
    combat_weight_t REAL,
    engine_hp REAL,
    max_road_speed_kmh REAL,
    max_offroad_speed_kmh REAL,
    cruising_range_km REAL,
    max_gradient_pct REAL,
    max_slope_deg REAL NOT NULL,
    side_slope_deg REAL,
    vertical_step_m REAL,
    trench_m REAL,
    fording_m REAL,
    armor_class TEXT NOT NULL,
    primary_weapon TEXT,
    df_eff_range_m REAL DEFAULT 0.0,
    df_max_range_m REAL DEFAULT 0.0,
    if_min_range_m REAL DEFAULT 0.0,
    if_max_range_m REAL DEFAULT 0.0,
    atgm_range_m REAL DEFAULT 0.0,
    ada_range_m REAL DEFAULT 0.0,
    ada_alt_m REAL DEFAULT 0.0,
    sensor_range_m REAL DEFAULT 0.0,
    ew_range_m REAL DEFAULT 0.0,
    dwell_limber_s REAL DEFAULT 0.0,
    road_tether_m REAL,
    thermal_signature TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS force_profiles (
    force_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    faction TEXT NOT NULL CHECK (faction IN ('OPFOR', 'BLUE')),
    echelon_id TEXT NOT NULL REFERENCES echelon_geometry_norms(echelon_id),
    limiting_vehicle_id TEXT NOT NULL REFERENCES vehicles(vehicle_id),
    max_veh_slope_deg REAL NOT NULL,
    dismount_slope_deg REAL NOT NULL,
    road_tether_m REAL,
    march_road_kmh REAL NOT NULL,
    march_offroad_kmh REAL NOT NULL,
    dismount_standoff_m REAL NOT NULL,
    organic_df_range_m REAL NOT NULL,
    organic_if_range_m REAL NOT NULL,
    organic_ada_radius_m REAL NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS force_profile_equipment (
    force_id TEXT NOT NULL REFERENCES force_profiles(force_id) ON DELETE CASCADE,
    vehicle_id TEXT NOT NULL REFERENCES vehicles(vehicle_id),
    qty INTEGER NOT NULL,
    functional_role TEXT NOT NULL,
    PRIMARY KEY (force_id, vehicle_id, functional_role)
);

CREATE TABLE IF NOT EXISTS orbat_units (
    unit_id TEXT PRIMARY KEY,
    parent_unit_id TEXT REFERENCES orbat_units(unit_id) ON DELETE CASCADE,
    designation TEXT NOT NULL,
    short_label TEXT NOT NULL,
    faction TEXT NOT NULL CHECK (faction IN ('OPFOR', 'BLUE')),
    echelon_id TEXT NOT NULL REFERENCES echelon_geometry_norms(echelon_id),
    force_id TEXT REFERENCES force_profiles(force_id),
    branch_type TEXT NOT NULL CHECK (
        branch_type IN (
            'HQ_CMD', 'MECH_APC', 'MECH_IFV', 'MOTORIZED', 'ARMOR',
            'INFANTRY_ISV', 'CAV_RECON', 'RECON', 'ARTILLERY', 'MRL',
            'MORTAR', 'ADA', 'ATGM', 'ENGINEER', 'EW_IW', 'UAS', 'CSS'
        )
    ),
    functional_default TEXT NOT NULL CHECK (functional_default IN ('C2', 'ACTION', 'ENABLING', 'RESERVE')),
    wff TEXT NOT NULL CHECK (
        wff IN ('COMMAND_CONTROL', 'MOVEMENT_MANEUVER', 'INTELLIGENCE', 'FIRES', 'PROTECTION', 'SUSTAINMENT')
    ),
    command_rel TEXT NOT NULL DEFAULT 'ORGANIC' CHECK (command_rel IN ('ORGANIC', 'ATTACHED', 'OPCON', 'DS')),
    authorized_pct INTEGER NOT NULL DEFAULT 100,
    current_bda_pct INTEGER NOT NULL DEFAULT 100,
    sort_order INTEGER NOT NULL DEFAULT 0,
    source_ref TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS orbat_unit_equipment (
    unit_id TEXT NOT NULL REFERENCES orbat_units(unit_id) ON DELETE CASCADE,
    vehicle_id TEXT NOT NULL REFERENCES vehicles(vehicle_id),
    qty_authorized INTEGER NOT NULL CHECK (qty_authorized >= 0),
    qty_current INTEGER NOT NULL CHECK (qty_current >= 0),
    role_note TEXT,
    PRIMARY KEY (unit_id, vehicle_id)
);

-- ============================================================================
-- DB 3: FORT IRWIN THEATER MOBILITY CORRIDORS, CHOKES & TRAFFICABILITY
-- ============================================================================

CREATE TABLE IF NOT EXISTS key_terrain (
    kt_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    elev_m REAL NOT NULL,
    mgrs TEXT,
    decisive INTEGER NOT NULL DEFAULT 0 CHECK (decisive IN (0, 1)),
    description TEXT
);

CREATE TABLE IF NOT EXISTS msr_routes (
    msr_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    route_class TEXT NOT NULL,
    surface TEXT,
    length_km REAL NOT NULL,
    slope_p90_deg REAL NOT NULL,
    geometry_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mobility_corridors (
    mc_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_layer TEXT NOT NULL,
    corridor_type TEXT NOT NULL CHECK (
        corridor_type IN ('BASIN_BN_MC', 'VALLEY_CO_MC', 'DEFILE_CHOKE', 'INFIL_SPUR', 'WADI_CUT')
    ),
    echelon_capacity TEXT NOT NULL CHECK (echelon_capacity IN ('BDE', 'BN', 'CO', 'PLT')),
    region TEXT NOT NULL,
    start_x REAL NOT NULL,
    start_y REAL NOT NULL,
    end_x REAL NOT NULL,
    end_y REAL NOT NULL,
    centroid_x REAL NOT NULL,
    centroid_y REAL NOT NULL,
    length_km REAL NOT NULL,
    min_width_m REAL NOT NULL,
    avg_width_m REAL NOT NULL,
    elev_min_m REAL NOT NULL,
    elev_max_m REAL NOT NULL,
    slope_p50_deg REAL NOT NULL,
    slope_p90_deg REAL NOT NULL,
    tpi_mean_m REAL NOT NULL,
    playa_frac REAL NOT NULL,
    road_overlap_frac REAL NOT NULL,
    nearest_kt_id TEXT REFERENCES key_terrain(kt_id),
    description TEXT NOT NULL,
    geometry_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mc_vehicle_trafficability (
    mc_id TEXT NOT NULL REFERENCES mobility_corridors(mc_id) ON DELETE CASCADE,
    vehicle_id TEXT NOT NULL REFERENCES vehicles(vehicle_id),
    trafficability_rating TEXT NOT NULL CHECK (
        trafficability_rating IN ('GO', 'SLOW_GO', 'DISMOUNT_ONLY', 'NO_GO')
    ),
    effective_speed_kmh REAL NOT NULL,
    transit_time_min REAL NOT NULL,
    bn_defile_compression_min REAL NOT NULL,
    isv_asymmetry_flag INTEGER NOT NULL DEFAULT 0 CHECK (isv_asymmetry_flag IN (0, 1)),
    rationale TEXT NOT NULL,
    PRIMARY KEY (mc_id, vehicle_id)
);

CREATE TABLE IF NOT EXISTS mc_graph_edges (
    edge_id TEXT PRIMARY KEY,
    from_mc_id TEXT NOT NULL REFERENCES mobility_corridors(mc_id) ON DELETE CASCADE,
    to_mc_id TEXT NOT NULL REFERENCES mobility_corridors(mc_id) ON DELETE CASCADE,
    junction_name TEXT NOT NULL,
    junction_x REAL NOT NULL,
    junction_y REAL NOT NULL,
    turn_type TEXT NOT NULL CHECK (turn_type IN ('THROUGH', 'LATERAL_SWITCH', 'BYPASS', 'CHOKE_EXIT')),
    bidirectional INTEGER NOT NULL DEFAULT 1 CHECK (bidirectional IN (0, 1))
);

CREATE TABLE IF NOT EXISTS air_corridors (
    air_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    corridor_role TEXT NOT NULL,
    utm_easting REAL NOT NULL,
    utm_northing REAL NOT NULL,
    rotation_deg REAL NOT NULL
);

-- ============================================================================
-- DB 4: AVENUES OF APPROACH, CALL LESSONS & FIRST-MBCT (ISV) DELTAS
-- ============================================================================

CREATE TABLE IF NOT EXISTS avenues_of_approach (
    aa_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    faction TEXT NOT NULL CHECK (faction IN ('BLUE', 'OPFOR')),
    direction TEXT NOT NULL,
    supported_echelon TEXT NOT NULL CHECK (supported_echelon IN ('BDE', 'BN', 'CO')),
    campaign_option TEXT NOT NULL,
    total_length_km REAL NOT NULL,
    worst_slope_p90_deg REAL NOT NULL,
    min_choke_width_m REAL NOT NULL,
    limiting_choke_mc_id TEXT REFERENCES mobility_corridors(mc_id),
    isv_transit_min REAL NOT NULL,
    apc_transit_min REAL NOT NULL,
    ifv_transit_min REAL NOT NULL,
    concealment_rating TEXT NOT NULL CHECK (concealment_rating IN ('HIGH', 'MODERATE', 'LOW')),
    summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aa_corridor_sequence (
    aa_id TEXT NOT NULL REFERENCES avenues_of_approach(aa_id) ON DELETE CASCADE,
    seq_order INTEGER NOT NULL,
    mc_id TEXT NOT NULL REFERENCES mobility_corridors(mc_id),
    segment_role TEXT NOT NULL CHECK (
        segment_role IN ('INGRESS', 'APPROACH', 'KEY_CHOKE', 'LATERAL_TURN', 'OBJECTIVE_EXIT')
    ),
    PRIMARY KEY (aa_id, seq_order)
);

CREATE TABLE IF NOT EXISTS call_lessons (
    call_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    domain TEXT NOT NULL CHECK (
        domain IN ('RECON', 'MANEUVER', 'FIRES', 'OBSTACLES', 'EW_C2', 'ADA', 'SUSTAINMENT')
    ),
    legacy_bct_basis TEXT NOT NULL CHECK (legacy_bct_basis IN ('ABCT', 'SBCT', 'IBCT', 'ALL')),
    applicability TEXT NOT NULL CHECK (applicability IN ('UNIVERSAL_NTC', 'ABCT_SBCT_LEGACY')),
    ntc_frequency_weight REAL NOT NULL CHECK (ntc_frequency_weight >= 0.0 AND ntc_frequency_weight <= 1.0),
    doctemp_id TEXT REFERENCES doctemp_templates(doctemp_id),
    citation TEXT NOT NULL,
    summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aa_call_mappings (
    aa_id TEXT NOT NULL REFERENCES avenues_of_approach(aa_id) ON DELETE CASCADE,
    call_id TEXT NOT NULL REFERENCES call_lessons(call_id) ON DELETE CASCADE,
    mc_id TEXT REFERENCES mobility_corridors(mc_id),
    tactical_effect TEXT NOT NULL,
    historical_killbox_risk TEXT NOT NULL CHECK (historical_killbox_risk IN ('EXTREME', 'HIGH', 'MODERATE', 'LOW')),
    typical_11acr_response TEXT NOT NULL,
    PRIMARY KEY (aa_id, call_id)
);

CREATE TABLE IF NOT EXISTS mbct_isv_deltas (
    delta_id TEXT PRIMARY KEY,
    aa_id TEXT NOT NULL REFERENCES avenues_of_approach(aa_id) ON DELETE CASCADE,
    call_id TEXT NOT NULL REFERENCES call_lessons(call_id) ON DELETE CASCADE,
    legacy_assumption TEXT NOT NULL,
    isv_mbct_reality TEXT NOT NULL,
    day1_unadapted_opportunity TEXT NOT NULL,
    enemy_vote_adaptation TEXT NOT NULL,
    weight_day1 REAL NOT NULL,
    weight_adapted REAL NOT NULL,
    confidence TEXT NOT NULL CHECK (confidence IN ('HIGH', 'MEDIUM', 'EXPERIMENTAL'))
);

CREATE TABLE IF NOT EXISTS quadrant_nais (
    nai_id INTEGER PRIMARY KEY,
    nai_code TEXT NOT NULL UNIQUE,
    quadrant TEXT NOT NULL,
    quad_label TEXT NOT NULL,
    name TEXT NOT NULL,
    xmin REAL NOT NULL,
    ymin REAL NOT NULL,
    xmax REAL NOT NULL,
    ymax REAL NOT NULL,
    cx REAL NOT NULL,
    cy REAL NOT NULL,
    mgrs_ctr TEXT NOT NULL,
    elev_range TEXT,
    pir_ref TEXT,
    ltiov TEXT,
    short_indicator TEXT,
    terrain_los TEXT,
    call_hpt TEXT,
    nearest_kt_id TEXT REFERENCES key_terrain(kt_id),
    nearest_mc_id TEXT REFERENCES mobility_corridors(mc_id)
);

-- ============================================================================
-- ANALYTICAL VIEWS (READY FOR UPSTREAM SOLVER & STAFF QUERIES)
-- ============================================================================

CREATE VIEW IF NOT EXISTS v_doctemp_recon_standoff AS
SELECT
    d.doctemp_id,
    d.name,
    d.category,
    d.bn_to_obstacle_min_km || '-' || d.bn_to_obstacle_max_km AS bn_to_obs_km,
    d.feba_to_btg_recon_min_km || '-' || d.feba_to_btg_recon_max_km AS feba_to_btg_recon_km,
    d.btg_recon_to_dtg_recon_min_km || '-' || d.btg_recon_to_dtg_recon_max_km AS btg_to_dtg_recon_km,
    d.total_depth_min_km || '-' || d.total_depth_max_km AS total_depth_km,
    d.source_ref
FROM doctemp_templates d;

CREATE VIEW IF NOT EXISTS v_isv_asymmetric_corridors AS
SELECT
    mc.mc_id,
    mc.name,
    mc.corridor_type,
    mc.region,
    mc.length_km,
    mc.min_width_m,
    mc.slope_p90_deg,
    isv.trafficability_rating AS isv_rating,
    dismt.trafficability_rating AS isv_dismount_rating,
    apc.trafficability_rating AS btr80a_rating,
    tank.trafficability_rating AS t90m_rating
FROM mobility_corridors mc
JOIN mc_vehicle_trafficability isv   ON mc.mc_id = isv.mc_id   AND isv.vehicle_id = 'M1301_ISV'
JOIN mc_vehicle_trafficability dismt ON mc.mc_id = dismt.mc_id AND dismt.vehicle_id = 'MBCT_DISMOUNT_INF'
JOIN mc_vehicle_trafficability apc   ON mc.mc_id = apc.mc_id   AND apc.vehicle_id = 'BTR_80A'
JOIN mc_vehicle_trafficability tank  ON mc.mc_id = tank.mc_id  AND tank.vehicle_id = 'T_90M'
WHERE dismt.isv_asymmetry_flag = 1 OR isv.isv_asymmetry_flag = 1;

CREATE VIEW IF NOT EXISTS v_aa_call_mbct_matrix AS
SELECT
    a.aa_id,
    a.name AS aa_name,
    a.faction,
    a.campaign_option,
    a.total_length_km,
    a.min_choke_width_m,
    c.call_id,
    c.title AS call_lesson,
    c.applicability,
    m.historical_killbox_risk,
    d.day1_unadapted_opportunity,
    d.enemy_vote_adaptation,
    d.weight_day1,
    d.weight_adapted
FROM avenues_of_approach a
JOIN aa_call_mappings m ON a.aa_id = m.aa_id
JOIN call_lessons c ON m.call_id = c.call_id
LEFT JOIN mbct_isv_deltas d ON a.aa_id = d.aa_id AND c.call_id = d.call_id;

-- ============================================================================
-- RECURSIVE ENEMY ORBAT & EQUIPMENT ROLLUP VIEWS
-- ============================================================================

CREATE VIEW IF NOT EXISTS v_orbat_tree AS
WITH RECURSIVE tree AS (
    SELECT
        u.unit_id,
        u.parent_unit_id,
        u.designation,
        u.short_label,
        u.faction,
        u.echelon_id,
        u.force_id,
        u.branch_type,
        u.functional_default,
        u.wff,
        u.command_rel,
        u.current_bda_pct,
        0 AS depth,
        printf('%04d:%s', u.sort_order, u.unit_id) AS sort_path,
        u.short_label AS hierarchy_path
    FROM orbat_units u
    WHERE u.parent_unit_id IS NULL
    UNION ALL
    SELECT
        c.unit_id,
        c.parent_unit_id,
        c.designation,
        c.short_label,
        c.faction,
        c.echelon_id,
        c.force_id,
        c.branch_type,
        c.functional_default,
        c.wff,
        c.command_rel,
        c.current_bda_pct,
        p.depth + 1 AS depth,
        p.sort_path || '/' || printf('%04d:%s', c.sort_order, c.unit_id) AS sort_path,
        p.hierarchy_path || ' > ' || c.short_label AS hierarchy_path
    FROM orbat_units c
    JOIN tree p ON c.parent_unit_id = p.unit_id
)
SELECT * FROM tree;

CREATE VIEW IF NOT EXISTS v_orbat_equipment_rollup AS
WITH RECURSIVE closure(ancestor_id, descendant_id) AS (
    SELECT unit_id, unit_id FROM orbat_units
    UNION ALL
    SELECT cl.ancestor_id, child.unit_id
    FROM closure cl
    JOIN orbat_units child ON child.parent_unit_id = cl.descendant_id
)
SELECT
    cl.ancestor_id,
    eq.vehicle_id,
    v.short_name,
    v.mobility_class,
    v.category,
    SUM(eq.qty_authorized) AS qty_authorized,
    SUM(eq.qty_current) AS qty_current
FROM closure cl
JOIN orbat_unit_equipment eq ON cl.descendant_id = eq.unit_id
JOIN vehicles v ON eq.vehicle_id = v.vehicle_id
GROUP BY cl.ancestor_id, eq.vehicle_id, v.short_name, v.mobility_class, v.category;

CREATE VIEW IF NOT EXISTS v_orbat_unit_summary AS
SELECT
    u.*,
    COALESCE(agg.total_authorized, 0) AS total_authorized,
    COALESCE(agg.total_current, 0) AS total_current,
    ROUND(100.0 * COALESCE(agg.total_current, 0) / NULLIF(agg.total_authorized, 0), 1) AS computed_slant_pct
FROM orbat_units u
LEFT JOIN (
    SELECT
        ancestor_id,
        SUM(qty_authorized) AS total_authorized,
        SUM(qty_current) AS total_current
    FROM v_orbat_equipment_rollup
    GROUP BY ancestor_id
) agg ON u.unit_id = agg.ancestor_id;
