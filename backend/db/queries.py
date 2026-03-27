"""Query helpers for core Section 3 database operations."""

from __future__ import annotations

import sqlite3
from typing import Any


class QueryExecutionError(RuntimeError):
    """Raised when a database query fails with contextual details."""


def _execute(
    connection: sqlite3.Connection, query: str, parameters: tuple[Any, ...] = ()
) -> sqlite3.Cursor:
    """Execute a parameterized SQL statement and return its cursor."""
    try:
        return connection.execute(query, parameters)
    except sqlite3.Error as error:
        raise QueryExecutionError(f"Database query failed: {query} | params={parameters}") from error


def insert_season(
    connection: sqlite3.Connection,
    name: str,
    status: str,
    houseguest_count: int,
    config_json: str = "{}",
    current_week: int = 0,
    rng_seed: int | None = None,
) -> int:
    """Insert a season and return its primary key."""
    cursor = _execute(
        connection,
        """
        INSERT INTO seasons (name, status, houseguest_count, current_week, config_json, rng_seed)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (name, status, houseguest_count, current_week, config_json, rng_seed),
    )
    return int(cursor.lastrowid)


def get_season(connection: sqlite3.Connection, season_id: int) -> sqlite3.Row | None:
    """Fetch a single season row by id."""
    cursor = _execute(connection, "SELECT * FROM seasons WHERE id = ?;", (season_id,))
    return cursor.fetchone()


def insert_houseguest(
    connection: sqlite3.Connection,
    season_id: int,
    name: str,
    age: int,
    hometown: str,
    occupation: str,
    archetype: str,
    status: str = "active",
    eviction_week: int | None = None,
    finish_position: int | None = None,
    global_houseguest_id: int | None = None,
) -> int:
    """Insert a houseguest and return its primary key."""
    cursor = _execute(
        connection,
        """
        INSERT INTO houseguests (
            season_id,
            global_houseguest_id,
            name,
            age,
            hometown,
            occupation,
            archetype,
            status,
            eviction_week,
            finish_position
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            season_id,
            global_houseguest_id,
            name,
            age,
            hometown,
            occupation,
            archetype,
            status,
            eviction_week,
            finish_position,
        ),
    )
    return int(cursor.lastrowid)


def get_houseguest(connection: sqlite3.Connection, houseguest_id: int) -> sqlite3.Row | None:
    """Fetch a single houseguest row by id."""
    cursor = _execute(connection, "SELECT * FROM houseguests WHERE id = ?;", (houseguest_id,))
    return cursor.fetchone()


def get_houseguests_by_season(connection: sqlite3.Connection, season_id: int) -> list[sqlite3.Row]:
    """Fetch all houseguests for a season."""
    cursor = _execute(
        connection,
        "SELECT * FROM houseguests WHERE season_id = ? ORDER BY id ASC;",
        (season_id,),
    )
    return list(cursor.fetchall())


def insert_attribute(
    connection: sqlite3.Connection,
    houseguest_id: int,
    stat_name: str,
    base_value: int,
    current_value: float,
) -> int:
    """Insert an attribute row and return its primary key."""
    cursor = _execute(
        connection,
        """
        INSERT INTO attributes (houseguest_id, stat_name, base_value, current_value)
        VALUES (?, ?, ?, ?);
        """,
        (houseguest_id, stat_name, base_value, current_value),
    )
    return int(cursor.lastrowid)


def get_attributes_by_houseguest(
    connection: sqlite3.Connection, houseguest_id: int
) -> list[sqlite3.Row]:
    """Fetch all attribute rows for one houseguest."""
    cursor = _execute(
        connection,
        """
        SELECT * FROM attributes
        WHERE houseguest_id = ?
        ORDER BY stat_name ASC;
        """,
        (houseguest_id,),
    )
    return list(cursor.fetchall())


def update_attribute(
    connection: sqlite3.Connection, houseguest_id: int, stat_name: str, current_value: float
) -> int:
    """Update one attribute current value and return affected row count."""
    cursor = _execute(
        connection,
        """
        UPDATE attributes
        SET current_value = ?
        WHERE houseguest_id = ? AND stat_name = ?;
        """,
        (current_value, houseguest_id, stat_name),
    )
    return int(cursor.rowcount)


def insert_relationship(
    connection: sqlite3.Connection,
    season_id: int,
    houseguest_a_id: int,
    houseguest_b_id: int,
    personal_affinity: float = 0.0,
    strategic_assessment: float = 0.0,
    trust: float = 0.0,
) -> int:
    """Insert a directed relationship row and return its primary key."""
    cursor = _execute(
        connection,
        """
        INSERT INTO relationships (
            season_id, houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust
        )
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (
            season_id,
            houseguest_a_id,
            houseguest_b_id,
            personal_affinity,
            strategic_assessment,
            trust,
        ),
    )
    return int(cursor.lastrowid)


def get_relationship(
    connection: sqlite3.Connection, houseguest_a_id: int, houseguest_b_id: int
) -> sqlite3.Row | None:
    """Fetch a directed relationship row by pair id."""
    cursor = _execute(
        connection,
        """
        SELECT * FROM relationships
        WHERE houseguest_a_id = ? AND houseguest_b_id = ?;
        """,
        (houseguest_a_id, houseguest_b_id),
    )
    return cursor.fetchone()


def get_relationships_by_houseguest(
    connection: sqlite3.Connection, houseguest_id: int
) -> list[sqlite3.Row]:
    """Fetch all relationships where the houseguest is the source."""
    cursor = _execute(
        connection,
        """
        SELECT * FROM relationships
        WHERE houseguest_a_id = ?
        ORDER BY houseguest_b_id ASC;
        """,
        (houseguest_id,),
    )
    return list(cursor.fetchall())


def update_relationship(
    connection: sqlite3.Connection,
    houseguest_a_id: int,
    houseguest_b_id: int,
    personal_affinity: float,
    strategic_assessment: float,
    trust: float,
) -> int:
    """Update relationship scales and return affected row count."""
    cursor = _execute(
        connection,
        """
        UPDATE relationships
        SET personal_affinity = ?,
            strategic_assessment = ?,
            trust = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE houseguest_a_id = ? AND houseguest_b_id = ?;
        """,
        (personal_affinity, strategic_assessment, trust, houseguest_a_id, houseguest_b_id),
    )
    return int(cursor.rowcount)


def insert_event(
    connection: sqlite3.Connection,
    season_id: int,
    week_id: int | None,
    day_number: int,
    event_type: str,
    description: str,
    involved_houseguests_json: str = "[]",
    data_json: str = "{}",
) -> int:
    """Insert an event row and return its primary key."""
    cursor = _execute(
        connection,
        """
        INSERT INTO events (
            season_id, week_id, day_number, event_type, description, involved_houseguests_json, data_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (
            season_id,
            week_id,
            day_number,
            event_type,
            description,
            involved_houseguests_json,
            data_json,
        ),
    )
    return int(cursor.lastrowid)


def get_events_by_week(connection: sqlite3.Connection, week_id: int) -> list[sqlite3.Row]:
    """Fetch all events for a week sorted by creation order."""
    cursor = _execute(
        connection,
        """
        SELECT * FROM events
        WHERE week_id = ?
        ORDER BY created_at ASC, id ASC;
        """,
        (week_id,),
    )
    return list(cursor.fetchall())
