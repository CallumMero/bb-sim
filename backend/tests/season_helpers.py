"""Shared helpers for whole-season tests."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
from typing import Any

from backend.app.database import get_connection
from backend.app.engine.season_manager import advance_season, create_season
from backend.app.models.season import Season

_VOLATILE_COLUMNS = {"created_at", "updated_at"}
# Snapshots, the reveal cursor and narration are not simulation results.
_NOT_COMPARED = {"snapshots", "viewer_cursors", "narrative_log", "schema_version"}


def rows(db_path: Path, query: str, *parameters: object) -> list[sqlite3.Row]:
    """Run one read query on its own connection."""
    with closing(get_connection(db_path)) as connection:
        return connection.execute(query, parameters).fetchall()


def value(db_path: Path, query: str, *parameters: object) -> Any:
    """Return the first column of the first row."""
    return rows(db_path, query, *parameters)[0][0]


def dump_state(db_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Return every simulation table, universe tables included, without timestamps."""
    with closing(get_connection(db_path)) as connection:
        tables = [
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            )
        ]
        return {
            table: [
                {key: row[key] for key in row.keys() if key not in _VOLATILE_COLUMNS}
                for row in connection.execute(f"SELECT * FROM {table} ORDER BY id;")
            ]
            for table in tables
            if table not in _NOT_COMPARED
        }


def copy_save(source: Path, target: Path) -> Path:
    """Copy a save as one file."""
    with closing(get_connection(source)) as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    shutil.copy(source, target)
    return target


def load_season(db_path: Path, season_id: int = 1) -> Season:
    """Load a season the way a fresh request would."""
    row = rows(db_path, "SELECT * FROM seasons WHERE id = ?;", season_id)[0]
    return Season(
        id=row["id"],
        name=row["name"],
        status=row["status"],
        houseguest_count=row["houseguest_count"],
        current_week=row["current_week"],
        config=json.loads(row["config_json"]),
    )


def play(db_path: Path, weeks: int, season_id: int = 1) -> None:
    """Advance a number of stages."""
    season = load_season(db_path, season_id)
    for _ in range(weeks):
        advance_season(season, db_path=db_path)


def play_out(db_path: Path, season_id: int = 1) -> dict[str, Any]:
    """Advance to the finale and return its result."""
    season = load_season(db_path, season_id)
    while True:
        result = advance_season(season, db_path=db_path)
        if result.finale is not None:
            return result.finale


def create_legacy_season(db_path: Path, *, cast: int, seed: int) -> Season:
    """Create a season saved the way versions before the Classic rules did."""
    season = create_season({"houseguest_count": cast, "seed": seed}, db_path=db_path)
    config = dict(season.config)
    del config["rules_version"]
    config["jury_start"] = 9
    with closing(get_connection(db_path)) as connection:
        connection.execute("UPDATE seasons SET config_json = ? WHERE id = ?;", (json.dumps(config), season.id))
        # Old saves had no week-0 restore point and used the first snapshot format.
        connection.execute("DELETE FROM snapshots;")
        connection.commit()
    return load_season(db_path, season.id)
