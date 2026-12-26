"""Moves the reveal cursor, simulating only when there is nothing left to reveal.

Callers must hold the season's lock. The simulation commits on its own; the
cursor then moves in a second transaction that re-checks the revision. If the
process dies in between, the new week is simply stored and still unrevealed.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from backend.app.database import get_connection, transaction
from backend.app.engine.season_manager import advance_season, create_snapshot
from backend.app.engine.snapshots import last_event_id, load_snapshot_tables
from backend.app.models.season import Season, SeasonStatus
from backend.app.viewing.cursor import get_cursor, set_cursor
from backend.app.viewing.timeline import Control, Timeline


class StaleRevisionError(RuntimeError):
    """The season has moved since the caller last looked."""

    def __init__(self) -> None:
        super().__init__("This season has moved on since you last looked. The view has been refreshed.")


class SeasonOverError(RuntimeError):
    """There is nothing left to reveal or simulate."""

    def __init__(self) -> None:
        super().__init__("Season complete. There is nothing left to play.")


class NotCaughtUpError(RuntimeError):
    """A change was requested while the viewer is behind the simulation."""

    def __init__(self) -> None:
        super().__init__("Finish watching this week before changing anything.")


@dataclass(frozen=True)
class Moved:
    """One completed move: positions are event ids."""

    start: int
    end: int
    weeks: tuple[int, ...]  # Weeks finished on the way.


def _load(season_id: int, db_path: Path) -> Timeline:
    with closing(get_connection(db_path=db_path)) as connection:
        return Timeline.load(connection, season_id)


def _simulate_next_stage(season_id: int, timeline: Timeline, db_path: Path) -> None:
    with closing(get_connection(db_path=db_path)) as connection:
        row = connection.execute("SELECT * FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        current_week = int(row["current_week"])
        has_base = load_snapshot_tables(connection, season_id, current_week) is not None
    if not has_base:
        # An older save. Weeks save their own starting point, but the finale relies on this one.
        create_snapshot(season_id, current_week, db_path=db_path)
    advance_season(
        Season(
            id=season_id,
            name=str(row["name"]),
            status=SeasonStatus(str(row["status"])),
            houseguest_count=int(row["houseguest_count"]),
            current_week=current_week,
            config=dict(timeline.config),
        ),
        db_path=db_path,
    )


def _commit(season_id: int, revision: int, position: int, db_path: Path) -> None:
    with transaction(db_path=db_path) as connection:
        connection.execute("BEGIN IMMEDIATE;")
        if get_cursor(connection, season_id).revision != revision:
            raise StaleRevisionError
        set_cursor(connection, season_id, position)


def _begin(season_id: int, expected_revision: int | None, db_path: Path) -> Timeline:
    timeline = _load(season_id, db_path)
    if expected_revision is not None and expected_revision != timeline.revision:
        raise StaleRevisionError
    if timeline.season_revealed:
        raise SeasonOverError
    return timeline


def move(
    season_id: int,
    control: Control,
    *,
    db_path: Path,
    expected_revision: int | None = None,
    repeat: int = 1,
) -> Moved:
    """Move to the control's next stop, `repeat` times, stopping early at the winner."""
    timeline = _begin(season_id, expected_revision, db_path)
    revision, start = timeline.revision, timeline.position
    position = start
    for _ in range(repeat):
        if timeline.status == "complete" and position >= timeline.last_id:
            break
        stop = timeline.next_stop(control, position)
        if stop is None:
            _simulate_next_stage(season_id, timeline, db_path)
            timeline = _load(season_id, db_path)
            stop = timeline.next_stop(control, position)
        if stop is None:
            raise RuntimeError(f"Season {season_id} simulated a stage without a stop for {control!r}.")
        position = stop
    _commit(season_id, revision, position, db_path)
    return _summarise(timeline, start, position)


def reveal_season(season_id: int, *, db_path: Path, expected_revision: int | None = None) -> Moved:
    """Simulate whatever is left and reveal everything."""
    timeline = _begin(season_id, expected_revision, db_path)
    revision, start = timeline.revision, timeline.position
    stages_left = timeline.houseguest_count * 2 + 5
    while timeline.status != "complete":
        if stages_left == 0:
            raise RuntimeError(f"Season {season_id} is not getting any closer to a finale.")
        stages_left -= 1
        _simulate_next_stage(season_id, timeline, db_path)
        timeline = _load(season_id, db_path)
    _commit(season_id, revision, timeline.last_id, db_path)
    return _summarise(timeline, start, timeline.last_id)


def _summarise(timeline: Timeline, start: int, end: int) -> Moved:
    finished: list[int] = []
    for week in sorted({event.week for event in timeline.events if event.week > 0}):
        week_end = timeline.week_end(week)
        if week_end is not None and start < week_end <= end:
            finished.append(week)
    return Moved(start=start, end=end, weeks=tuple(finished))


def require_caught_up(connection: sqlite3.Connection, season_id: int) -> None:
    """Refuse a change that would act on, or give away, unrevealed results."""
    if not Timeline.load(connection, season_id).at_end:
        raise NotCaughtUpError


def stay_at_end(connection: sqlite3.Connection, season_id: int) -> None:
    """Step over an event the viewer just caused, in the same transaction."""
    set_cursor(connection, season_id, last_event_id(connection, season_id))


__all__ = [
    "Moved",
    "NotCaughtUpError",
    "SeasonOverError",
    "StaleRevisionError",
    "move",
    "require_caught_up",
    "reveal_season",
    "stay_at_end",
]
