"""Persistent reveal position: one per season, measured in `events.id`."""

from __future__ import annotations

from dataclasses import dataclass
import sqlite3


@dataclass(frozen=True)
class Cursor:
    """Everything up to and including `event_id` has been revealed."""

    event_id: int = 0
    revision: int = 0


def get_cursor(connection: sqlite3.Connection, season_id: int) -> Cursor:
    """Return the season's cursor; no stored row means nothing is revealed."""
    row = connection.execute(
        "SELECT event_id, revision FROM viewer_cursors WHERE season_id = ?;",
        (season_id,),
    ).fetchone()
    return Cursor() if row is None else Cursor(event_id=int(row["event_id"]), revision=int(row["revision"]))


def set_cursor(connection: sqlite3.Connection, season_id: int, event_id: int) -> Cursor:
    """Store a new position in the caller's transaction and bump the revision."""
    connection.execute(
        """
        INSERT INTO viewer_cursors (season_id, event_id, revision)
        VALUES (?, ?, 1)
        ON CONFLICT(season_id) DO UPDATE SET
            event_id = excluded.event_id,
            revision = viewer_cursors.revision + 1,
            updated_at = CURRENT_TIMESTAMP;
        """,
        (season_id, event_id),
    )
    return get_cursor(connection, season_id)


def hidden_season_ids(connection: sqlite3.Connection) -> set[int]:
    """Return completed seasons whose finale the viewer has not reached yet."""
    rows = connection.execute(
        """
        SELECT s.id
        FROM seasons s
        LEFT JOIN viewer_cursors c ON c.season_id = s.id
        WHERE s.status = 'complete'
          AND EXISTS (
              SELECT 1 FROM events e
              WHERE e.season_id = s.id AND e.event_type = 'finale' AND e.id > COALESCE(c.event_id, 0)
          );
        """
    ).fetchall()
    return {int(row["id"]) for row in rows}


__all__ = ["Cursor", "get_cursor", "hidden_season_ids", "set_cursor"]
