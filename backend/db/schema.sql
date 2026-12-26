PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS seasons (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('setup', 'active', 'complete')),
    houseguest_count INTEGER NOT NULL CHECK (houseguest_count > 0),
    current_week INTEGER NOT NULL DEFAULT 0 CHECK (current_week >= 0),
    config_json TEXT NOT NULL DEFAULT '{}',
    rng_seed INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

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
    total_hoh_wins INTEGER NOT NULL DEFAULT 0,
    total_veto_wins INTEGER NOT NULL DEFAULT 0,
    best_season_hoh_wins INTEGER NOT NULL DEFAULT 0,
    best_season_veto_wins INTEGER NOT NULL DEFAULT 0,
    total_days_inside INTEGER NOT NULL DEFAULT 0,
    total_wins INTEGER NOT NULL DEFAULT 0,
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
    hoh_wins INTEGER NOT NULL DEFAULT 0,
    veto_wins INTEGER NOT NULL DEFAULT 0,
    days_inside INTEGER NOT NULL DEFAULT 0,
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

CREATE TABLE IF NOT EXISTS houseguests (
    id INTEGER PRIMARY KEY,
    season_id INTEGER NOT NULL,
    global_houseguest_id INTEGER NULL,
    name TEXT NOT NULL,
    age INTEGER NOT NULL CHECK (age > 0),
    hometown TEXT NOT NULL,
    occupation TEXT NOT NULL,
    archetype TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'evicted', 'jury')),
    eviction_week INTEGER NULL,
    finish_position INTEGER NULL,
    threat_heat REAL NOT NULL DEFAULT 0 CHECK (threat_heat >= 0 AND threat_heat <= 100),
    winning_streak INTEGER NOT NULL DEFAULT 0 CHECK (winning_streak >= 0),
    streak_last_win_week INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    FOREIGN KEY (global_houseguest_id) REFERENCES global_houseguests (id) ON DELETE SET NULL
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
    integrity REAL NOT NULL DEFAULT 75 CHECK (integrity >= 0 AND integrity <= 100),
    fracture_risk REAL NOT NULL DEFAULT 0 CHECK (fracture_risk >= 0 AND fracture_risk <= 1),
    last_fracture_week INTEGER NULL,
    last_fracture_outcome TEXT NULL CHECK (
        last_fracture_outcome IN ('departure', 'subgroup_split', 'dissolution', 'confrontation')
        OR last_fracture_outcome IS NULL
    ),
    stability REAL NOT NULL DEFAULT 50 CHECK (stability >= 0 AND stability <= 100),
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
    category TEXT NOT NULL CHECK (
        category IN (
            'pure_strength',
            'endurance',
            'physical',
            'obstacle',
            'mental',
            'skill',
            'endurance_mental',
            'physical_mental',
            'social',
            'full_blend',
            'crapshoot'
        )
    ),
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
    template_id TEXT NULL,
    template_category TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (event_id) REFERENCES events (id) ON DELETE SET NULL,
    FOREIGN KEY (week_id) REFERENCES weeks (id) ON DELETE SET NULL,
    FOREIGN KEY (houseguest_id) REFERENCES houseguests (id) ON DELETE SET NULL
);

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
    format_version INTEGER NOT NULL DEFAULT 1,
    last_event_id INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE,
    UNIQUE (season_id, week_number)
);

CREATE TABLE IF NOT EXISTS viewer_cursors (
    season_id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL DEFAULT 0 CHECK (event_id >= 0),
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL CHECK (version >= 0),
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
