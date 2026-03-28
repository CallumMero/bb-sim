-- 007 jury perception evolution tables
CREATE TABLE IF NOT EXISTS jury_respect (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    juror_id INTEGER NOT NULL,
    finalist_id INTEGER NOT NULL,
    respect REAL NOT NULL DEFAULT 50 CHECK (respect >= 0 AND respect <= 100),
    last_updated_week INTEGER NULL CHECK (last_updated_week >= 1),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (juror_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (finalist_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (season_id, juror_id, finalist_id)
);

CREATE TABLE IF NOT EXISTS jury_bitterness (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    juror_id INTEGER NOT NULL,
    finalist_id INTEGER NOT NULL,
    bitterness REAL NOT NULL DEFAULT 35 CHECK (bitterness >= 0 AND bitterness <= 100),
    last_updated_week INTEGER NULL CHECK (last_updated_week >= 1),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (juror_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (finalist_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (season_id, juror_id, finalist_id)
);
