"""Relationship and alliance REST endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.app.api.season_access import season_view

router = APIRouter(prefix="/api/seasons/{season_id}", tags=["relationships"])


@router.get("/relationships", status_code=status.HTTP_200_OK)
def get_relationships(season_id: int) -> dict[str, Any]:
    """Return all directed relationships at the viewed moment."""
    with season_view(season_id) as view:
        return {"season_id": season_id, "relationships": view.relationships()}


@router.get("/relationships/{houseguest_id}", status_code=status.HTTP_200_OK)
def get_houseguest_relationships(season_id: int, houseguest_id: int) -> dict[str, Any]:
    """Return one houseguest's outgoing relationships at the viewed moment."""
    with season_view(season_id) as view:
        if not any(houseguest.id == houseguest_id for houseguest in view.houseguests()):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Houseguest {houseguest_id} not found in season {season_id}.",
            )
        rows = [row for row in view.relationships() if row["houseguest_a_id"] == houseguest_id]
    return {"season_id": season_id, "houseguest_id": houseguest_id, "relationships": rows}


@router.get("/alliances", status_code=status.HTTP_200_OK)
def get_alliances(season_id: int) -> dict[str, Any]:
    """Return alliances formed so far, with members, at the viewed moment."""
    with season_view(season_id) as view:
        return {"season_id": season_id, "alliances": view.alliances()}


__all__ = ["router"]
