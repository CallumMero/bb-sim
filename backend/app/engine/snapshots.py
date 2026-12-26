"""Weekly snapshots: raw season tables, written and restored exactly.

Weeks, events, votes, competitions, narration and the drift log are append-only,
so rewinding deletes their later rows. Everything a week changes in place is
captured here and put back row for row, with its original ids.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.app.engine.rules import rules_for_config
from backend.app.viewing.cursor import set_cursor

SNAPSHOT_FORMAT_VERSION: int = 2


class IncompatibleSnapshotError(ValueError):
    """The restore point was saved in a format that cannot be restored faithfully."""


class CompletedSeasonRewindError(ValueError):
    """The season is over and its results are already part of the universe."""


# Season-local tables and how to find one season's rows. Season ids are bound once.
_SEASON_TABLE_QUERIES: dict[str, str] = {
    "seasons": "SELECT * FROM seasons WHERE id = ?;",
    "houseguests": "SELECT * FROM houseguests WHERE season_id = ? ORDER BY id;",
    "attributes": (
        "SELECT a.* FROM attributes a INNER JOIN houseguests h ON h.id = a.houseguest_id "
        "WHERE h.season_id = ? ORDER BY a.id;"
    ),
    "relationships": "SELECT * FROM relationships WHERE season_id = ? ORDER BY id;",
    "alliances": "SELECT * FROM alliances WHERE season_id = ? ORDER BY id;",
    "alliance_members": (
        "SELECT am.* FROM alliance_members am INNER JOIN alliances a ON a.id = am.alliance_id "
        "WHERE a.season_id = ? ORDER BY am.id;"
    ),
    "modifiers": (
        "SELECT m.* FROM modifiers m INNER JOIN houseguests h ON h.id = m.houseguest_id "
        "WHERE h.season_id = ? ORDER BY m.id;"
    ),
    "jury_respect": "SELECT * FROM jury_respect WHERE season_id = ? ORDER BY id;",
    "jury_bitterness": "SELECT * FROM jury_bitterness WHERE season_id = ? ORDER BY id;",
}


def last_event_id(connection: sqlite3.Connection, season_id: int) -> int:
    """Return the season's newest event id, or 0 before any event."""
    row = connection.execute(
        "SELECT COALESCE(MAX(id), 0) AS last_id FROM events WHERE season_id = ?;",
        (season_id,),
    ).fetchone()
    return int(row["last_id"])


def capture_season_tables(connection: sqlite3.Connection, season_id: int) -> dict[str, list[dict[str, Any]]]:
    """Return raw rows of every season-local state table."""
    return {
        table: [dict(row) for row in connection.execute(query, (season_id,)).fetchall()]
        for table, query in _SEASON_TABLE_QUERIES.items()
    }


def write_snapshot(connection: sqlite3.Connection, season_id: int, week_number: int) -> int:
    """Capture the season as it is now, in the caller's transaction."""
    tables = capture_season_tables(connection, season_id)
    if not tables["seasons"]:
        raise ValueError(f"Season id {season_id} not found.")
    boundary = last_event_id(connection, season_id)
    payload = {
        "format_version": SNAPSHOT_FORMAT_VERSION,
        "schema_version": int(
            connection.execute("SELECT version FROM schema_version WHERE id = 1;").fetchone()["version"]
        ),
        "rules_version": rules_for_config(json.loads(tables["seasons"][0]["config_json"] or "{}")).version,
        "season_id": season_id,
        "week_number": week_number,
        "last_event_id": boundary,
        "tables": tables,
    }
    row = connection.execute(
        """
        INSERT INTO snapshots (season_id, week_number, snapshot_blob, format_version, last_event_id)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(season_id, week_number) DO UPDATE SET
            snapshot_blob = excluded.snapshot_blob,
            format_version = excluded.format_version,
            last_event_id = excluded.last_event_id,
            created_at = CURRENT_TIMESTAMP
        RETURNING id;
        """,
        (season_id, week_number, json.dumps(payload).encode("utf-8"), SNAPSHOT_FORMAT_VERSION, boundary),
    ).fetchone()
    return int(row["id"])


def load_snapshot_tables(
    connection: sqlite3.Connection,
    season_id: int,
    week_number: int,
) -> dict[str, Any] | None:
    """Return the snapshot payload for a week (0 = before week 1).

    None means there is no snapshot, or it is in the older, incomplete format.
    """
    row = connection.execute(
        "SELECT snapshot_blob, format_version FROM snapshots WHERE season_id = ? AND week_number = ?;",
        (season_id, week_number),
    ).fetchone()
    if row is None or int(row["format_version"]) != SNAPSHOT_FORMAT_VERSION:
        return None
    return json.loads(row["snapshot_blob"])


def _insert_rows(connection: sqlite3.Connection, table: str, rows: list[dict[str, Any]]) -> None:
    """Insert raw rows into one of the known snapshot tables."""
    if not rows:
        return
    columns = list(rows[0])
    connection.executemany(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)});",
        [tuple(row[column] for column in columns) for row in rows],
    )


def restore_season(connection: sqlite3.Connection, season_id: int, week_number: int) -> None:
    """Return a season to the end of a week, in the caller's transaction."""
    season_row = connection.execute("SELECT status FROM seasons WHERE id = ?;", (season_id,)).fetchone()
    if season_row is None:
        raise ValueError(f"Season id {season_id} not found.")
    if str(season_row["status"]) == "complete":
        raise CompletedSeasonRewindError(
            "This season is finished and its results are part of your universe's history, so it can't be rewound. "
            "You can still look back through every week."
        )
    if connection.execute(
        "SELECT 1 FROM snapshots WHERE season_id = ? AND week_number = ?;", (season_id, week_number)
    ).fetchone() is None:
        raise ValueError(f"Snapshot for season {season_id} week {week_number} not found.")
    snapshot = load_snapshot_tables(connection, season_id, week_number)
    if snapshot is None:
        raise IncompatibleSnapshotError(
            f"The restore point for week {week_number} was saved by an older version that did not record "
            "temporary effects or jury feelings, so rewinding to it would change your season. "
            "New restore points are created as you play."
        )

    boundary = int(snapshot["last_event_id"])
    tables = snapshot["tables"]
    future_weeks = "SELECT id FROM weeks WHERE season_id = ? AND week_number > ?"
    connection.execute(
        f"""
        DELETE FROM narrative_log
        WHERE event_id IN (SELECT id FROM events WHERE season_id = ? AND id > ?)
           OR week_id IN ({future_weeks});
        """,
        (season_id, boundary, season_id, week_number),
    )
    # Current-state tables go first: some of their rows point at later events.
    for table in ("modifiers", "attributes"):
        connection.execute(
            f"DELETE FROM {table} WHERE houseguest_id IN (SELECT id FROM houseguests WHERE season_id = ?);",
            (season_id,),
        )
    for table in ("alliances", "relationships", "jury_respect", "jury_bitterness", "jury_votes"):
        connection.execute(f"DELETE FROM {table} WHERE season_id = ?;", (season_id,))
    connection.execute("DELETE FROM events WHERE season_id = ? AND id > ?;", (season_id, boundary))
    # Votes, competitions, their entries and the drift log follow their week.
    connection.execute("DELETE FROM weeks WHERE season_id = ? AND week_number > ?;", (season_id, week_number))
    connection.execute("DELETE FROM snapshots WHERE season_id = ? AND week_number > ?;", (season_id, week_number))

    saved_season = tables["seasons"][0]
    connection.execute(
        """
        UPDATE seasons
        SET status = ?, current_week = ?, config_json = ?, rng_seed = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?;
        """,
        (
            saved_season["status"],
            saved_season["current_week"],
            saved_season["config_json"],
            saved_season["rng_seed"],
            season_id,
        ),
    )
    # Updated in place: deleting a houseguest would cascade through their history.
    for row in tables["houseguests"]:
        columns = [column for column in row if column != "id"]
        connection.execute(
            f"UPDATE houseguests SET {', '.join(f'{column} = ?' for column in columns)} WHERE id = ?;",
            (*(row[column] for column in columns), row["id"]),
        )
    for table in (
        "attributes", "relationships", "alliances", "alliance_members", "modifiers", "jury_respect", "jury_bitterness"
    ):
        _insert_rows(connection, table, tables[table])

    # The restored week counts as seen; nothing after it exists any more.
    set_cursor(connection, season_id, boundary)


__all__ = [
    "CompletedSeasonRewindError",
    "IncompatibleSnapshotError",
    "SNAPSHOT_FORMAT_VERSION",
    "capture_season_tables",
    "last_event_id",
    "load_snapshot_tables",
    "restore_season",
    "write_snapshot",
]
