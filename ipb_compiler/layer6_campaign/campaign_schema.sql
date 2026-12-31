-- ============================================================================
-- 81st MBCT (ISV) Phase 4 Runtime Campaign State Schema (SQLite3)
-- Strictly separate from immutable db/ntc_ipb_foundation.sqlite
-- ============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS campaign_runs (
    campaign_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    blue_unit_id TEXT NOT NULL,
    blue_aa_ids_json TEXT NOT NULL,
    main_effort_aa_id TEXT NOT NULL,
    current_phase_idx INTEGER NOT NULL DEFAULT 0 CHECK (current_phase_idx >= 0 AND current_phase_idx <= 3),
    current_hour_h REAL NOT NULL DEFAULT 0.0 CHECK (current_hour_h >= 0.0),
    enemy_adaptation_phase TEXT NOT NULL DEFAULT 'UNADAPTED_DAY1' CHECK (enemy_adaptation_phase IN ('UNADAPTED_DAY1', 'ADAPTED_MBCT')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bda_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL REFERENCES campaign_runs(campaign_id) ON DELETE CASCADE,
    hour_h REAL NOT NULL CHECK (hour_h >= 0.0),
    unit_id TEXT NOT NULL,
    vehicle_id TEXT,
    destroyed_qty INTEGER NOT NULL DEFAULT 0 CHECK (destroyed_qty >= 0),
    damaged_qty INTEGER NOT NULL DEFAULT 0 CHECK (damaged_qty >= 0),
    attrition_pct REAL CHECK (attrition_pct IS NULL OR (attrition_pct >= 0.0 AND attrition_pct <= 100.0)),
    source TEXT NOT NULL,
    mgrs TEXT,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS confirmed_sightings (
    sighting_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL REFERENCES campaign_runs(campaign_id) ON DELETE CASCADE,
    hour_h REAL NOT NULL CHECK (hour_h >= 0.0),
    unit_id TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    mgrs TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'CONFIRMED' CHECK (confidence IN ('CONFIRMED', 'PROBABLE', 'SUSPECTED')),
    nai_code TEXT,
    source TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaign_phase_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL REFERENCES campaign_runs(campaign_id) ON DELETE CASCADE,
    phase_idx INTEGER NOT NULL,
    phase_code TEXT NOT NULL,
    hour_h REAL NOT NULL,
    red_root_unit_id TEXT NOT NULL,
    doctemp_id TEXT NOT NULL,
    adaptation_phase TEXT NOT NULL,
    red_slant_pct REAL NOT NULL,
    blue_slant_pct REAL NOT NULL,
    rcp_ratio REAL NOT NULL,
    frontal_df_pct REAL NOT NULL,
    bypass_df_pct REAL NOT NULL,
    active_dp_triggers_json TEXT NOT NULL,
    sittemp_json_path TEXT,
    wargame_json_path TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bda_events_campaign ON bda_events(campaign_id, hour_h, event_id);
CREATE INDEX IF NOT EXISTS idx_sightings_campaign_active ON confirmed_sightings(campaign_id, active, unit_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_campaign ON campaign_phase_snapshots(campaign_id, phase_idx, snapshot_id);
