"""Competition REST endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.app.database import get_connection

router = APIRouter(prefix="/api/seasons/{season_id}/competitions", tags=["competitions"])


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _safe_json_loads(payload: str | None) -> list[dict[str, Any]]:
    """Decode a JSON payload into list form with a safe fallback."""
    if payload is None or payload == "":
        return []
    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError:
        return []
    return decoded if isinstance(decoded, list) else []


@router.get("", status_code=status.HTTP_200_OK)
def list_competitions(season_id: int) -> dict[str, Any]:
    """Return all competition rows for a season with probability distributions."""
    connection = get_connection(db_path=_db_path())
    try:
        season_row = connection.execute("SELECT id FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        if season_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")
        rows = connection.execute(
            """
            SELECT c.*, w.week_number
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?
            ORDER BY w.week_number ASC, c.id ASC;
            """,
            (season_id,),
        ).fetchall()
        payload = []
        for row in rows:
            item = dict(row)
            item["probability_distribution"] = _safe_json_loads(item.pop("probability_distribution_json"))
            entry_rows = connection.execute(
                """
                SELECT ce.*, h.name
                FROM competition_entries ce
                INNER JOIN houseguests h ON h.id = ce.houseguest_id
                WHERE ce.competition_id = ?
                ORDER BY ce.final_rank ASC;
                """,
                (item["id"],),
            ).fetchall()
            item["entries"] = [dict(entry_row) for entry_row in entry_rows]
            payload.append(item)
    finally:
        connection.close()
    return {"season_id": season_id, "competitions": payload}


@router.get("/{competition_id}", status_code=status.HTTP_200_OK)
def get_competition(season_id: int, competition_id: int) -> dict[str, Any]:
    """Return one competition with detailed competitor entries."""
    connection = get_connection(db_path=_db_path())
    try:
        competition_row = connection.execute(
            """
            SELECT c.*, w.week_number, w.season_id
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE c.id = ?;
            """,
            (competition_id,),
        ).fetchone()
        if competition_row is None or int(competition_row["season_id"]) != season_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Competition {competition_id} not found for season {season_id}.",
            )
        entry_rows = connection.execute(
            """
            SELECT ce.*, h.name
            FROM competition_entries ce
            INNER JOIN houseguests h ON h.id = ce.houseguest_id
            WHERE ce.competition_id = ?
            ORDER BY ce.final_rank ASC;
            """,
            (competition_id,),
        ).fetchall()
    finally:
        connection.close()

    payload = dict(competition_row)
    payload["probability_distribution"] = _safe_json_loads(payload.pop("probability_distribution_json"))
    payload["entries"] = [dict(row) for row in entry_rows]
    return payload


__all__ = ["router"]
