"""Persistent global roster API endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from backend.app.database import get_connection
from backend.app.engine.aging import get_current_age
from backend.app.engine.roster import get_houseguest_history

router = APIRouter(prefix="/api/roster", tags=["roster"])


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _parse_csv_filter(raw_value: str | None) -> set[str] | None:
    """Parse a comma-separated filter string into a lowercase token set."""
    if raw_value is None:
        return None
    tokens = {token.strip().lower() for token in raw_value.split(",") if token.strip()}
    return tokens or None


def _resolve_current_season_number(connection) -> int:
    """Resolve current universe season for age calculations."""
    active_row = connection.execute(
        """
        SELECT MAX(id) AS max_active_id
        FROM seasons
        WHERE status IN ('setup', 'active');
        """
    ).fetchone()
    if active_row is not None and active_row["max_active_id"] is not None:
        return int(active_row["max_active_id"])

    complete_row = connection.execute(
        """
        SELECT MAX(id) AS max_complete_id
        FROM seasons
        WHERE status = 'complete';
        """
    ).fetchone()
    if complete_row is not None and complete_row["max_complete_id"] is not None:
        return int(complete_row["max_complete_id"]) + 1
    return 1


@router.get("", status_code=status.HTTP_200_OK)
def list_roster(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    archetype: str | None = Query(default=None),
    age_min: int | None = Query(default=None, ge=0),
    age_max: int | None = Query(default=None, ge=0),
    min_seasons_played: int | None = Query(default=None, ge=0),
    max_seasons_played: int | None = Query(default=None, ge=0),
    best_finish_max: int | None = Query(default=None, ge=1),
    best_finish_min: int | None = Query(default=None, ge=1),
) -> dict[str, Any]:
    """Return paginated persistent roster entries with flexible filters."""
    status_tokens = _parse_csv_filter(status_filter)
    archetype_tokens = _parse_csv_filter(archetype)
    search_token = search.strip().lower() if search is not None and search.strip() else None

    connection = get_connection(db_path=_db_path())
    try:
        rows = connection.execute(
            """
            SELECT *
            FROM global_houseguests
            ORDER BY id ASC;
            """
        ).fetchall()
        current_season_number = _resolve_current_season_number(connection)
    finally:
        connection.close()

    filtered: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["current_age"] = get_current_age(row, current_season_number)
        item["is_draftable"] = str(item["status"]) == "available"

        if search_token is not None and search_token not in str(item["name"]).lower():
            continue
        if status_tokens is not None and str(item["status"]).lower() not in status_tokens:
            continue
        if archetype_tokens is not None and str(item["archetype"]).lower() not in archetype_tokens:
            continue
        if age_min is not None and int(item["current_age"]) < int(age_min):
            continue
        if age_max is not None and int(item["current_age"]) > int(age_max):
            continue

        seasons_played = int(item.get("seasons_played", 0))
        if min_seasons_played is not None and seasons_played < int(min_seasons_played):
            continue
        if max_seasons_played is not None and seasons_played > int(max_seasons_played):
            continue

        best_finish = item.get("best_finish")
        if best_finish_max is not None and (best_finish is None or int(best_finish) > int(best_finish_max)):
            continue
        if best_finish_min is not None and (best_finish is None or int(best_finish) < int(best_finish_min)):
            continue

        filtered.append(item)

    total = len(filtered)
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "items": filtered[start:end],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, ((total + page_size - 1) // page_size)),
    }


@router.get("/{global_id}", status_code=status.HTTP_200_OK)
def get_roster_profile(global_id: int) -> dict[str, Any]:
    """Return one persistent roster profile with cross-season history."""
    try:
        profile = get_houseguest_history(global_id, db_path=_db_path())
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    global_payload = profile.get("global_houseguest", {})
    if isinstance(global_payload, dict):
        global_payload["is_draftable"] = str(global_payload.get("status")) == "available"
    return profile


__all__ = ["router"]
