"""Season REST endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
import random
from typing import Any

from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.app.api.security import verify_producer_key
from backend.app.database import get_connection
from backend.app.engine.season_manager import (
    create_season,
    get_season_state,
    restore_snapshot,
    run_full_season,
    run_next_week,
)
from backend.app.models.season import Season, SeasonStatus

router = APIRouter(prefix="/api/seasons", tags=["seasons"])
logger = logging.getLogger(__name__)


class CreateSeasonRequest(BaseModel):
    """Request payload for season creation."""

    name: str = Field(default="Big Brother Season", min_length=1)
    houseguest_count: int = Field(default=14, ge=6, le=24)
    config: dict[str, Any] = Field(default_factory=dict)


class SkipWeeksRequest(BaseModel):
    """Request payload for skip-N pacing controls."""

    count: int = Field(default=1, ge=1, le=20)


def _safe_json_object(payload: str | None) -> dict[str, Any]:
    """Decode JSON text into dict form with a safe fallback."""
    if payload is None or payload == "":
        return {}
    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _db_path() -> Path:
    """Resolve configured DB path from shared database helper."""
    from backend.app.database import get_db_path

    return get_db_path()


def _load_season_model(season_id: int, db_path: Path) -> Season:
    """Load minimal season model for manager operations."""
    connection = get_connection(db_path=db_path)
    try:
        row = connection.execute("SELECT * FROM seasons WHERE id = ?;", (season_id,)).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")
    config = _safe_json_object(row["config_json"])
    if row["rng_seed"] is not None:
        config.setdefault("seed", int(row["rng_seed"]))
        config.setdefault("rng_seed", int(row["rng_seed"]))
    return Season(
        id=int(row["id"]),
        name=str(row["name"]),
        status=SeasonStatus(str(row["status"])),
        houseguest_count=int(row["houseguest_count"]),
        current_week=int(row["current_week"]),
        config=config,
        houseguests=[],
    )


def _serialize_week_detail(season_id: int, week_number: int, db_path: Path) -> dict[str, Any]:
    """Return complete week payload including events, competitions, votes, and narrative."""
    def _safe_json_loads(payload: str | None) -> Any:
        if payload is None or payload == "":
            return []
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return []

    connection = get_connection(db_path=db_path)
    try:
        week_row = connection.execute(
            "SELECT * FROM weeks WHERE season_id = ? AND week_number = ?;",
            (season_id, week_number),
        ).fetchone()
        if week_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Week {week_number} not found.")

        competition_rows = connection.execute(
            "SELECT * FROM competitions WHERE week_id = ? ORDER BY id ASC;",
            (week_row["id"],),
        ).fetchall()
        competition_payload: list[dict[str, Any]] = []
        for competition_row in competition_rows:
            entry_rows = connection.execute(
                """
                SELECT houseguest_id, raw_score, probability, final_rank
                FROM competition_entries
                WHERE competition_id = ?
                ORDER BY final_rank ASC;
                """,
                (competition_row["id"],),
            ).fetchall()
            payload = dict(competition_row)
            payload["probability_distribution"] = _safe_json_loads(payload.pop("probability_distribution_json"))
            payload["entries"] = [dict(entry_row) for entry_row in entry_rows]
            competition_payload.append(payload)

        vote_rows = connection.execute(
            "SELECT * FROM votes WHERE week_id = ? ORDER BY voter_id ASC;",
            (week_row["id"],),
        ).fetchall()
        event_rows = connection.execute(
            "SELECT * FROM events WHERE week_id = ? ORDER BY day_number ASC, id ASC;",
            (week_row["id"],),
        ).fetchall()
        narrative_rows = connection.execute(
            "SELECT * FROM narrative_log WHERE week_id = ? ORDER BY id ASC;",
            (week_row["id"],),
        ).fetchall()

        return {
            "week": dict(week_row),
            "competitions": competition_payload,
            "votes": [dict(vote_row) for vote_row in vote_rows],
            "events": [dict(event_row) for event_row in event_rows],
            "narrative": [dict(row) for row in narrative_rows],
        }
    finally:
        connection.close()


def _season_lock(request: Request, season_id: int) -> asyncio.Lock:
    """Return a per-season lock from app state."""
    if not hasattr(request.app.state, "season_locks"):
        request.app.state.season_locks = {}
    season_locks: dict[int, asyncio.Lock] = request.app.state.season_locks
    if season_id not in season_locks:
        season_locks[season_id] = asyncio.Lock()
    return season_locks[season_id]


def _pacing_bucket(request: Request) -> dict[int, dict[str, Any]]:
    """Return app-scoped pacing state for all seasons."""
    if not hasattr(request.app.state, "pacing_state"):
        request.app.state.pacing_state = {}
    return request.app.state.pacing_state


def _set_week_pacing_state(request: Request, season_id: int, week_detail: dict[str, Any]) -> None:
    """Reset pacing cursors for a freshly simulated week."""
    bucket = _pacing_bucket(request)
    bucket[season_id] = {
        "week_detail": week_detail,
        "event_cursor": -1,
        "competition_cursor": -1,
        "ceremony_cursor": -1,
        "day_cursor": -1,
    }


def _get_week_pacing_state(request: Request, season_id: int) -> dict[str, Any] | None:
    """Return current pacing state for one season when available."""
    return _pacing_bucket(request).get(season_id)


def _event_callback_factory(request: Request, season_id: int):
    """Build a synchronous callback that fans events out to WebSocket viewers."""

    manager = request.app.state.connection_manager
    loop = asyncio.get_running_loop()

    def _callback(event_type: str, data: dict[str, Any]) -> None:
        def _schedule_broadcast() -> None:
            loop.create_task(manager.broadcast(season_id, event_type, data))

        loop.call_soon_threadsafe(_schedule_broadcast)

    return _callback


def _season_seed(season: Season) -> int:
    """Resolve persisted deterministic season seed from config."""
    if season.config.get("seed") is not None:
        return int(season.config["seed"])
    if season.config.get("rng_seed") is not None:
        return int(season.config["rng_seed"])
    return int(season.id)


def _week_rng(season: Season, week_number: int) -> random.Random:
    """Build deterministic week-level RNG from season seed."""
    return random.Random((_season_seed(season) * 1_000_003) + int(week_number))


@router.get("", status_code=status.HTTP_200_OK)
def list_seasons() -> dict[str, Any]:
    """List all seasons with top-level metadata."""
    connection = get_connection(db_path=_db_path())
    try:
        rows = connection.execute(
            """
            SELECT id, name, status, houseguest_count, current_week, config_json, rng_seed, created_at, updated_at
            FROM seasons
            ORDER BY id DESC;
            """
        ).fetchall()
    finally:
        connection.close()
    payload = []
    for row in rows:
        item = dict(row)
        item["config"] = _safe_json_object(item.pop("config_json"))
        payload.append(item)
    return {"seasons": payload}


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
    return get_season_state(season.id, db_path=_db_path())


@router.get("/{season_id}", status_code=status.HTTP_200_OK)
def get_season(season_id: int) -> dict[str, Any]:
    """Return full current season state."""
    try:
        return get_season_state(season_id, db_path=_db_path())
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/{season_id}/weeks", status_code=status.HTTP_200_OK)
def get_season_weeks(season_id: int) -> dict[str, Any]:
    """Return all weeks for one season."""
    connection = get_connection(db_path=_db_path())
    try:
        season_row = connection.execute("SELECT id FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        if season_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")
        week_rows = connection.execute(
            "SELECT * FROM weeks WHERE season_id = ? ORDER BY week_number ASC;",
            (season_id,),
        ).fetchall()
    finally:
        connection.close()
    return {"season_id": season_id, "weeks": [dict(week_row) for week_row in week_rows]}


@router.get("/{season_id}/weeks/{week_num}", status_code=status.HTTP_200_OK)
def get_week(season_id: int, week_num: int) -> dict[str, Any]:
    """Return detailed week data for one week."""
    return _serialize_week_detail(season_id, week_num, _db_path())


@router.post(
    "/{season_id}/advance",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def advance_week(season_id: int, request: Request) -> dict[str, Any]:
    """Run exactly one full week and return week detail."""
    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )

    async with lock:
        # Load inside the lock so a request that raced past the locked() check
        # cannot advance from a stale current_week (re-running the same week).
        season = _load_season_model(season_id, _db_path())
        logger.info("advance_week_started", extra={"context": {"season_id": season_id}})
        callback = _event_callback_factory(request, season_id)
        await request.app.state.connection_manager.broadcast(
            season_id,
            "simulation_started",
            {"season_id": season_id, "mode": "advance_week"},
        )
        try:
            week = await run_in_threadpool(
                run_next_week,
                season,
                db_path=_db_path(),
                rng=_week_rng(season, season.current_week + 1),
                event_callback=callback,
            )
        except ValueError as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
        week_detail = _serialize_week_detail(season_id, week.week_number, _db_path())
        _set_week_pacing_state(request, season_id, week_detail)
        logger.info(
            "advance_week_completed",
            extra={"context": {"season_id": season_id, "week_number": week.week_number}},
        )
        return week_detail


@router.post(
    "/{season_id}/run-full",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def run_full(season_id: int, request: Request) -> dict[str, Any]:
    """Run the remaining season to completion and return finale + state."""
    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )

    async with lock:
        # Load inside the lock so a raced request cannot run from stale state.
        season = _load_season_model(season_id, _db_path())
        logger.info("run_full_started", extra={"context": {"season_id": season_id}})
        callback = _event_callback_factory(request, season_id)
        await request.app.state.connection_manager.broadcast(
            season_id,
            "simulation_started",
            {"season_id": season_id, "mode": "run_full"},
        )
        try:
            finale = await run_in_threadpool(
                run_full_season,
                season,
                db_path=_db_path(),
                event_callback=callback,
            )
        except ValueError as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
        state = get_season_state(season_id, db_path=_db_path())
        logger.info(
            "run_full_completed",
            extra={
                "context": {
                    "season_id": season_id,
                    "winner_id": finale.get("winner_id"),
                    "current_week": state["season"]["current_week"],
                }
            },
        )
        return {"finale": finale, "state": state}


@router.post(
    "/{season_id}/rewind/{week_number}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def rewind_to_week(season_id: int, week_number: int, request: Request) -> dict[str, Any]:
    """Rewind a season to a previously snapshotted week."""
    lock = _season_lock(request, season_id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        try:
            state = await run_in_threadpool(
                restore_snapshot,
                season_id,
                week_number,
                db_path=_db_path(),
            )
        except ValueError as error:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
        _pacing_bucket(request).pop(season_id, None)
        await request.app.state.connection_manager.broadcast(
            season_id,
            "season_rewound",
            {"season_id": season_id, "week_number": week_number},
        )
        return state


@router.get("/{season_id}/narrative", status_code=status.HTTP_200_OK)
def get_narrative(season_id: int) -> dict[str, Any]:
    """Return all narrative rows for a season."""
    connection = get_connection(db_path=_db_path())
    try:
        season_row = connection.execute("SELECT id FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        if season_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Season {season_id} not found.")
        rows = connection.execute(
            """
            SELECT nl.*
            FROM narrative_log nl
            LEFT JOIN weeks w ON w.id = nl.week_id
            LEFT JOIN events e ON e.id = nl.event_id
            WHERE w.season_id = ? OR e.season_id = ?
            ORDER BY nl.id ASC;
            """,
            (season_id, season_id),
        ).fetchall()
    finally:
        connection.close()
    return {"season_id": season_id, "narrative": [dict(row) for row in rows]}


@router.post(
    "/{season_id}/pacing/end-week",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_end_week(season_id: int, request: Request) -> dict[str, Any]:
    """Alias for advancing one full week."""
    return await advance_week(season_id, request)


@router.post(
    "/{season_id}/pacing/next-event",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_next_event(season_id: int, request: Request) -> dict[str, Any]:
    """Advance simulation with event-level pacing semantics."""
    pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
    week_detail = pacing_state["week_detail"]
    events = list(week_detail.get("events", []))
    if pacing_state["event_cursor"] + 1 >= len(events):
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
        if pacing_state is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
        week_detail = pacing_state["week_detail"]
        events = list(week_detail.get("events", []))

    pacing_state["event_cursor"] += 1
    next_event = events[pacing_state["event_cursor"]] if events else None
    return {"mode": "next_event", "event": next_event, "week_detail": week_detail}


@router.post(
    "/{season_id}/pacing/next-competition",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_next_competition(season_id: int, request: Request) -> dict[str, Any]:
    """Advance simulation with competition pacing semantics."""
    pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
    week_detail = pacing_state["week_detail"]
    competitions = list(week_detail.get("competitions", []))
    if pacing_state["competition_cursor"] + 1 >= len(competitions):
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
        if pacing_state is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
        week_detail = pacing_state["week_detail"]
        competitions = list(week_detail.get("competitions", []))

    pacing_state["competition_cursor"] += 1
    next_competition = competitions[pacing_state["competition_cursor"]] if competitions else None
    return {"mode": "next_competition", "competition": next_competition, "week_detail": week_detail}


@router.post(
    "/{season_id}/pacing/next-ceremony",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_next_ceremony(season_id: int, request: Request) -> dict[str, Any]:
    """Advance simulation with ceremony pacing semantics."""
    pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
    week_detail = pacing_state["week_detail"]
    ceremonies = [
        event
        for event in week_detail.get("events", [])
        if event.get("event_type") in {"nomination", "veto_ceremony", "eviction"}
    ]
    if pacing_state["ceremony_cursor"] + 1 >= len(ceremonies):
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
        if pacing_state is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
        week_detail = pacing_state["week_detail"]
        ceremonies = [
            event
            for event in week_detail.get("events", [])
            if event.get("event_type") in {"nomination", "veto_ceremony", "eviction"}
        ]

    pacing_state["ceremony_cursor"] += 1
    ceremony = ceremonies[pacing_state["ceremony_cursor"]] if ceremonies else None
    return {"mode": "next_ceremony", "event": ceremony, "week_detail": week_detail}


@router.post(
    "/{season_id}/pacing/end-day",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_end_day(season_id: int, request: Request) -> dict[str, Any]:
    """Advance simulation with end-of-day pacing semantics."""
    pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
    if pacing_state is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
    week_detail = pacing_state["week_detail"]
    day_numbers = sorted({int(event["day_number"]) for event in week_detail.get("events", [])})
    if not day_numbers:
        return {"mode": "end_day", "day_number": 0, "events": [], "week_detail": week_detail}
    if pacing_state["day_cursor"] + 1 >= len(day_numbers):
        await advance_week(season_id, request)
        pacing_state = _get_week_pacing_state(request, season_id)
        if pacing_state is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Pacing state unavailable after advancing week.")
        week_detail = pacing_state["week_detail"]
        day_numbers = sorted({int(event["day_number"]) for event in week_detail.get("events", [])})
        if not day_numbers:
            return {"mode": "end_day", "day_number": 0, "events": [], "week_detail": week_detail}
    pacing_state["day_cursor"] += 1
    day_number = day_numbers[pacing_state["day_cursor"]]
    day_events = [event for event in week_detail.get("events", []) if int(event["day_number"]) == day_number]
    return {"mode": "end_day", "day_number": day_number, "events": day_events, "week_detail": week_detail}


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
    """Advance several weeks in sequence."""
    details: list[dict[str, Any]] = []
    for _ in range(payload.count):
        details.append(await advance_week(season_id, request))
    return {"mode": "skip_weeks", "count": payload.count, "weeks": details}


@router.post(
    "/{season_id}/pacing/end-season",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_producer_key)],
)
async def pacing_end_season(season_id: int, request: Request) -> dict[str, Any]:
    """Alias for running full season completion."""
    result = await run_full(season_id, request)
    return {"mode": "end_season", **result}


__all__ = ["router"]
