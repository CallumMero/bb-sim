"""One season's stored events seen as a sequence of viewing stops.

Everything here is a pure function of the event list and a position in it. The
viewer-facing payload (`Timeline.viewing`) only ever describes the part already
revealed: it must read the same whether or not anything is stored after it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import json
import sqlite3
from typing import Any, Literal

from backend.app.engine.rules import rules_for_config
from backend.app.engine.story import is_story_beat
from backend.app.models.event import EventType
from backend.app.viewing.cursor import get_cursor

Control = Literal["event", "competition", "ceremony", "day", "week"]

_FINALE_TYPES: frozenset[str] = frozenset({EventType.JURY_VOTE.value, EventType.FINALE.value})
_CEREMONY_TYPES: frozenset[str] = frozenset(
    {EventType.NOMINATION.value, EventType.VETO_CEREMONY.value, EventType.EVICTION.value}
)
# Events whose data the viewing layer itself needs. Everything else stays unparsed.
_PARSED_TYPES: tuple[str, ...] = (
    EventType.COMPETITION.value,
    EventType.NOMINATION.value,
    EventType.VETO_CEREMONY.value,
    EventType.EVICTION.value,
    EventType.TWIST.value,
    EventType.JURY_VOTE.value,
)
_PHASE_LABELS: dict[str, str] = {
    "preseason": "Pre-season",
    "hoh": "Head of Household",
    "nominations": "Nominations",
    "veto_competition": "Veto Competition",
    "veto_ceremony": "Veto Ceremony",
    "eviction": "Eviction",
    "finale": "Finale",
    "complete": "Season Complete",
}
_FINAL_THREE_LABELS: dict[str, str] = {
    "hoh": "Final Head of Household",
    "nominations": "Final Nominations",
    "eviction": "Final Eviction",
}


class SeasonNotFoundError(LookupError):
    """The requested season does not exist."""


@dataclass(frozen=True)
class TimelineEvent:
    """One stored event, placed in its week."""

    id: int
    type: str
    week: int  # 0 before the first week.
    day: int  # Never goes backwards inside a week.
    is_finale: bool  # Belongs to the jury vote and finale, after the last week.
    is_beat: bool
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def segment(self) -> tuple[int, bool]:
        """Return the unit this event completes: its week, or the finale."""
        return (self.week, self.is_finale)


def decode_object(payload: str | None) -> dict[str, Any]:
    """Decode JSON text into a dict, treating anything else as empty."""
    try:
        decoded = json.loads(payload or "{}")
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def lines_with_week(
    connection: sqlite3.Connection, season_id: int, week_by_event: dict[int, int]
) -> list[tuple[dict[str, Any], int]]:
    """Return a season's narration with the week each line was written in.

    `week_id` may only repeat the week of the event a line is about. Lines are
    stored in writing order, so one that follows week 5 lines was written in week
    5 at the earliest, even when it is about week 3.
    """
    lines: list[tuple[dict[str, Any], int]] = []
    written = 0
    for row in connection.execute(
        """
        SELECT nl.*, w.week_number AS stored_week FROM narrative_log nl
        LEFT JOIN weeks w ON w.id = nl.week_id
        LEFT JOIN events e ON e.id = nl.event_id
        WHERE w.season_id = ? OR e.season_id = ?
        ORDER BY nl.id ASC;
        """,
        (season_id, season_id),
    ):
        line = dict(row)
        about = week_by_event.get(line["event_id"], 0) if line["event_id"] is not None else 0
        written = max(written, about, int(line.pop("stored_week") or 0))
        lines.append((line, written))
    return lines


@dataclass(frozen=True)
class Timeline:
    """A season's events plus how far the viewer has got."""

    season_id: int
    status: str
    config: dict[str, Any]
    houseguest_count: int
    events: tuple[TimelineEvent, ...]
    position: int
    revision: int
    whole_weeks: bool
    lines: tuple[tuple[dict[str, Any], int], ...]  # Narration and the week it was written in.

    @classmethod
    def load(cls, connection: sqlite3.Connection, season_id: int) -> Timeline:
        """Read one season's events and cursor."""
        season = connection.execute(
            "SELECT status, config_json, rng_seed, houseguest_count FROM seasons WHERE id = ?;", (season_id,)
        ).fetchone()
        if season is None:
            raise SeasonNotFoundError(f"Season {season_id} not found.")
        config = decode_object(season["config_json"])
        if season["rng_seed"] is not None:
            config.setdefault("seed", int(season["rng_seed"]))
            config.setdefault("rng_seed", int(season["rng_seed"]))
        complete = str(season["status"]) == "complete"
        placeholders = ", ".join("?" for _ in _PARSED_TYPES)

        placed: list[tuple[int, str, int, int, bool, dict[str, Any]]] = []
        week, day, finale_started = 0, 0, False
        for row in connection.execute(
            f"""
            SELECT e.id, e.day_number, e.event_type, w.week_number,
                   CASE WHEN e.event_type IN ({placeholders}) THEN e.data_json END AS data_json
            FROM events e
            LEFT JOIN weeks w ON w.id = e.week_id
            WHERE e.season_id = ?
            ORDER BY e.id ASC;
            """,
            (*_PARSED_TYPES, season_id),
        ):
            kind = str(row["event_type"])
            # The finale is stored under the last week but watched after it.
            finale_started = finale_started or (complete and kind in _FINALE_TYPES)
            if not finale_started and row["week_number"] is not None and int(row["week_number"]) > week:
                week, day = int(row["week_number"]), 0
            if not finale_started:
                day = max(day, int(row["day_number"]))
            placed.append((int(row["id"]), kind, week, day, finale_started, decode_object(row["data_json"])))

        lines = lines_with_week(connection, season_id, {event_id: week for event_id, _, week, *_ in placed})
        # A line written in a later week does not turn an old event into a new stop.
        narrated = {(line["event_id"], written) for line, written in lines}
        events: list[TimelineEvent] = []
        for event_id, kind, week, day, is_finale, data in placed:
            is_beat = is_story_beat(kind, (event_id, week) in narrated)
            events.append(TimelineEvent(event_id, kind, week, day, is_finale, is_beat, data))

        cursor = get_cursor(connection, season_id)
        # Nothing before the first week is ever a surprise.
        preseason_end = max((event.id for event in events if event.week == 0 and not event.is_finale), default=0)
        whole_weeks = bool(
            config.get("twist_schedule") or config.get("double_eviction_weeks") or config.get("active_secret_power")
        ) or any(event.type == EventType.TWIST.value for event in events)
        return cls(
            season_id=season_id,
            status=str(season["status"]),
            config=config,
            houseguest_count=int(season["houseguest_count"]),
            events=tuple(events),
            position=max(cursor.event_id, preseason_end),
            revision=cursor.revision,
            whole_weeks=whole_weeks,
            lines=tuple(lines),
        )

    @property
    def last_id(self) -> int:
        return self.events[-1].id if self.events else 0

    @property
    def at_end(self) -> bool:
        """Return True when everything simulated has been revealed."""
        return self.position >= self.last_id

    @property
    def revealed(self) -> tuple[TimelineEvent, ...]:
        return tuple(event for event in self.events if event.id <= self.position)

    @property
    def viewed_week(self) -> int:
        return self.revealed[-1].week if self.revealed else 0

    @property
    def season_revealed(self) -> bool:
        return self.status == "complete" and self.at_end

    def week_end(self, week: int) -> int | None:
        """Return the last event of a week, or None when the week is not stored."""
        return max((event.id for event in self.events if event.week == week and not event.is_finale), default=None)

    @property
    def last_complete_week(self) -> int:
        """Return the newest week watched to its end (0 = none)."""
        end = self.week_end(self.viewed_week)
        return self.viewed_week if end is not None and end <= self.position else max(0, self.viewed_week - 1)

    @property
    def week_complete(self) -> bool:
        return self.viewed_week > 0 and self.last_complete_week == self.viewed_week

    def next_stop(self, control: Control, position: int) -> int | None:
        """Return where a control moves from `position`, or None when it must be simulated first."""
        remaining = [event for event in self.events if event.id > position]
        if not remaining:
            return None
        if control == "week":
            return self._segment_end(remaining[0])
        if control == "day":
            seen = next((event for event in reversed(self.events) if event.id <= position), None)
            target: TimelineEvent | None = self._day_target(remaining, seen)
        else:
            wanted: Callable[[TimelineEvent], bool] = {
                "event": lambda event: event.is_beat,
                "competition": lambda event: event.type == EventType.COMPETITION.value,
                "ceremony": lambda event: event.type in _CEREMONY_TYPES,
            }[control]
            target = next(
                (event for event in remaining if wanted(event) or event.type == EventType.FINALE.value), None
            )
        return None if target is None else self._settle(target)

    @staticmethod
    def _day_target(remaining: list[TimelineEvent], seen: TimelineEvent | None) -> TimelineEvent:
        """Return the last event of the current day, or of the next one if this day has nothing left to show."""
        first = remaining[0]
        if first.is_finale:
            return remaining[-1]
        same_week = [event for event in remaining if event.segment == first.segment]
        day = first.day
        rest_of_day = [event for event in same_week if event.day == day]
        already_there = seen is not None and seen.segment == first.segment and seen.day == day
        if already_there and not any(event.is_beat for event in rest_of_day) and same_week[-1].day > day:
            day = next(event.day for event in same_week if event.day > day)
        return [event for event in same_week if event.day == day][-1]

    def _segment_end(self, event: TimelineEvent) -> int:
        return max(other.id for other in self.events if other.segment == event.segment)

    def _settle(self, target: TimelineEvent) -> int:
        """Run on to the end of the week when nothing worth stopping for is left in it."""
        end = self._segment_end(target)
        if self.whole_weeks:
            return end
        more = any(event.is_beat for event in self.events if target.id < event.id <= end)
        return target.id if more else end

    def viewing(self) -> dict[str, Any]:
        """Return the public position. Built from revealed events only."""
        revealed = self.revealed
        week = self.viewed_week
        landmarks = [event for event in revealed if event.week == week and self._phase_of(event) is not None]
        phase = "preseason" if week == 0 else "hoh"
        label = _PHASE_LABELS[phase]
        if landmarks:
            phase = str(self._phase_of(landmarks[-1]))
            label = _PHASE_LABELS[phase]
            if landmarks[-1].data.get("round") == "final_three":
                label = _FINAL_THREE_LABELS.get(phase, label)
        if self.season_revealed:
            phase, label = "complete", _PHASE_LABELS["complete"]
        return {
            "season_id": self.season_id,
            "revision": self.revision,
            "week_number": week,
            "day_number": revealed[-1].day if revealed and week > 0 else 0,
            "phase": phase,
            "phase_label": label,
            "week_complete": self.week_complete,
            "season_revealed": self.season_revealed,
            "next_step": self._next_step(revealed),
        }

    @staticmethod
    def _phase_of(event: TimelineEvent) -> str | None:
        if event.is_finale:
            return "finale"
        if event.type == EventType.COMPETITION.value:
            return {"hoh": "hoh", "veto": "veto_competition"}.get(str(event.data.get("comp_type")))
        return {
            EventType.NOMINATION.value: "nominations",
            EventType.VETO_CEREMONY.value: "veto_ceremony",
            EventType.EVICTION.value: "eviction",
        }.get(event.type)

    def _next_step(self, revealed: tuple[TimelineEvent, ...]) -> str:
        """Say what the next press does. At a week boundary, never hint that later results are stored."""
        if self.season_revealed:
            return "none"
        if any(event.is_finale for event in revealed) or (self.viewed_week > 0 and not self.week_complete):
            return "reveal"
        evictions = sum(event.type == EventType.EVICTION.value for event in revealed)
        returns = sum(
            event.data.get("twist_type") == "battle_back" and event.data.get("winner_id") is not None
            for event in revealed
        )
        remaining = self.houseguest_count - evictions + returns
        return "finale" if remaining <= rules_for_config(self.config).finale_threshold else "simulate_week"


def current_position(connection: sqlite3.Connection, season_id: int) -> tuple[int, str]:
    """Return a season's viewed week and status without loading everything when nothing is hidden."""
    row = connection.execute(
        """
        SELECT s.status, s.current_week, COALESCE(c.event_id, 0) AS event_id,
               (SELECT COALESCE(MAX(id), 0) FROM events WHERE season_id = s.id) AS last_id
        FROM seasons s LEFT JOIN viewer_cursors c ON c.season_id = s.id
        WHERE s.id = ?;
        """,
        (season_id,),
    ).fetchone()
    if row is None:
        raise SeasonNotFoundError(f"Season {season_id} not found.")
    if int(row["event_id"]) >= int(row["last_id"]):
        return int(row["current_week"]), str(row["status"])
    timeline = Timeline.load(connection, season_id)
    if timeline.at_end:
        return int(row["current_week"]), str(row["status"])
    return timeline.viewed_week, "active"


__all__ = [
    "Control",
    "SeasonNotFoundError",
    "Timeline",
    "TimelineEvent",
    "current_position",
    "decode_object",
    "lines_with_week",
]
