"""Houseguest REST endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from backend.app.api.season_access import season_view
from backend.app.engine.attributes import get_visible_attributes
from backend.app.models.houseguest import Houseguest
from backend.app.viewing.projection import SeasonView

router = APIRouter(prefix="/api/seasons/{season_id}/houseguests", tags=["houseguests"])


def _find_houseguest(view: SeasonView, houseguest_id: int) -> Houseguest:
    """Return one houseguest at the viewed moment, or raise 404."""
    for houseguest in view.houseguests():
        if houseguest.id == houseguest_id:
            return houseguest
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Houseguest {houseguest_id} not found.")


@router.get("", status_code=status.HTTP_200_OK)
def list_houseguests(
    season_id: int,
    mode: str = Query(default="tv_viewer", pattern="^(tv_viewer|feedster|production)$"),
) -> dict[str, Any]:
    """List all houseguests with visibility-filtered attributes."""
    with season_view(season_id) as view:
        houseguests = view.houseguests()
    payload: list[dict[str, Any]] = []
    for houseguest in houseguests:
        visible_attributes = get_visible_attributes(houseguest, viewer_mode=mode)
        payload.append(
            {
                "id": houseguest.id,
                "season_id": houseguest.season_id,
                "name": houseguest.name,
                "archetype": houseguest.archetype,
                "secondary_archetype": houseguest.secondary_archetype,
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
    with season_view(season_id) as view:
        houseguest = _find_houseguest(view, houseguest_id)
        return {
            "season_id": season_id,
            "houseguest": houseguest.model_dump(mode="json"),
            "relationships": [row for row in view.relationships() if row["houseguest_a_id"] == houseguest_id],
            "competition_record": [row for row in view.competitions() if row["winner_id"] == houseguest_id],
            "voting_history": [row for row in view.votes() if row["voter_id"] == houseguest_id],
        }


@router.get("/{houseguest_id}/attributes", status_code=status.HTTP_200_OK)
def get_houseguest_attributes(
    season_id: int,
    houseguest_id: int,
    mode: str = Query(default="production", pattern="^(tv_viewer|feedster|production)$"),
) -> dict[str, Any]:
    """Return visibility-filtered attributes for one houseguest."""
    with season_view(season_id) as view:
        houseguest = _find_houseguest(view, houseguest_id)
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
