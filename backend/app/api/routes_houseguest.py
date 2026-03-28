"""Houseguest REST endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from backend.app.database import get_connection
from backend.app.engine.attributes import get_visible_attributes
from backend.app.engine.season_manager import get_season_state
from backend.app.models.houseguest import Houseguest

router = APIRouter(prefix="/api/seasons/{season_id}/houseguests", tags=["houseguests"])


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _build_houseguest_lookup(season_id: int) -> dict[int, Houseguest]:
    """Return season houseguest lookup keyed by id."""
    try:
        state = get_season_state(season_id, db_path=_db_path())
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return {
        int(houseguest_data["id"]): Houseguest.model_validate(houseguest_data)
        for houseguest_data in state["houseguests"]
    }


@router.get("", status_code=status.HTTP_200_OK)
def list_houseguests(
    season_id: int,
    mode: str = Query(default="tv_viewer", pattern="^(tv_viewer|feedster|production)$"),
) -> dict[str, Any]:
    """List all houseguests with visibility-filtered attributes."""
    lookup = _build_houseguest_lookup(season_id)
    payload: list[dict[str, Any]] = []
    for houseguest in lookup.values():
        visible_attributes = get_visible_attributes(houseguest, viewer_mode=mode)
        payload.append(
            {
                "id": houseguest.id,
                "season_id": houseguest.season_id,
                "name": houseguest.name,
                "archetype": houseguest.archetype,
                "status": houseguest.status.value,
                "age": houseguest.age,
                "hometown": houseguest.hometown,
                "occupation": houseguest.occupation,
                "drift_total_delta": houseguest.drift_total_delta,
                "drift_total_magnitude": houseguest.drift_total_magnitude,
                "drift_last_week_magnitude": houseguest.drift_last_week_magnitude,
                "drift_last_week": houseguest.drift_last_week,
                "visible_attributes": {
                    attribute_name.value: {
                        "base_value": attribute.base_value,
                        "current_value": attribute.current_value,
                        "effective_value": attribute.effective_value,
                    }
                    for attribute_name, attribute in visible_attributes.items()
                },
            }
        )
    return {"season_id": season_id, "mode": mode, "houseguests": payload}


@router.get("/{houseguest_id}", status_code=status.HTTP_200_OK)
def get_houseguest_profile(season_id: int, houseguest_id: int) -> dict[str, Any]:
    """Return one houseguest profile with relationships, competition, and vote history."""
    lookup = _build_houseguest_lookup(season_id)
    houseguest = lookup.get(houseguest_id)
    if houseguest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Houseguest {houseguest_id} not found.")

    connection = get_connection(db_path=_db_path())
    try:
        relationship_rows = connection.execute(
            """
            SELECT *
            FROM relationships
            WHERE season_id = ? AND houseguest_a_id = ?
            ORDER BY houseguest_b_id ASC;
            """,
            (season_id, houseguest_id),
        ).fetchall()
        competition_rows = connection.execute(
            """
            SELECT c.*, w.week_number
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ? AND c.winner_id = ?
            ORDER BY w.week_number ASC, c.id ASC;
            """,
            (season_id, houseguest_id),
        ).fetchall()
        vote_rows = connection.execute(
            """
            SELECT v.*, w.week_number
            FROM votes v
            INNER JOIN weeks w ON w.id = v.week_id
            WHERE w.season_id = ? AND v.voter_id = ?
            ORDER BY w.week_number ASC, v.id ASC;
            """,
            (season_id, houseguest_id),
        ).fetchall()
    finally:
        connection.close()

    return {
        "season_id": season_id,
        "houseguest": houseguest.model_dump(mode="json"),
        "relationships": [dict(row) for row in relationship_rows],
        "competition_record": [dict(row) for row in competition_rows],
        "voting_history": [dict(row) for row in vote_rows],
    }


@router.get("/{houseguest_id}/attributes", status_code=status.HTTP_200_OK)
def get_houseguest_attributes(
    season_id: int,
    houseguest_id: int,
    mode: str = Query(default="production", pattern="^(tv_viewer|feedster|production)$"),
) -> dict[str, Any]:
    """Return visibility-filtered attributes for one houseguest."""
    lookup = _build_houseguest_lookup(season_id)
    houseguest = lookup.get(houseguest_id)
    if houseguest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Houseguest {houseguest_id} not found.")
    visible_attributes = get_visible_attributes(houseguest, viewer_mode=mode)
    return {
        "season_id": season_id,
        "houseguest_id": houseguest_id,
        "mode": mode,
        "attributes": {
            stat_name.value: {
                "base_value": attribute.base_value,
                "current_value": attribute.current_value,
                "effective_value": attribute.effective_value,
            }
            for stat_name, attribute in visible_attributes.items()
        },
    }


__all__ = ["router"]
