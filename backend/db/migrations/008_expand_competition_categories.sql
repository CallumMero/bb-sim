-- 008 expand competition category check constraint to Chapter 2 taxonomy
PRAGMA foreign_keys = OFF;

CREATE TABLE IF NOT EXISTS competitions_new (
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

INSERT INTO competitions_new (
    id,
    week_id,
    comp_type,
    category,
    winner_id,
    probability_distribution_json,
    roll_value,
    created_at
)
SELECT
    id,
    week_id,
    comp_type,
    category,
    winner_id,
    probability_distribution_json,
    roll_value,
    created_at
FROM competitions;

DROP TABLE competitions;
ALTER TABLE competitions_new RENAME TO competitions;

PRAGMA foreign_keys = ON;
