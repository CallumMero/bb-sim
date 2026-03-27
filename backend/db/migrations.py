"""Database migration utilities for the Big Brother simulation."""

from __future__ import annotations

import sqlite3
from pathlib import Path

INDEX_STATEMENTS: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_houseguests_season_id ON houseguests (season_id);",
    "CREATE INDEX IF NOT EXISTS idx_houseguests_season_status ON houseguests (season_id, status);",
    "CREATE INDEX IF NOT EXISTS idx_attributes_houseguest_id ON attributes (houseguest_id);",
    "CREATE INDEX IF NOT EXISTS idx_relationships_houseguest_a_id ON relationships (houseguest_a_id);",
    "CREATE INDEX IF NOT EXISTS idx_relationships_houseguest_b_id ON relationships (houseguest_b_id);",
    "CREATE INDEX IF NOT EXISTS idx_relationships_season_houseguest_a ON relationships (season_id, houseguest_a_id);",
    "CREATE INDEX IF NOT EXISTS idx_events_season_id_week_id ON events (season_id, week_id);",
    "CREATE INDEX IF NOT EXISTS idx_events_week_day ON events (week_id, day_number, id);",
    "CREATE INDEX IF NOT EXISTS idx_modifiers_houseguest_id ON modifiers (houseguest_id);",
    "CREATE INDEX IF NOT EXISTS idx_competitions_week_id ON competitions (week_id);",
    "CREATE INDEX IF NOT EXISTS idx_competitions_week_type ON competitions (week_id, comp_type);",
    "CREATE INDEX IF NOT EXISTS idx_competition_entries_competition_rank ON competition_entries (competition_id, final_rank);",
    "CREATE INDEX IF NOT EXISTS idx_votes_week_id ON votes (week_id);",
    "CREATE INDEX IF NOT EXISTS idx_weeks_season_week_number ON weeks (season_id, week_number);",
    "CREATE INDEX IF NOT EXISTS idx_narrative_log_week_id ON narrative_log (week_id);",
    "CREATE INDEX IF NOT EXISTS idx_alliances_season_status ON alliances (season_id, status);",
    "CREATE INDEX IF NOT EXISTS idx_alliance_members_alliance_left_week ON alliance_members (alliance_id, left_week);",
    "CREATE INDEX IF NOT EXISTS idx_global_houseguests_status ON global_houseguests (status);",
    "CREATE INDEX IF NOT EXISTS idx_global_houseguests_original_season ON global_houseguests (original_season_id);",
    "CREATE INDEX IF NOT EXISTS idx_global_attributes_global_houseguest_id ON global_attributes (global_houseguest_id);",
    "CREATE INDEX IF NOT EXISTS idx_season_appearances_season_id ON season_appearances (season_id);",
    "CREATE INDEX IF NOT EXISTS idx_reputation_scores_updated_after_season ON reputation_scores (updated_after_season_id);",
)


def _resolve_path(db_path: str) -> Path:
    """Resolve a database path and ensure its parent directory exists."""
    resolved_path = Path(db_path).expanduser().resolve()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    return resolved_path


def _load_schema_sql() -> str:
    """Load the full schema SQL text from schema.sql."""
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    return schema_path.read_text(encoding="utf-8")


def _create_required_indexes(connection: sqlite3.Connection) -> None:
    """Create required indexes defined by the game plan."""
    for statement in INDEX_STATEMENTS:
        connection.execute(statement)


def _apply_optional_sql_migration(connection: sqlite3.Connection, migration_filename: str) -> None:
    """Apply one SQL migration script when present.

    Re-running migrations is supported; duplicate-column errors are safely ignored.
    """
    migration_path = Path(__file__).resolve().parent / migration_filename
    if not migration_path.exists():
        return

    sql_script = migration_path.read_text(encoding="utf-8")
    try:
        connection.executescript(sql_script)
    except sqlite3.OperationalError as error:
        if "duplicate column name" in str(error).lower():
            return
        raise


def _quote_identifier(identifier: str) -> str:
    """Return a safely quoted SQLite identifier."""
    escaped = identifier.replace('"', '""')
    return f'"{escaped}"'


def init_database(db_path: str) -> None:
    """Initialize the SQLite database schema and indexes.

    Args:
        db_path: Target SQLite database path.

    Returns:
        None

    Side effects:
        Creates the database file and schema if they do not already exist.
    """
    resolved_path = _resolve_path(db_path)
    schema_sql = _load_schema_sql()

    with sqlite3.connect(resolved_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.execute("PRAGMA journal_mode = WAL;")
        connection.executescript(schema_sql)
        _apply_optional_sql_migration(connection, "003_persistent_universe.sql")
        _create_required_indexes(connection)
        connection.commit()


def reset_database(db_path: str) -> None:
    """Drop all user tables and rebuild the database schema from scratch.

    Args:
        db_path: Target SQLite database path.

    Returns:
        None

    Side effects:
        Destroys all existing data in the target database.
    """
    resolved_path = _resolve_path(db_path)

    with sqlite3.connect(resolved_path) as connection:
        connection.execute("PRAGMA foreign_keys = OFF;")
        table_names = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%';
            """
        ).fetchall()

        for (table_name,) in table_names:
            connection.execute(f"DROP TABLE IF EXISTS {_quote_identifier(table_name)};")

        connection.commit()

    init_database(str(resolved_path))
