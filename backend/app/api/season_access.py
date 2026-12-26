"""Shared request plumbing: spoiler-safe reads and the per-season write lock."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

from fastapi import HTTPException, Request, status

from backend.app.database import get_db_path
from backend.app.viewing.projection import ProjectionUnavailableError, SeasonView, open_season_view
from backend.app.viewing.timeline import SeasonNotFoundError


@contextmanager
def season_view(season_id: int) -> Iterator[SeasonView]:
    """Open a season as the viewer knows it, mapping failures to HTTP errors."""
    try:
        with open_season_view(season_id, db_path=get_db_path()) as view:
            yield view
    except SeasonNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ProjectionUnavailableError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


@asynccontextmanager
async def season_lock(request: Request, season_id: int) -> AsyncIterator[None]:
    """Hold a season's write lock, refusing at once when it is taken."""
    if not hasattr(request.app.state, "season_locks"):
        request.app.state.season_locks = {}
    locks: dict[int, asyncio.Lock] = request.app.state.season_locks
    lock = locks.setdefault(season_id, asyncio.Lock())
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already advancing for this season. Please wait.",
        )
    async with lock:
        yield


__all__ = ["season_lock", "season_view"]
