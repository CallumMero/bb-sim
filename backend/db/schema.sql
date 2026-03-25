PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS seasons (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('setup', 'active', 'complete')),
    houseguest_count INTEGER NOT NULL CHECK (houseguest_count > 0),
    current_week INTEGER NOT NULL DEFAULT 0 CHECK (current_week >= 0),
    config_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS houseguests (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    age INTEGER NOT NULL CHECK (age > 0),
    hometown TEXT NOT NULL,
    occupation TEXT NOT NULL,
    archetype TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'evicted', 'jury')),
    eviction_week INTEGER NULL,
    finish_position INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS attributes (
    id INTEGER PRIMARY KEY,
    houseguest_id INTEGER NOT NULL,
    stat_name TEXT NOT NULL,
    base_value INTEGER NOT NULL CHECK (base_value BETWEEN 1 AND 100),
    current_value REAL NOT NULL,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (houseguest_id, stat_name)
);

CREATE TABLE IF NOT EXISTS relationships (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    houseguest_a_id INTEGER NOT NULL,
    houseguest_b_id INTEGER NOT NULL,
    personal_affinity REAL NOT NULL DEFAULT 0,
    strategic_assessment REAL NOT NULL DEFAULT 0,
    trust REAL NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (houseguest_a_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (houseguest_b_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    CHECK (houseguest_a_id <> houseguest_b_id),
    UNIQUE (houseguest_a_id, houseguest_b_id)
);

CREATE TABLE IF NOT EXISTS similarity_bonuses (
    id INTEGER PRIMARY KEY,
    houseguest_a_id INTEGER NOT NULL,
    houseguest_b_id INTEGER NOT NULL,
    hometown_bonus REAL NOT NULL DEFAULT 0,
    age_bonus REAL NOT NULL DEFAULT 0,
    occupation_bonus REAL NOT NULL DEFAULT 0,
    interest_bonus REAL NOT NULL DEFAULT 0,
    total_bonus REAL NOT NULL DEFAULT 0,
    FOREIGN KEY (houseguest_a_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (houseguest_b_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    CHECK (houseguest_a_id < houseguest_b_id),
    UNIQUE (houseguest_a_id, houseguest_b_id)
);

CREATE TABLE IF NOT EXISTS alliances (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    formation_week INTEGER NOT NULL CHECK (formation_week >= 0),
    strength REAL NOT NULL,
    secrecy REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'dissolved')),
    dissolved_week INTEGER NULL,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS alliance_members (
    id INTEGER PRIMARY KEY,
    alliance_id INTEGER NOT NULL,
    houseguest_id INTEGER NOT NULL,
    joined_week INTEGER NOT NULL CHECK (joined_week >= 0),
    left_week INTEGER NULL,
    role TEXT NOT NULL CHECK (role IN ('member', 'leader')),
    FOREIGN KEY (alliance_id) REFERENCES alliances (id) ON DELETE CASCADE,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (alliance_id, houseguest_id)
);

CREATE TABLE IF NOT EXISTS weeks (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    week_number INTEGER NOT NULL CHECK (week_number >= 1),
    hoh_id INTEGER NULL,
    nominee_1_id INTEGER NULL,
    nominee_2_id INTEGER NULL,
    veto_winner_id INTEGER NULL,
    veto_used INTEGER NOT NULL DEFAULT 0 CHECK (veto_used IN (0, 1)),
    replacement_nominee_id INTEGER NULL,
    evicted_id INTEGER NULL,
    is_double_eviction INTEGER NOT NULL DEFAULT 0 CHECK (is_double_eviction IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'active', 'complete')),
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (hoh_id) REFERENCES houseguests (id) ON DELETE SET NULL,
    FOREIGN KEY (nominee_1_id) REFERENCES houseguests (id) ON DELETE SET NULL,
    FOREIGN KEY (nominee_2_id) REFERENCES houseguests (id) ON DELETE SET NULL,
    FOREIGN KEY (veto_winner_id) REFERENCES houseguests (id) ON DELETE SET NULL,
    FOREIGN KEY (replacement_nominee_id) REFERENCES houseguests (id) ON DELETE SET NULL,
    FOREIGN KEY (evicted_id) REFERENCES houseguests (id) ON DELETE SET NULL,
    UNIQUE (season_id, week_number)
);

CREATE TABLE IF NOT EXISTS competitions (
    id INTEGER PRIMARY KEY,
    week_id INTEGER NOT NULL,
    comp_type TEXT NOT NULL CHECK (comp_type IN ('hoh', 'veto', 'special')),
    category TEXT NOT NULL CHECK (category IN ('endurance', 'physical', 'mental', 'skill', 'social', 'crapshoot')),
    winner_id INTEGER NULL,
    probability_distribution_json TEXT NOT NULL,
    roll_value REAL NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (week_id) REFERENCES weeks (id) ON DELETE CASCADE,
    FOREIGN KEY (winner_id) REFERENCES houseguests (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS competition_entries (
    id INTEGER PRIMARY KEY,
    competition_id INTEGER NOT NULL,
    houseguest_id INTEGER NOT NULL,
    raw_score REAL NOT NULL,
    probability REAL NOT NULL,
    final_rank INTEGER NULL,
    FOREIGN KEY (competition_id) REFERENCES competitions (id) ON DELETE CASCADE,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (competition_id, houseguest_id)
);

CREATE TABLE IF NOT EXISTS votes (
    id INTEGER PRIMARY KEY,
    week_id INTEGER NOT NULL,
    voter_id INTEGER NOT NULL,
    voted_to_evict_id INTEGER NOT NULL,
    probability_evict_a REAL NOT NULL,
    probability_evict_b REAL NOT NULL,
    roll_value REAL NOT NULL,
    FOREIGN KEY (week_id) REFERENCES weeks (id) ON DELETE CASCADE,
    FOREIGN KEY (voter_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (voted_to_evict_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (week_id, voter_id)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    week_id INTEGER NULL,
    day_number INTEGER NOT NULL CHECK (day_number >= 1),
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    involved_houseguests_json TEXT NOT NULL DEFAULT '[]',
    data_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (week_id) REFERENCES weeks (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS modifiers (
    id INTEGER PRIMARY KEY,
    houseguest_id INTEGER NOT NULL,
    source_event_id INTEGER NULL,
    stat_name TEXT NOT NULL,
    magnitude REAL NOT NULL,
    duration_days INTEGER NOT NULL CHECK (duration_days > 0),
    days_remaining INTEGER NOT NULL CHECK (days_remaining >= 0),
    decay_per_day REAL NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (source_event_id) REFERENCES events (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS narrative_log (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NULL,
    week_id INTEGER NULL,
    houseguest_id INTEGER NULL,
    narrative_type TEXT NOT NULL CHECK (narrative_type IN ('confessional', 'speech', 'dialogue', 'commentary')),
    content TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('template', 'llm')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (event_id) REFERENCES events (id) ON DELETE SET NULL,
    FOREIGN KEY (week_id) REFERENCES weeks (id) ON DELETE SET NULL,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS jury_votes (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    juror_id INTEGER NOT NULL,
    voted_for_id INTEGER NOT NULL,
    probability_distribution_json TEXT NOT NULL,
    roll_value REAL NOT NULL,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (juror_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    FOREIGN KEY (voted_for_id) REFERENCES houseguests (id) ON DELETE CASCADE,
    UNIQUE (season_id, juror_id)
);

CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    week_number INTEGER NOT NULL CHECK (week_number >= 0),
    snapshot_blob BLOB NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    UNIQUE (season_id, week_number)
);
