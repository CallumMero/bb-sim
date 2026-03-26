"""Relationship and alliance REST endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.app.database import get_connection

router = APIRouter(prefix="/api/seasons/{season_id}", tags=["relationships"])


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _assert_season_exists(season_id: int) -> None:
    """Raise 404 when season id is unknown."""
    connection = get_connection(db_path=_db_path())
    try:
        row = connection.execute("SELECT id FROM seasons WHERE id = ?;", (season_id,)).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")


@router.get("/relationships", status_code=status.HTTP_200_OK)
def get_relationships(season_id: int) -> dict[str, Any]:
    """Return all directed relationships for a season."""
    _assert_season_exists(season_id)
    connection = get_connection(db_path=_db_path())
    try:
        rows = connection.execute(
            """
            SELECT r.*, source.name AS source_name, target.name AS target_name
            FROM relationships r
            INNER JOIN houseguests source ON source.id = r.houseguest_a_id
            INNER JOIN houseguests target ON target.id = r.houseguest_b_id
            WHERE r.season_id = ?
            ORDER BY r.houseguest_a_id ASC, r.houseguest_b_id ASC;
            """,
            (season_id,),
        ).fetchall()
    finally:
        connection.close()
    return {"season_id": season_id, "relationships": [dict(row) for row in rows]}


@router.get("/relationships/{houseguest_id}", status_code=status.HTTP_200_OK)
def get_houseguest_relationships(season_id: int, houseguest_id: int) -> dict[str, Any]:
    """Return all outgoing relationships for one houseguest."""
    _assert_season_exists(season_id)
    connection = get_connection(db_path=_db_path())
    try:
        houseguest_row = connection.execute(
            "SELECT id FROM houseguests WHERE id = ? AND season_id = ?;",
            (houseguest_id, season_id),
        ).fetchone()
        if houseguest_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Houseguest {houseguest_id} not found in season {season_id}.",
            )
        rows = connection.execute(
            """
            SELECT r.*, target.name AS target_name
            FROM relationships r
            INNER JOIN houseguests target ON target.id = r.houseguest_b_id
            WHERE r.season_id = ? AND r.houseguest_a_id = ?
            ORDER BY r.houseguest_b_id ASC;
            """,
            (season_id, houseguest_id),
        ).fetchall()
    finally:
        connection.close()
    return {"season_id": season_id, "houseguest_id": houseguest_id, "relationships": [dict(row) for row in rows]}


@router.get("/alliances", status_code=status.HTTP_200_OK)
def get_alliances(season_id: int) -> dict[str, Any]:
    """Return active and dissolved alliances with members."""
    _assert_season_exists(season_id)
    connection = get_connection(db_path=_db_path())
    try:
        alliance_rows = connection.execute(
            "SELECT * FROM alliances WHERE season_id = ? ORDER BY formation_week ASC, id ASC;",
            (season_id,),
        ).fetchall()
        payload: list[dict[str, Any]] = []
        for alliance_row in alliance_rows:
            member_rows = connection.execute(
                """
                SELECT am.*, h.name
                FROM alliance_members am
                INNER JOIN houseguests h ON h.id = am.houseguest_id
                WHERE am.alliance_id = ?
                ORDER BY am.joined_week ASC, am.id ASC;
                """,
                (alliance_row["id"],),
            ).fetchall()
            item = dict(alliance_row)
            item["members"] = [dict(member_row) for member_row in member_rows]
            payload.append(item)
    finally:
        connection.close()
    return {"season_id": season_id, "alliances": payload}


__all__ = ["router"]
