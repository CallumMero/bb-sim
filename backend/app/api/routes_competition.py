"""Competition REST endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.app.api.season_access import season_view

router = APIRouter(prefix="/api/seasons/{season_id}/competitions", tags=["competitions"])


@router.get("", status_code=status.HTTP_200_OK)
def list_competitions(season_id: int) -> dict[str, Any]:
    """Return revealed competitions with their odds and entries."""
    with season_view(season_id) as view:
        return {"season_id": season_id, "competitions": view.competitions()}


@router.get("/{competition_id}", status_code=status.HTTP_200_OK)
def get_competition(season_id: int, competition_id: int) -> dict[str, Any]:
    """Return one revealed competition."""
    with season_view(season_id) as view:
        competition = next((row for row in view.competitions() if row["id"] == competition_id), None)
    if competition is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Competition {competition_id} not found for season {season_id}.",
        )
    return {**competition, "season_id": season_id}


__all__ = ["router"]
