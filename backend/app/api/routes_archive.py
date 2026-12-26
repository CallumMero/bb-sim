"""Completed-season archive API endpoints."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.app.database import get_connection
from backend.app.engine.story import build_story
from backend.app.models.event import EventType
from backend.app.viewing.cursor import hidden_season_ids

router = APIRouter(prefix="/api/archive", tags=["archive"])


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _safe_json_loads(payload: str | None, default: Any) -> Any:
    """Decode JSON text with a default fallback."""
    if payload is None or payload == "":
        return default
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return default


# The moments worth keeping: the week's big beats and what broke alliances.
_KEY_MOMENT_KINDS: frozenset[str] = frozenset(
    {
        EventType.COMPETITION.value,
        EventType.NOMINATION.value,
        EventType.VETO_CEREMONY.value,
        EventType.EVICTION.value,
        EventType.TWIST.value,
        EventType.BETRAYAL.value,
        EventType.ALLIANCE_FORMED.value,
        EventType.ALLIANCE_DISSOLVED.value,
        EventType.JURY_VOTE.value,
        EventType.FINALE.value,
    }
)


def _key_moments(connection: sqlite3.Connection, season_id: int) -> list[dict[str, Any]]:
    """Return one readable moment per event, in order.

    Read from `events` rather than the copy frozen in each appearance, which
    repeats an event once per person and only knows the week's row id.
    """
    beats = build_story(connection, season_id, through_event_id=None)
    first_week_event = next((beat["event_id"] for beat in beats if beat["week_number"] is not None), None)
    moments = []
    for beat in beats:
        if beat["kind"] not in _KEY_MOMENT_KINDS:
            continue
        if beat["week_number"] is not None:
            week_label = f"Week {beat['week_number']}"
        elif first_week_event is None or beat["event_id"] < first_week_event:
            week_label = "Pre-season"
        else:
            week_label = "Week unknown"
        moments.append({**beat, "week_label": week_label})
    return moments


@router.get("", status_code=status.HTTP_200_OK)
def list_archived_seasons() -> dict[str, Any]:
    """List completed seasons with summary metadata."""
    connection = get_connection(db_path=_db_path())
    try:
        season_rows = connection.execute(
            """
            SELECT id, name, houseguest_count, current_week, created_at, updated_at
            FROM seasons
            WHERE status = 'complete'
            ORDER BY id DESC;
            """
        ).fetchall()

        # A finished season stays out until its finale has been watched.
        hidden = hidden_season_ids(connection)
        payload: list[dict[str, Any]] = []
        for season_row in season_rows:
            season_id = int(season_row["id"])
            if season_id in hidden:
                continue
            winner_row = connection.execute(
                """
                SELECT h.id, h.name
                FROM houseguests h
                WHERE h.season_id = ? AND h.finish_position = 1
                LIMIT 1;
                """,
                (season_id,),
            ).fetchone()
            payload.append(
                {
                    "season_id": season_id,
                    "name": str(season_row["name"]),
                    "houseguest_count": int(season_row["houseguest_count"]),
                    "weeks_played": int(season_row["current_week"]),
                    "winner_id": int(winner_row["id"]) if winner_row is not None else None,
                    "winner_name": str(winner_row["name"]) if winner_row is not None else None,
                    "key_moment_count": len(_key_moments(connection, season_id)),
                    "created_at": season_row["created_at"],
                    "completed_at": season_row["updated_at"],
                }
            )
    finally:
        connection.close()
    return {"seasons": payload}


@router.get("/{season_id}", status_code=status.HTTP_200_OK)
def get_archive_season_detail(season_id: int) -> dict[str, Any]:
    """Return full archived-season detail for history browsing."""
    connection = get_connection(db_path=_db_path())
    try:
        season_row = connection.execute(
            """
            SELECT *
            FROM seasons
            WHERE id = ? AND status = 'complete';
            """,
            (season_id,),
        ).fetchone()
        if season_row is None or season_id in hidden_season_ids(connection):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Completed season {season_id} not found.",
            )

        standings = [
            dict(row)
            for row in connection.execute(
                """
                SELECT id, name, age, archetype, status, eviction_week, finish_position, global_houseguest_id
                FROM houseguests
                WHERE season_id = ?
                ORDER BY finish_position ASC, eviction_week DESC, id ASC;
                """,
                (season_id,),
            ).fetchall()
        ]

        alliance_rows = connection.execute(
            """
            SELECT *
            FROM alliances
            WHERE season_id = ?
            ORDER BY formation_week ASC, id ASC;
            """,
            (season_id,),
        ).fetchall()
        alliances: list[dict[str, Any]] = []
        for alliance_row in alliance_rows:
            member_rows = connection.execute(
                """
                SELECT am.houseguest_id, am.joined_week, am.left_week, am.role, h.name
                FROM alliance_members am
                INNER JOIN houseguests h ON h.id = am.houseguest_id
                WHERE am.alliance_id = ?
                ORDER BY am.joined_week ASC, am.houseguest_id ASC;
                """,
                (alliance_row["id"],),
            ).fetchall()
            alliances.append(
                {
                    **dict(alliance_row),
                    "members": [dict(member_row) for member_row in member_rows],
                }
            )

        relationship_rows = connection.execute(
            """
            SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust
            FROM relationships
            WHERE season_id = ?
            ORDER BY houseguest_a_id ASC, houseguest_b_id ASC;
            """,
            (season_id,),
        ).fetchall()
        final_relationships = [dict(row) for row in relationship_rows]

        return {
            "season": {
                "id": int(season_row["id"]),
                "name": str(season_row["name"]),
                "houseguest_count": int(season_row["houseguest_count"]),
                "current_week": int(season_row["current_week"]),
                "created_at": season_row["created_at"],
                "completed_at": season_row["updated_at"],
                "config": _safe_json_loads(season_row["config_json"], {}),
            },
            "standings": standings,
            "key_moments": _key_moments(connection, season_id),
            "alliances": alliances,
            "final_relationships": final_relationships,
        }
    finally:
        connection.close()


__all__ = ["router"]
