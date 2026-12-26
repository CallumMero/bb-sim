"""Database migration utilities for the Big Brother simulation."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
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


class MigrationBackupError(RuntimeError):
    """Raised when the safety copy fails; the database has not been migrated."""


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


def _split_sql_statements(sql_script: str) -> list[str]:
    """Split a script into single statements, respecting strings and comments."""
    statements: list[str] = []
    pending = ""
    for piece in sql_script.split(";"):
        pending += piece + ";"
        if sqlite3.complete_statement(pending):
            statements.append(pending.strip())
            pending = ""
    remainder = pending.removesuffix(";").strip()
    if remainder:  # A final statement without a semicolon, or trailing comments.
        statements.append(remainder)
    return statements


def _apply_migration(connection: sqlite3.Connection, version: int, migration_path: Path) -> None:
    """Apply one migration and its version stamp in a single transaction.

    An interruption leaves the database exactly at the previous version. A
    statement whose change is already present (a fresh schema, or a migration
    half-applied by an older release) is skipped; the statements after it still
    run. The connection must be in autocommit mode.
    """
    # Table rebuilds would cascade deletes, and this pragma is ignored inside a
    # transaction, so it has to be switched here rather than by the script.
    connection.execute("PRAGMA foreign_keys = OFF;")
    try:
        connection.execute("BEGIN IMMEDIATE;")
        try:
            violations_before = len(connection.execute("PRAGMA foreign_key_check;").fetchall())
            for statement in _split_sql_statements(migration_path.read_text(encoding="utf-8")):
                try:
                    connection.execute(statement)
                except sqlite3.OperationalError as error:
                    if not _is_duplicate_safe_migration_error(error):
                        raise
            if len(connection.execute("PRAGMA foreign_key_check;").fetchall()) > violations_before:
                raise sqlite3.IntegrityError(f"Migration {migration_path.name} left broken references.")
            _set_schema_version(connection, version)
            connection.execute("COMMIT;")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK;")
            raise
    finally:
        connection.execute("PRAGMA foreign_keys = ON;")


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


def _saved_schema_version(database_path: Path) -> int | None:
    """Return the stored schema version, or None when there is nothing to protect.

    Files that are missing, empty or hold no tables yet return None. A database
    from before version tracking returns 0.
    """
    if not database_path.is_file() or database_path.stat().st_size == 0:
        return None
    with closing(sqlite3.connect(database_path)) as connection:
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%';"
            )
        }
        if not tables:
            return None
        return _get_current_schema_version(connection) if "schema_version" in tables else 0


def _reserve_backup_path(database_path: Path, version: int) -> Path:
    """Create an empty, uniquely named backup file beside the database."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base_name = f"{database_path.stem}.pre-migration-v{version}-{stamp}"
    attempt = 1
    while True:
        suffix = "" if attempt == 1 else f"-{attempt}"
        candidate = database_path.with_name(f"{base_name}{suffix}.db")
        try:
            candidate.open("xb").close()  # Exclusive create: never overwrites.
        except FileExistsError:
            attempt += 1
            continue
        return candidate


def _backup_before_migration(database_path: Path, version: int) -> Path:
    """Write and check a consistent copy of the database; raise if that fails."""
    backup_path: Path | None = None
    try:
        backup_path = _reserve_backup_path(database_path, version)
        with (
            closing(sqlite3.connect(database_path)) as source,
            closing(sqlite3.connect(backup_path)) as target,
        ):
            source.backup(target)
            # The copy inherits WAL mode; make it one self-contained file.
            target.execute("PRAGMA journal_mode = DELETE;")
            check = target.execute("PRAGMA quick_check;").fetchone()
            if check is None or str(check[0]) != "ok":
                raise sqlite3.DatabaseError(f"backup failed its integrity check: {check}")
    except (sqlite3.Error, OSError) as error:
        if backup_path is not None:
            try:
                backup_path.unlink(missing_ok=True)
            except OSError:
                pass  # Report the original failure, not the cleanup.
        raise MigrationBackupError(
            f"Could not back up {database_path} before updating it, so nothing was changed. "
            f"Check free disk space and folder permissions, then try again. Cause: {error}"
        ) from error
    return backup_path


def _backup_if_migration_pending(database_path: Path) -> Path | None:
    """Back up an existing database when a newer migration is waiting."""
    current_version = _saved_schema_version(database_path)
    if current_version is None:
        return None
    if not any(version > current_version for version, _ in _load_migration_files()):
        return None
    return _backup_before_migration(database_path, current_version)


def init_database(db_path: str) -> None:
    """Initialize the SQLite database schema and indexes.

    Args:
        db_path: Target SQLite database path.

    Returns:
        None

    Side effects:
        Creates the database file and schema if they do not already exist.
        An existing database with pending migrations is first copied to
        `<name>.pre-migration-v<version>-<UTC time>.db` in the same folder.

    Raises:
        MigrationBackupError: The copy failed; the database was left unmigrated.
    """
    resolved_path = _resolve_path(db_path)
    schema_sql = _load_schema_sql()
    if db_path != ":memory:":
        _backup_if_migration_pending(resolved_path)

    with closing(sqlite3.connect(resolved_path, isolation_level=None)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.execute("PRAGMA journal_mode = WAL;")
        connection.executescript(schema_sql)
        _ensure_schema_version_table(connection)

        current_version = _get_current_schema_version(connection)
        for version, migration_path in _load_migration_files():
            if version <= current_version:
                continue
            _apply_migration(connection, version, migration_path)

        _create_required_indexes(connection)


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
