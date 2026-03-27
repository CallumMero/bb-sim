"""Completed-season archive API endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.app.database import get_connection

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

        payload: list[dict[str, Any]] = []
        for season_row in season_rows:
            season_id = int(season_row["id"])
            winner_row = connection.execute(
                """
                SELECT h.id, h.name
                FROM houseguests h
                WHERE h.season_id = ? AND h.finish_position = 1
                LIMIT 1;
                """,
                (season_id,),
            ).fetchone()
            key_moment_rows = connection.execute(
                """
                SELECT key_moments_json
                FROM season_appearances
                WHERE season_id = ?;
                """,
                (season_id,),
            ).fetchall()
            key_moment_count = 0
            for row in key_moment_rows:
                moments = _safe_json_loads(row["key_moments_json"], [])
                if isinstance(moments, list):
                    key_moment_count += len(moments)

            payload.append(
                {
                    "season_id": season_id,
                    "name": str(season_row["name"]),
                    "houseguest_count": int(season_row["houseguest_count"]),
                    "weeks_played": int(season_row["current_week"]),
                    "winner_id": int(winner_row["id"]) if winner_row is not None else None,
                    "winner_name": str(winner_row["name"]) if winner_row is not None else None,
                    "key_moment_count": key_moment_count,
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
        if season_row is None:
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

        key_moment_rows = connection.execute(
            """
            SELECT sa.global_houseguest_id, gh.name, sa.key_moments_json
            FROM season_appearances sa
            INNER JOIN global_houseguests gh ON gh.id = sa.global_houseguest_id
            WHERE sa.season_id = ?;
            """,
            (season_id,),
        ).fetchall()
        key_moments: list[dict[str, Any]] = []
        for row in key_moment_rows:
            moments = _safe_json_loads(row["key_moments_json"], [])
            if not isinstance(moments, list):
                continue
            for moment in moments:
                if not isinstance(moment, dict):
                    continue
                key_moments.append(
                    {
                        "global_houseguest_id": int(row["global_houseguest_id"]),
                        "houseguest_name": str(row["name"]),
                        **moment,
                    }
                )
        key_moments.sort(key=lambda item: (int(item.get("week_id") or 0), int(item.get("day_number") or 0)))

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
            "key_moments": key_moments,
            "alliances": alliances,
            "final_relationships": final_relationships,
        }
    finally:
        connection.close()


__all__ = ["router"]
