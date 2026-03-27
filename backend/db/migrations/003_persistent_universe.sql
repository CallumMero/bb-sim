CREATE TABLE IF NOT EXISTS global_houseguests (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    original_season_id INTEGER NOT NULL,
    birth_age INTEGER NOT NULL CHECK (birth_age > 0),
    archetype TEXT NOT NULL,
    hometown TEXT NOT NULL,
    occupation TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('available', 'active_in_season', 'deceased')),
    deceased_at_season INTEGER NULL,
    deceased_at_age INTEGER NULL,
    seasons_played INTEGER NOT NULL DEFAULT 0,
    best_finish INTEGER NULL,
    total_comp_wins INTEGER NOT NULL DEFAULT 0,
    showmance_partner_id INTEGER NULL,
    showmance_status TEXT NULL CHECK (
        showmance_status IN ('dating', 'married', 'broken_up_amicable', 'broken_up_badly', 'widowed')
        OR showmance_status IS NULL
    ),
    interests_json TEXT NOT NULL DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (original_season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (showmance_partner_id) REFERENCES global_houseguests (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS global_attributes (
    id INTEGER PRIMARY KEY,
    global_houseguest_id INTEGER NOT NULL,
    stat_name TEXT NOT NULL,
    prime_value INTEGER NOT NULL CHECK (prime_value BETWEEN 1 AND 100),
    current_base INTEGER NOT NULL CHECK (current_base BETWEEN 1 AND 100),
    FOREIGN KEY (global_houseguest_id) REFERENCES global_houseguests (id) ON DELETE CASCADE,
    UNIQUE (global_houseguest_id, stat_name)
);

CREATE TABLE IF NOT EXISTS season_appearances (
    id INTEGER PRIMARY KEY,
    global_houseguest_id INTEGER NOT NULL,
    season_id INTEGER NOT NULL,
    age_at_entry INTEGER NOT NULL CHECK (age_at_entry > 0),
    finish_position INTEGER NULL,
    comp_wins INTEGER NOT NULL DEFAULT 0,
    was_jury INTEGER NOT NULL DEFAULT 0 CHECK (was_jury IN (0, 1)),
    was_winner INTEGER NOT NULL DEFAULT 0 CHECK (was_winner IN (0, 1)),
    key_moments_json TEXT NOT NULL DEFAULT '[]',
    final_relationships_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (global_houseguest_id) REFERENCES global_houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    UNIQUE (global_houseguest_id, season_id)
);

CREATE TABLE IF NOT EXISTS reputation_scores (
    id INTEGER PRIMARY KEY,
    global_houseguest_id INTEGER NOT NULL,
    threat_base REAL NOT NULL DEFAULT 0,
    strategic_reputation REAL NOT NULL DEFAULT 0,
    social_reputation REAL NOT NULL DEFAULT 0,
    comp_reputation REAL NOT NULL DEFAULT 0,
    updated_after_season_id INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (global_houseguest_id) REFERENCES global_houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (updated_after_season_id) REFERENCES seasons (id) ON DELETE SET NULL,
    UNIQUE (global_houseguest_id)
);

ALTER TABLE houseguests ADD COLUMN global_houseguest_id INTEGER NULL REFERENCES global_houseguests(id) ON DELETE SET NULL;
