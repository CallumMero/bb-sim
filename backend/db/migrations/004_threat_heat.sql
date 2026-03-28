-- 004 threat heat system columns on season houseguests
ALTER TABLE houseguests ADD COLUMN threat_heat REAL NOT NULL DEFAULT 0 CHECK (threat_heat >= 0 AND threat_heat <= 100);
ALTER TABLE houseguests ADD COLUMN winning_streak INTEGER NOT NULL DEFAULT 0 CHECK (winning_streak >= 0);
ALTER TABLE houseguests ADD COLUMN streak_last_win_week INTEGER NULL;
