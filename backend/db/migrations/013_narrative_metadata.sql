-- 013 which template produced each line, so usage and cooldowns can be rebuilt.
-- Lines written before this migration keep NULL: their template is unknown.
ALTER TABLE narrative_log ADD COLUMN template_id TEXT NULL;
ALTER TABLE narrative_log ADD COLUMN template_category TEXT NULL;
