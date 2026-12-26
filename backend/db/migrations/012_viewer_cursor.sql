-- 012 one authoritative reveal position per season (events.id is the chronology).
CREATE TABLE IF NOT EXISTS viewer_cursors (
    season_id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL DEFAULT 0 CHECK (event_id >= 0),
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (season_id) REFERENCES seasons (id) ON DELETE CASCADE
);

-- Seasons saved before cursors existed were always shown in full: keep them so.
INSERT OR IGNORE INTO viewer_cursors (season_id, event_id)
SELECT s.id, COALESCE((SELECT MAX(e.id) FROM events e WHERE e.season_id = s.id), 0)
FROM seasons s;
