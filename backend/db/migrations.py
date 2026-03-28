"""Database migration utilities for the Big Brother simulation."""

from __future__ import annotations

import re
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
    "CREATE INDEX IF NOT EXISTS idx_seasons_rng_seed ON seasons (rng_seed);",
    "CREATE INDEX IF NOT EXISTS idx_narrative_log_week_id ON narrative_log (week_id);",
    "CREATE INDEX IF NOT EXISTS idx_alliances_season_status ON alliances (season_id, status);",
    "CREATE INDEX IF NOT EXISTS idx_alliance_members_alliance_left_week ON alliance_members (alliance_id, left_week);",
    "CREATE INDEX IF NOT EXISTS idx_global_houseguests_status ON global_houseguests (status);",
    "CREATE INDEX IF NOT EXISTS idx_global_houseguests_original_season ON global_houseguests (original_season_id);",
    "CREATE INDEX IF NOT EXISTS idx_global_attributes_global_houseguest_id ON global_attributes (global_houseguest_id);",
    "CREATE INDEX IF NOT EXISTS idx_season_appearances_season_id ON season_appearances (season_id);",
    "CREATE INDEX IF NOT EXISTS idx_reputation_scores_updated_after_season ON reputation_scores (updated_after_season_id);",
    "CREATE INDEX IF NOT EXISTS idx_personality_drift_season_houseguest_week ON personality_drift_log (season_id, houseguest_id, week_number);",
    "CREATE INDEX IF NOT EXISTS idx_jury_respect_season_juror ON jury_respect (season_id, juror_id);",
    "CREATE INDEX IF NOT EXISTS idx_jury_bitterness_season_juror ON jury_bitterness (season_id, juror_id);",
    "CREATE INDEX IF NOT EXISTS idx_jury_respect_season_finalist ON jury_respect (season_id, finalist_id);",
    "CREATE INDEX IF NOT EXISTS idx_jury_bitterness_season_finalist ON jury_bitterness (season_id, finalist_id);",
)
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILE_PATTERN = re.compile(r"^(?P<version>\d+)_.*\.sql$")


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


def _is_duplicate_safe_migration_error(error: sqlite3.OperationalError) -> bool:
    """Return True when an OperationalError is safe to ignore for idempotent migrations."""
    message = str(error).lower()
    return (
        "duplicate column name" in message
        or "already exists" in message
        or "no such table" in message
    )


def _apply_sql_migration_script(connection: sqlite3.Connection, migration_path: Path) -> None:
    """Apply one SQL migration script when present.

    Re-running migrations is supported; duplicate-column errors are safely ignored.
    """
    if not migration_path.exists():
        return

    sql_script = migration_path.read_text(encoding="utf-8")
    try:
        connection.executescript(sql_script)
    except sqlite3.OperationalError as error:
        if _is_duplicate_safe_migration_error(error):
            return
        raise


def _ensure_schema_version_table(connection: sqlite3.Connection) -> None:
    """Ensure schema_version table exists with an initialized singleton row."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version INTEGER NOT NULL CHECK (version >= 0),
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    connection.execute(
        """
        INSERT INTO schema_version (id, version)
        VALUES (1, 0)
        ON CONFLICT(id) DO NOTHING;
        """
    )


def _get_current_schema_version(connection: sqlite3.Connection) -> int:
    """Fetch the current schema version number."""
    row = connection.execute("SELECT version FROM schema_version WHERE id = 1;").fetchone()
    if row is None:
        return 0
    return int(row["version"]) if isinstance(row, sqlite3.Row) else int(row[0])


def _set_schema_version(connection: sqlite3.Connection, version: int) -> None:
    """Persist schema version after a successful migration."""
    connection.execute(
        """
        UPDATE schema_version
        SET version = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = 1;
        """,
        (int(version),),
    )


def _load_migration_files() -> list[tuple[int, Path]]:
    """Return sorted (version, path) tuples for SQL migration files."""
    if not MIGRATIONS_DIR.exists():
        return []

    migrations: list[tuple[int, Path]] = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = MIGRATION_FILE_PATTERN.match(path.name)
        if match is None:
            continue
        migrations.append((int(match.group("version")), path))
    migrations.sort(key=lambda item: item[0])
    return migrations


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
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.execute("PRAGMA journal_mode = WAL;")
        connection.executescript(schema_sql)
        _ensure_schema_version_table(connection)

        current_version = _get_current_schema_version(connection)
        for version, migration_path in _load_migration_files():
            if version <= current_version:
                continue
            _apply_sql_migration_script(connection, migration_path)
            _set_schema_version(connection, version)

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
