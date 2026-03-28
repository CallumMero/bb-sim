-- 005 alliance integrity + fracture metadata
ALTER TABLE alliances ADD COLUMN integrity REAL NOT NULL DEFAULT 75 CHECK (integrity >= 0 AND integrity <= 100);
ALTER TABLE alliances ADD COLUMN fracture_risk REAL NOT NULL DEFAULT 0 CHECK (fracture_risk >= 0 AND fracture_risk <= 1);
ALTER TABLE alliances ADD COLUMN last_fracture_week INTEGER NULL;
ALTER TABLE alliances ADD COLUMN last_fracture_outcome TEXT NULL CHECK (
    last_fracture_outcome IN ('departure', 'subgroup_split', 'dissolution', 'confrontation')
    OR last_fracture_outcome IS NULL
);
