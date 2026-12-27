"""Season REST endpoints: reading a season, and moving through it."""

from __future__ import annotations

from collections.abc import Callable
import logging
from pathlib import Path
import random
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.app.api.season_access import season_lock, season_view
from backend.app.api.security import verify_producer_key
from backend.app.database import get_connection
from backend.app.engine.season_manager import create_season, restore_snapshot
from backend.app.viewing import pacing
from backend.app.viewing.cursor import hidden_season_ids
from backend.app.viewing.projection import SeasonView, public_config
from backend.app.viewing.roster_mask import roster_source
from backend.app.viewing.timeline import Control, SeasonNotFoundError, current_position, decode_object

router = APIRouter(prefix="/api/seasons", tags=["seasons"])
logger = logging.getLogger(__name__)


class CreateSeasonRequest(BaseModel):
    """Request payload for season creation."""

    name: str = Field(default="Big Brother Season", min_length=1)
    houseguest_count: int = Field(default=14, ge=12, le=18)
    config: dict[str, Any] = Field(default_factory=dict)


class SkipWeeksRequest(BaseModel):
    """Request payload for skip-N pacing controls."""

    count: int = Field(default=1, ge=1, le=20)
    expected_revision: int | None = Field(default=None, ge=0)


class PacingRequest(BaseModel):
    """Optional body of every pacing control: the revision the caller is looking at."""

    expected_revision: int | None = Field(default=None, ge=0)


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _reject_unavailable_draft(config: dict[str, Any]) -> None:
    """Refuse veterans who, as far as the viewer knows, are still playing."""
    draft = config.get("draft")
    wanted = {
        int(entry["global_houseguest_id"])
        for entry in (draft if isinstance(draft, list) else [])
        if isinstance(entry, dict) and entry.get("global_houseguest_id") is not None
    }
    if not wanted:
        return
    connection = get_connection(db_path=_db_path())
    try:
        connection.execute("BEGIN;")
        source = roster_source(connection, hidden_season_ids(connection))
        placeholders = ", ".join("?" for _ in wanted)
        busy = connection.execute(
            f"SELECT name FROM {source} WHERE status = 'active_in_season' AND id IN ({placeholders});",
            tuple(wanted),
        ).fetchall()
    finally:
        connection.close()
    if busy:
        names = ", ".join(str(row["name"]) for row in busy)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Still playing in another season: {names}.",
        )


@router.get("", status_code=status.HTTP_200_OK)
def list_seasons() -> dict[str, Any]:
    """List all seasons as far as each has been watched."""
    connection = get_connection(db_path=_db_path())
    try:
        connection.execute("BEGIN;")
        rows = connection.execute(
            "SELECT id, name, houseguest_count, config_json, rng_seed, created_at FROM seasons ORDER BY id DESC;"
        ).fetchall()
        seasons: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["current_week"], item["status"] = current_position(connection, int(row["id"]))
            item["config"] = public_config(decode_object(item.pop("config_json")), at_end=False)
            seasons.append(item)
    finally:
        connection.close()
    return {"seasons": seasons}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_producer_key)],
)
def create_season_endpoint(payload: CreateSeasonRequest = Body(default_factory=CreateSeasonRequest)) -> dict[str, Any]:
    """Create a new season and return the full initialized state."""
    config = dict(payload.config)
    config["name"] = payload.name
    config["houseguest_count"] = payload.houseguest_count
    _reject_unavailable_draft(config)
    try:
        season = create_season(config, db_path=_db_path(), rng=random.Random())
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    logger.info(
        "season_created",
        extra={
            "context": {
                "season_id": season.id,
                "name": season.name,
                "houseguest_count": season.houseguest_count,
            }
        },
    )
    with season_view(season.id) as view:
        return view.state()


@router.get("/{season_id}", status_code=status.HTTP_200_OK)
def get_season(season_id: int) -> dict[str, Any]:
    """Return the full season state at the viewed moment."""
    with season_view(season_id) as view:
        return view.state()


@router.get("/{season_id}/viewing", status_code=status.HTTP_200_OK)
def get_viewing(season_id: int) -> dict[str, Any]:
    """Return how far the season has been watched."""
    with season_view(season_id) as view:
        return view.viewing()


@router.get("/{season_id}/story", status_code=status.HTTP_200_OK)
def get_story(season_id: int, week: int | None = Query(default=None, ge=1)) -> dict[str, Any]:
    """Return revealed story beats, for the season or one week."""
    with season_view(season_id) as view:
        return {"season_id": season_id, "week_number": week, "beats": view.story(week)}


@router.get("/{season_id}/voting-history", status_code=status.HTTP_200_OK)
def get_voting_history(season_id: int) -> dict[str, Any]:
    """Return every revealed eviction and jury ballot."""
    with season_view(season_id) as view:
        return {"season_id": season_id, **view.voting_history()}


@router.get("/{season_id}/weeks", status_code=status.HTTP_200_OK)
def get_season_weeks(season_id: int) -> dict[str, Any]:
    """Return every week reached so far."""
    with season_view(season_id) as view:
        return {"season_id": season_id, "weeks": view.weeks()}


@router.get("/{season_id}/weeks/{week_num}", status_code=status.HTTP_200_OK)
def get_week(season_id: int, week_num: int) -> dict[str, Any]:
    """Return one week as revealed so far. Unreached and nonexistent weeks look the same."""
    with season_view(season_id) as view:
        detail = view.week_detail(week_num)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Week {week_num} not found.")
    return detail


@router.get("/{season_id}/narrative", status_code=status.HTTP_200_OK)
def get_narrative(season_id: int) -> dict[str, Any]:
    """Return revealed narration for a season."""
    with season_view(season_id) as view:
        return {"season_id": season_id, "narrative": view.narrative()}


async def _advance(
    request: Request,
    season_id: int,
    mode: str,
    step: Callable[[], pacing.Moved],
    respond: Callable[[SeasonView, pacing.Moved], dict[str, Any]],
) -> dict[str, Any]:
    """Run one pacing step under the season lock, then tell every viewer where the season is.

    Socket messages go out after the commits and never carry a result: clients
    refetch through the same projected endpoints as everyone else.
    """
    broadcast = request.app.state.connection_manager.broadcast

    def _respond(moved: pacing.Moved) -> dict[str, Any]:
        with season_view(season_id) as view:
            return {"mode": mode, "viewing": view.viewing(), **respond(view, moved)}

    async with season_lock(request, season_id):
        await broadcast(season_id, "simulation_started", {"season_id": season_id, "mode": mode})
        try:
            moved = await run_in_threadpool(step)
            payload = await run_in_threadpool(_respond, moved)
        except SeasonNotFoundError as error:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
        except (pacing.StaleRevisionError, pacing.SeasonOverError, ValueError) as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
        finally:
            await broadcast(season_id, "simulation_finished", {"season_id": season_id})
        await broadcast(season_id, "cursor_changed", {"viewing": payload["viewing"]})
    logger.info("season_advanced", extra={"context": {"season_id": season_id, "mode": mode}})
    return payload


def _step(
    season_id: int, control: Control, expected_revision: int | None, repeat: int = 1
) -> Callable[[], pacing.Moved]:
    """Bind one cursor move for the worker thread."""
    return lambda: pacing.move(
        season_id, control, db_path=_db_path(), expected_revision=expected_revision, repeat=repeat
    )


def _newest_event(view: SeasonView, event_types: frozenset[str] | None = None) -> dict[str, Any] | None:
    """Return the beat the viewer just landed on."""
    beats = {event.id for event in view.timeline.revealed if event.is_beat}
    return next(
        (
            row
            for row in reversed(view.events())
            if row["id"] in beats and (event_types is None or row["event_type"] in event_types)
        ),
        None,
    )


def _current_week(view: SeasonView) -> dict[str, Any]:
    return view.week_detail(view.timeline.viewed_week) or {}


@router.post(
    "/{season_id}/pacing/next-event",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_next_event(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Reveal the next story beat."""
    return await _advance(
        request,
        season_id,
        "next_event",
        _step(season_id, "event", payload.expected_revision),
        lambda view, moved: {"event": _newest_event(view), "week_detail": _current_week(view)},
    )


@router.post(
    "/{season_id}/pacing/next-competition",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_next_competition(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Reveal up to the next competition result, or the finale when none is left."""

    def _respond(view: SeasonView, moved: pacing.Moved) -> dict[str, Any]:
        competitions = [] if view.timeline.season_revealed else view.competitions()
        return {"competition": competitions[-1] if competitions else None, "week_detail": _current_week(view)}

    return await _advance(
        request, season_id, "next_competition", _step(season_id, "competition", payload.expected_revision), _respond
    )


@router.post(
    "/{season_id}/pacing/next-ceremony",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_next_ceremony(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Reveal up to the next nomination, veto ceremony, eviction or finale."""
    stops = frozenset({"nomination", "veto_ceremony", "eviction", "finale"})
    return await _advance(
        request,
        season_id,
        "next_ceremony",
        _step(season_id, "ceremony", payload.expected_revision),
        lambda view, moved: {"event": _newest_event(view, stops), "week_detail": _current_week(view)},
    )


@router.post(
    "/{season_id}/pacing/end-day",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_end_day(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Reveal the rest of the day."""

    def _respond(view: SeasonView, moved: pacing.Moved) -> dict[str, Any]:
        return {
            "day_number": view.viewing()["day_number"],
            "events": [row for row in view.events() if row["id"] > moved.start],
            "week_detail": _current_week(view),
        }

    return await _advance(
        request, season_id, "end_day", _step(season_id, "day", payload.expected_revision), _respond
    )


@router.post(
    "/{season_id}/pacing/end-week",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_end_week(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Finish the week being watched; between weeks, play and finish the next one."""
    return await _advance(
        request,
        season_id,
        "end_week",
        _step(season_id, "week", payload.expected_revision),
        lambda view, moved: {**_current_week(view), "finale": view.finale()},
    )


@router.post(
    "/{season_id}/advance",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def advance_week(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Alias of End Week."""
    return await pacing_end_week(season_id, request, payload)


@router.post(
    "/{season_id}/pacing/skip-weeks",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_skip_weeks(
    season_id: int,
    request: Request,
    payload: SkipWeeksRequest = Body(default_factory=SkipWeeksRequest),
) -> dict[str, Any]:
    """Repeat End Week, stopping at the winner."""
    return await _advance(
        request,
        season_id,
        "skip_weeks",
        _step(season_id, "week", payload.expected_revision, payload.count),
        lambda view, moved: {
            "count": payload.count,
            "weeks": [view.week_detail(week) for week in moved.weeks],
            "finale": view.finale(),
        },
    )


async def _run_to_the_end(season_id: int, request: Request, mode: str, payload: PacingRequest) -> dict[str, Any]:
    return await _advance(
        request,
        season_id,
        mode,
        lambda: pacing.reveal_season(
            season_id, db_path=_db_path(), expected_revision=payload.expected_revision
        ),
        lambda view, moved: {"finale": view.finale(), "state": view.state()},
    )


@router.post(
    "/{season_id}/pacing/end-season",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_end_season(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Play the rest of the season and reveal all of it."""
    return await _run_to_the_end(season_id, request, "end_season", payload)


@router.post(
    "/{season_id}/run-full",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def run_full(
    season_id: int, request: Request, payload: PacingRequest = Body(default_factory=PacingRequest)
) -> dict[str, Any]:
    """Alias of End Season."""
    return await _run_to_the_end(season_id, request, "run_full", payload)


def _rewind(season_id: int, week_number: int) -> dict[str, Any]:
    """Restore a watched week and return the season as it then stands."""
    with season_view(season_id) as view:
        timeline = view.timeline
        if week_number > timeline.last_complete_week or (timeline.status == "complete" and not timeline.at_end):
            # The same answer whether or not anything is stored beyond this point.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You can only rewind to a week you have watched to the end.",
            )
    try:
        restore_snapshot(season_id, week_number, db_path=_db_path())
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    with season_view(season_id) as view:
        return view.state()


@router.post(
    "/{season_id}/rewind/{week_number}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def rewind_to_week(season_id: int, week_number: int, request: Request) -> dict[str, Any]:
    """Rewind a season to a week that has been watched to its end."""
    async with season_lock(request, season_id):
        state = await run_in_threadpool(_rewind, season_id, week_number)
        await request.app.state.connection_manager.broadcast(
            season_id,
            "season_rewound",
            {"season_id": season_id, "week_number": week_number, "viewing": state["viewing"]},
        )
    return state


__all__ = ["router"]
