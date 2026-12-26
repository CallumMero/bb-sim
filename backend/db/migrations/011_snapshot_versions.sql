-- 011 snapshot versioning: payload format plus the last event the snapshot covers.
-- Existing rows keep format_version 1 and an unknown (NULL) event boundary.
ALTER TABLE snapshots ADD COLUMN format_version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE snapshots ADD COLUMN last_event_id INTEGER NULL;
