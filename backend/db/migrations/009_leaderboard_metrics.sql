-- 009 leaderboard metrics: per-appearance HoH/PoV/days tracking plus
-- career aggregates on the global roster.
--
-- Days-inside convention: 7 days per week present in the house.
-- An evictee whose eviction_week is N was inside for N * 7 days; finalists
-- (eviction_week NULL) are credited with the full season length.

ALTER TABLE season_appearances ADD COLUMN hoh_wins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE season_appearances ADD COLUMN veto_wins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE season_appearances ADD COLUMN days_inside INTEGER NOT NULL DEFAULT 0;

ALTER TABLE global_houseguests ADD COLUMN total_hoh_wins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE global_houseguests ADD COLUMN total_veto_wins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE global_houseguests ADD COLUMN best_season_hoh_wins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE global_houseguests ADD COLUMN best_season_veto_wins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE global_houseguests ADD COLUMN total_days_inside INTEGER NOT NULL DEFAULT 0;
ALTER TABLE global_houseguests ADD COLUMN total_wins INTEGER NOT NULL DEFAULT 0;

-- Backfill per-appearance HoH wins from recorded competitions.
UPDATE season_appearances
SET hoh_wins = (
    SELECT COUNT(*)
    FROM competitions c
    INNER JOIN weeks w ON w.id = c.week_id
    INNER JOIN houseguests h ON h.id = c.winner_id
    WHERE w.season_id = season_appearances.season_id
      AND c.comp_type = 'hoh'
      AND h.global_houseguest_id = season_appearances.global_houseguest_id
);

-- Backfill per-appearance veto wins from recorded competitions.
UPDATE season_appearances
SET veto_wins = (
    SELECT COUNT(*)
    FROM competitions c
    INNER JOIN weeks w ON w.id = c.week_id
    INNER JOIN houseguests h ON h.id = c.winner_id
    WHERE w.season_id = season_appearances.season_id
      AND c.comp_type = 'veto'
      AND h.global_houseguest_id = season_appearances.global_houseguest_id
);

-- Backfill per-appearance days inside (7 days per week present).
UPDATE season_appearances
SET days_inside = 7 * COALESCE(
    (
        SELECT h.eviction_week
        FROM houseguests h
        WHERE h.season_id = season_appearances.season_id
          AND h.global_houseguest_id = season_appearances.global_houseguest_id
    ),
    (
        SELECT MAX(w.week_number)
        FROM weeks w
        WHERE w.season_id = season_appearances.season_id
    ),
    0
);

-- Recompute career aggregates on the global roster.
UPDATE global_houseguests
SET total_hoh_wins = COALESCE(
        (SELECT SUM(sa.hoh_wins) FROM season_appearances sa WHERE sa.global_houseguest_id = global_houseguests.id), 0),
    total_veto_wins = COALESCE(
        (SELECT SUM(sa.veto_wins) FROM season_appearances sa WHERE sa.global_houseguest_id = global_houseguests.id), 0),
    best_season_hoh_wins = COALESCE(
        (SELECT MAX(sa.hoh_wins) FROM season_appearances sa WHERE sa.global_houseguest_id = global_houseguests.id), 0),
    best_season_veto_wins = COALESCE(
        (SELECT MAX(sa.veto_wins) FROM season_appearances sa WHERE sa.global_houseguest_id = global_houseguests.id), 0),
    total_days_inside = COALESCE(
        (SELECT SUM(sa.days_inside) FROM season_appearances sa WHERE sa.global_houseguest_id = global_houseguests.id), 0),
    total_wins = COALESCE(
        (SELECT COUNT(*) FROM season_appearances sa WHERE sa.global_houseguest_id = global_houseguests.id AND sa.was_winner = 1), 0);
