"""Producer control endpoints for manual simulation intervention."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.app.api.security import verify_producer_key
from backend.app.database import get_connection, transaction
from backend.app.engine.modifiers import apply_modifier
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.db.queries import insert_event

router = APIRouter(
    prefix="/api/seasons/{season_id}/producer",
    tags=["producer"],
    dependencies=[Depends(verify_producer_key)],
)
logger = logging.getLogger(__name__)


class InjectTwistRequest(BaseModel):
    """Producer request for injecting a twist."""

    twist_type: str = Field(min_length=1)
    target_week: int = Field(ge=1)
    params: dict[str, Any] = Field(default_factory=dict)


class ModifyAttributeRequest(BaseModel):
    """Producer request for editing a houseguest attribute."""

    houseguest_id: int = Field(gt=0)
    stat_name: str = Field(min_length=1)
    new_value: float = Field(ge=1, le=100)
    update_base: bool = False


class ForceNominationRequest(BaseModel):
    """Producer request for overriding nominations."""

    week_number: int | None = None
    hoh_id: int = Field(gt=0)
    nominee_1_id: int = Field(gt=0)
    nominee_2_id: int = Field(gt=0)


class TriggerEventRequest(BaseModel):
    """Producer request for forcing a custom event."""

    event_type: str = Field(min_length=1)
    day_number: int = Field(default=1, ge=1)
    involved_houseguest_ids: list[int] = Field(default_factory=list)
    description: str = Field(default="Producer-triggered event.")
    data: dict[str, Any] = Field(default_factory=dict)


class AdjustProbabilityRequest(BaseModel):
    """Producer request for hidden probability adjustment."""

    houseguest_id: int = Field(gt=0)
    competition_category: str = Field(default="physical")
    magnitude: float = Field(ge=-25.0, le=25.0)
    duration_days: int = Field(default=1, ge=1, le=14)


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _season_lock(request: Request, season_id: int) -> asyncio.Lock:
    """Return a per-season lock from app state."""
    if not hasattr(request.app.state, "season_locks"):
        request.app.state.season_locks = {}
    season_locks: dict[int, asyncio.Lock] = request.app.state.season_locks
    if season_id not in season_locks:
        season_locks[season_id] = asyncio.Lock()
    return season_locks[season_id]


def _load_season_config(season_id: int) -> dict[str, Any]:
    """Load season config JSON into a mutable dict."""
    connection = get_connection(db_path=_db_path())
    try:
        row = connection.execute(
            "SELECT config_json FROM seasons WHERE id = ?;",
            (season_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")
    if row["config_json"] is None or row["config_json"] == "":
        return {}
    try:
        decoded = json.loads(row["config_json"])
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _save_season_config(season_id: int, config: dict[str, Any]) -> None:
    """Persist season config JSON."""
    with transaction(db_path=_db_path()) as connection:
        updated = connection.execute(
            "UPDATE seasons SET config_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?;",
            (json.dumps(config), season_id),
        ).rowcount
        if updated == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")


@router.post("/inject-twist", status_code=status.HTTP_200_OK)
async def inject_twist(season_id: int, payload: InjectTwistRequest, request: Request) -> dict[str, Any]:
    """Schedule a twist for a target week."""
    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        config = _load_season_config(season_id)
        schedule = list(config.get("twist_schedule", []))
        schedule.append(
            {
                "type": payload.twist_type.strip().lower(),
                "week": payload.target_week,
                "params": payload.params,
            }
        )
        config["twist_schedule"] = schedule
        _save_season_config(season_id, config)

        with transaction(db_path=_db_path()) as connection:
            insert_event(
                connection=connection,
                season_id=season_id,
                week_id=None,
                day_number=1,
                event_type=EventType.TWIST.value,
                description=f"Producer injected twist '{payload.twist_type}' for week {payload.target_week}.",
                involved_houseguests_json="[]",
                data_json=json.dumps({"twist_type": payload.twist_type, "target_week": payload.target_week, **payload.params}),
            )
        logger.info(
            "producer_injected_twist",
            extra={
                "context": {
                    "season_id": season_id,
                    "twist_type": payload.twist_type,
                    "target_week": payload.target_week,
                }
            },
        )
        return {"season_id": season_id, "scheduled_twist": schedule[-1]}


@router.post("/modify-attribute", status_code=status.HTTP_200_OK)
async def modify_attribute(season_id: int, payload: ModifyAttributeRequest, request: Request) -> dict[str, Any]:
    """Modify one houseguest attribute and persist it."""
    stat_name = payload.stat_name.strip().lower()
    try:
        attribute_name = AttributeName(stat_name)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error

    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        with transaction(db_path=_db_path()) as connection:
            houseguest_row = connection.execute(
                "SELECT id FROM houseguests WHERE id = ? AND season_id = ?;",
                (payload.houseguest_id, season_id),
            ).fetchone()
            if houseguest_row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Houseguest {payload.houseguest_id} not found in season {season_id}.",
                )

            if payload.update_base:
                updated = connection.execute(
                    """
                    UPDATE attributes
                    SET current_value = ?, base_value = ?
                    WHERE houseguest_id = ? AND stat_name = ?;
                    """,
                    (payload.new_value, int(payload.new_value), payload.houseguest_id, attribute_name.value),
                ).rowcount
            else:
                updated = connection.execute(
                    """
                    UPDATE attributes
                    SET current_value = ?
                    WHERE houseguest_id = ? AND stat_name = ?;
                    """,
                    (payload.new_value, payload.houseguest_id, attribute_name.value),
                ).rowcount
            if updated == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Attribute {attribute_name.value} not found for houseguest {payload.houseguest_id}.",
                )

            insert_event(
                connection=connection,
                season_id=season_id,
                week_id=None,
                day_number=1,
                event_type="producer_attribute_edit",
                description=(
                    f"Producer modified HG {payload.houseguest_id} {attribute_name.value} to {payload.new_value:.1f}."
                ),
                involved_houseguests_json=json.dumps([payload.houseguest_id]),
                data_json=json.dumps(
                    {
                        "houseguest_id": payload.houseguest_id,
                        "stat_name": attribute_name.value,
                        "new_value": payload.new_value,
                        "update_base": payload.update_base,
                    }
                ),
            )
        logger.info(
            "producer_modified_attribute",
            extra={
                "context": {
                    "season_id": season_id,
                    "houseguest_id": payload.houseguest_id,
                    "attribute": attribute_name.value,
                    "new_value": payload.new_value,
                    "update_base": payload.update_base,
                }
            },
        )

        return {
            "season_id": season_id,
            "houseguest_id": payload.houseguest_id,
            "stat_name": attribute_name.value,
            "new_value": payload.new_value,
            "update_base": payload.update_base,
        }


@router.post("/force-nomination", status_code=status.HTTP_200_OK)
async def force_nomination(season_id: int, payload: ForceNominationRequest, request: Request) -> dict[str, Any]:
    """Override nominations for a target week via season config."""
    if payload.nominee_1_id == payload.nominee_2_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Nominees must be different.")
    if payload.hoh_id in {payload.nominee_1_id, payload.nominee_2_id}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="HoH cannot also be a nominee.",
        )

    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        connection = get_connection(db_path=_db_path())
        try:
            season_row = connection.execute(
                "SELECT current_week, config_json FROM seasons WHERE id = ?;",
                (season_id,),
            ).fetchone()
            if season_row is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")

            current_week = int(season_row["current_week"])
            target_week = int(payload.week_number) if payload.week_number is not None else (current_week + 1)
            if target_week <= current_week:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"target week must be in the future (current_week={current_week}, "
                        f"requested_week={target_week})."
                    ),
                )

            required_ids = {payload.hoh_id, payload.nominee_1_id, payload.nominee_2_id}
            houseguest_rows = connection.execute(
                """
                SELECT id, status
                FROM houseguests
                WHERE season_id = ? AND id IN (?, ?, ?);
                """,
                (season_id, payload.hoh_id, payload.nominee_1_id, payload.nominee_2_id),
            ).fetchall()
            status_by_id = {int(row["id"]): str(row["status"]) for row in houseguest_rows}
            missing_ids = sorted(required_ids - set(status_by_id))
            if missing_ids:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Houseguest ids not found in season {season_id}: {missing_ids}",
                )
            inactive_ids = sorted(
                houseguest_id
                for houseguest_id in required_ids
                if status_by_id.get(houseguest_id) != "active"
            )
            if inactive_ids:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Forced nomination requires active houseguests. Inactive ids: {inactive_ids}",
                )

            config: dict[str, Any]
            if season_row["config_json"] is None or season_row["config_json"] == "":
                config = {}
            else:
                try:
                    decoded_config = json.loads(season_row["config_json"])
                except json.JSONDecodeError:
                    config = {}
                else:
                    config = decoded_config if isinstance(decoded_config, dict) else {}
        finally:
            connection.close()

        forced = dict(config.get("forced_nominations", {}))

        forced[str(target_week)] = {
            "hoh_id": payload.hoh_id,
            "nominee_1_id": payload.nominee_1_id,
            "nominee_2_id": payload.nominee_2_id,
        }
        config["forced_nominations"] = forced
        _save_season_config(season_id, config)
        logger.info(
            "producer_forced_nomination",
            extra={
                "context": {
                    "season_id": season_id,
                    "week_number": target_week,
                    "hoh_id": payload.hoh_id,
                    "nominee_1_id": payload.nominee_1_id,
                    "nominee_2_id": payload.nominee_2_id,
                }
            },
        )
        return {"season_id": season_id, "week_number": target_week, "forced_nomination": forced[str(target_week)]}


@router.post("/trigger-event", status_code=status.HTTP_200_OK)
async def trigger_event(season_id: int, payload: TriggerEventRequest, request: Request) -> dict[str, Any]:
    """Force-create a custom event and apply optional effects."""
    normalized_event_type = payload.event_type.strip().lower()

    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        with transaction(db_path=_db_path()) as connection:
            week_row = connection.execute(
                "SELECT id, week_number FROM weeks WHERE season_id = ? ORDER BY week_number DESC LIMIT 1;",
                (season_id,),
            ).fetchone()
            week_id = int(week_row["id"]) if week_row is not None else None
            event_id = insert_event(
                connection=connection,
                season_id=season_id,
                week_id=week_id,
                day_number=payload.day_number,
                event_type=normalized_event_type,
                description=payload.description,
                involved_houseguests_json=json.dumps(payload.involved_houseguest_ids),
                data_json=json.dumps(payload.data),
            )

            if normalized_event_type == EventType.ARGUMENT.value:
                for houseguest_id in payload.involved_houseguest_ids:
                    apply_modifier(
                        houseguest_id=houseguest_id,
                        stat_name=AttributeName.COMPOSURE,
                        magnitude=-4.0,
                        duration_days=2,
                        source_event_id=event_id,
                        connection=connection,
                    )
            elif normalized_event_type == EventType.BONDING.value:
                for houseguest_id in payload.involved_houseguest_ids:
                    apply_modifier(
                        houseguest_id=houseguest_id,
                        stat_name=AttributeName.COMPOSURE,
                        magnitude=2.0,
                        duration_days=2,
                        source_event_id=event_id,
                        connection=connection,
                    )
        logger.info(
            "producer_triggered_event",
            extra={
                "context": {
                    "season_id": season_id,
                    "event_type": normalized_event_type,
                    "targets": payload.involved_houseguest_ids,
                }
            },
        )

        return {
            "season_id": season_id,
            "event_id": event_id,
            "event_type": normalized_event_type,
            "involved_houseguests": payload.involved_houseguest_ids,
        }


def _adjustment_stat_for_category(category: str) -> AttributeName:
    """Map competition category to a primary attribute for hidden adjustment."""
    normalized = category.strip().lower()
    category_map: dict[str, AttributeName] = {
        "endurance": AttributeName.ENDURANCE,
        "physical": AttributeName.STRENGTH,
        "mental": AttributeName.INTELLIGENCE,
        "skill": AttributeName.ADAPTABILITY,
        "social": AttributeName.CHARISMA,
        "crapshoot": AttributeName.COMPOSURE,
    }
    return category_map.get(normalized, AttributeName.ADAPTABILITY)


@router.post("/adjust-probability", status_code=status.HTTP_200_OK)
async def adjust_probability(season_id: int, payload: AdjustProbabilityRequest, request: Request) -> dict[str, Any]:
    """Apply hidden temporary stat adjustment to influence competition probabilities."""
    stat_name = _adjustment_stat_for_category(payload.competition_category)

    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        with transaction(db_path=_db_path()) as connection:
            houseguest_row = connection.execute(
                "SELECT id FROM houseguests WHERE id = ? AND season_id = ?;",
                (payload.houseguest_id, season_id),
            ).fetchone()
            if houseguest_row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Houseguest {payload.houseguest_id} not found in season {season_id}.",
                )
            magnitude = float(payload.magnitude)
            modifier = apply_modifier(
                houseguest_id=payload.houseguest_id,
                stat_name=stat_name,
                magnitude=magnitude,
                duration_days=payload.duration_days,
                source_event_id=None,
                connection=connection,
            )
            insert_event(
                connection=connection,
                season_id=season_id,
                week_id=None,
                day_number=1,
                event_type="producer_probability_adjustment",
                description=(
                    f"Producer applied hidden {magnitude:+.2f} {stat_name.value} adjustment to HG {payload.houseguest_id}."
                ),
                involved_houseguests_json=json.dumps([payload.houseguest_id]),
                data_json=json.dumps(
                    {
                        "houseguest_id": payload.houseguest_id,
                        "competition_category": payload.competition_category,
                        "mapped_stat": stat_name.value,
                        "magnitude": magnitude,
                        "duration_days": payload.duration_days,
                    }
                ),
            )
        logger.info(
            "producer_adjusted_probability",
            extra={
                "context": {
                    "season_id": season_id,
                    "houseguest_id": payload.houseguest_id,
                    "category": payload.competition_category,
                    "mapped_stat": stat_name.value,
                    "magnitude": modifier.magnitude,
                    "duration_days": payload.duration_days,
                }
            },
        )

        return {
            "season_id": season_id,
            "houseguest_id": payload.houseguest_id,
            "competition_category": payload.competition_category,
            "mapped_stat": stat_name.value,
            "magnitude": modifier.magnitude,
            "duration_days": modifier.duration_days,
        }


__all__ = ["router"]
