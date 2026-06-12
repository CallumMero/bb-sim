"""Persistent global roster API endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from backend.app.database import get_connection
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


def _build_case_insensitive_in_clause(column_name: str, values: set[str]) -> tuple[str, list[str]]:
    """Build LOWER(column) IN (?, ?, ...) SQL + bound params."""
    ordered = sorted(value.strip().lower() for value in values if value.strip())
    placeholders = ", ".join("?" for _ in ordered)
    return f"LOWER({column_name}) IN ({placeholders})", ordered


@router.get("", status_code=status.HTTP_200_OK)
def list_roster(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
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
        current_season_number = _resolve_current_season_number(connection)

        where_clauses: list[str] = []
        where_params: list[Any] = []
        age_expression = "(birth_age + (? - original_season_id))"

        if search_token is not None:
            where_clauses.append("LOWER(name) LIKE ?")
            where_params.append(f"%{search_token}%")
        if status_tokens is not None:
            clause, params = _build_case_insensitive_in_clause("status", status_tokens)
            where_clauses.append(clause)
            where_params.extend(params)
        if archetype_tokens is not None:
            clause, params = _build_case_insensitive_in_clause("archetype", archetype_tokens)
            where_clauses.append(clause)
            where_params.extend(params)
        if min_seasons_played is not None:
            where_clauses.append("seasons_played >= ?")
            where_params.append(int(min_seasons_played))
        if max_seasons_played is not None:
            where_clauses.append("seasons_played <= ?")
            where_params.append(int(max_seasons_played))
        if best_finish_max is not None:
            where_clauses.append("best_finish IS NOT NULL AND best_finish <= ?")
            where_params.append(int(best_finish_max))
        if best_finish_min is not None:
            where_clauses.append("best_finish IS NOT NULL AND best_finish >= ?")
            where_params.append(int(best_finish_min))
        if age_min is not None:
            where_clauses.append(f"{age_expression} >= ?")
            where_params.extend([current_season_number, int(age_min)])
        if age_max is not None:
            where_clauses.append(f"{age_expression} <= ?")
            where_params.extend([current_season_number, int(age_max)])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total_row = connection.execute(
            f"""
            SELECT COUNT(*) AS c
            FROM global_houseguests
            {where_sql};
            """,
            tuple(where_params),
        ).fetchone()
        total = int(total_row["c"]) if total_row is not None else 0

        offset = (page - 1) * page_size
        rows = connection.execute(
            f"""
            SELECT *,
                   (birth_age + (? - original_season_id)) AS current_age
            FROM global_houseguests
            {where_sql}
            ORDER BY id ASC
            LIMIT ? OFFSET ?;
            """,
            (
                current_season_number,
                *where_params,
                int(page_size),
                int(offset),
            ),
        ).fetchall()
    finally:
        connection.close()

    items: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["current_age"] = int(item.get("current_age", 0))
        item["is_draftable"] = str(item["status"]) == "available"
        items.append(item)

    return {
        "items": items,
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
