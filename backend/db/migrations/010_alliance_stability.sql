-- 010 alliance stability: per-alliance stability metric (0-100).
-- Stability = f(size, member loyalty, intra-alliance trust).
-- Smaller alliances and higher-loyalty members push stability up.
-- Default 50 for existing rows; fresh rows get a computed value at formation.

ALTER TABLE alliances ADD COLUMN stability REAL NOT NULL DEFAULT 50 CHECK (stability >= 0 AND stability <= 100);

-- Backfill existing rows with a size-based default.
-- We cannot query loyalty/trust here without joining live season data, so
-- we use a conservative size-based estimate that respects the direction of
-- the formula (smaller groups -> higher ceiling).
-- Size comes from counting current alliance_members rows (left_week IS NULL).
UPDATE alliances
SET stability = MAX(0, MIN(100,
    CASE
        WHEN (SELECT COUNT(*) FROM alliance_members am WHERE am.alliance_id = alliances.id AND am.left_week IS NULL) <= 2 THEN 97
        WHEN (SELECT COUNT(*) FROM alliance_members am WHERE am.alliance_id = alliances.id AND am.left_week IS NULL) = 3 THEN 85
        WHEN (SELECT COUNT(*) FROM alliance_members am WHERE am.alliance_id = alliances.id AND am.left_week IS NULL) = 4 THEN 73
        WHEN (SELECT COUNT(*) FROM alliance_members am WHERE am.alliance_id = alliances.id AND am.left_week IS NULL) = 5 THEN 61
        ELSE 50
    END
));
