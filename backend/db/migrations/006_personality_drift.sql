-- 006 personality drift weekly ledger
CREATE TABLE IF NOT EXISTS personality_drift_log (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    week_id INTEGER NOT NULL,
    week_number INTEGER NOT NULL CHECK (week_number >= 1),
    houseguest_id INTEGER NOT NULL,
    stat_name TEXT NOT NULL,
    delta_value REAL NOT NULL,
    old_base_value INTEGER NOT NULL CHECK (old_base_value BETWEEN 1 AND 100),
    new_base_value INTEGER NOT NULL CHECK (new_base_value BETWEEN 1 AND 100),
    drift_reason TEXT NOT NULL DEFAULT 'weekly',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (week_id) REFERENCES weeks (id) ON DELETE CASCADE,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE CASCADE
);
