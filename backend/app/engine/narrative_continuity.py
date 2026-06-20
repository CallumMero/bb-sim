"""Continuity context helpers for rule-based narrative templates."""

from __future__ import annotations

import json
from collections.abc import Mapping
import re
import sqlite3
from typing import Any

from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest

_CONTINUITY_PATTERN = re.compile(r"{continuity\.([a-zA-Z0-9_]+)}")


def _event_type_value(event: Event) -> str:
    """Return normalized event type string."""
    if isinstance(event.event_type, EventType):
        return event.event_type.value
    return str(event.event_type).strip().lower()


def _houseguest_name(houseguest_lookup: Mapping[int, Houseguest] | None, houseguest_id: int | None) -> str:
    """Resolve one houseguest name from lookup when available."""
    if houseguest_id is None:
        return "Unknown"
    if houseguest_lookup is None:
        return f"HG {houseguest_id}"
    houseguest = houseguest_lookup.get(houseguest_id)
    return houseguest.name if houseguest is not None else f"HG {houseguest_id}"


def _fetch_previous_event_row(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    event_type: str,
    before_event_id: int | None,
) -> sqlite3.Row | None:
    """Return latest event row for one type before the current event id."""
    if before_event_id is None:
        return connection.execute(
            """
            SELECT *
            FROM events
            WHERE season_id = ?
              AND event_type = ?
            ORDER BY id DESC
            LIMIT 1;
            """,
            (season_id, event_type),
        ).fetchone()

    return connection.execute(
        """
        SELECT *
        FROM events
        WHERE season_id = ?
          AND event_type = ?
          AND id < ?
        ORDER BY id DESC
        LIMIT 1;
        """,
        (season_id, event_type, before_event_id),
    ).fetchone()


def _row_data(row: sqlite3.Row | None) -> dict[str, Any]:
    """Parse row data_json payload safely."""
    if row is None:
        return {}
    try:
        parsed = json.loads(str(row["data_json"]))
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def build_continuity_context(
    event: Event,
    *,
    connection: sqlite3.Connection | None,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
) -> dict[str, Any]:
    """Return continuity variables for one event render pass."""
    context: dict[str, Any] = {
        # `continuity_last_evicted_name` is intentionally None until a prior
        # eviction is found.  In week 1 there is no evictee, so any template
        # that references it must gate on a prior eviction existing (e.g.
        # continuity_current_week_number >= 2) rather than render "Unknown".
        "continuity_last_evicted_name": None,
        "continuity_last_hoh_name": "Unknown",
        "continuity_previous_event_type": "none",
        "continuity_current_week_number": 0,
    }

    if connection is None:
        return context

    before_event_id = event.id
    season_id = event.season_id

    eviction_row = _fetch_previous_event_row(
        connection,
        season_id=season_id,
        event_type=EventType.EVICTION.value,
        before_event_id=before_event_id,
    )
    eviction_data = _row_data(eviction_row)
    evicted_id_raw = eviction_data.get("evicted_id")
    evicted_id = int(evicted_id_raw) if evicted_id_raw is not None else None
    # Only populate when a real prior evictee exists; otherwise leave None so
    # week-1 narration never renders "Last week, Unknown left."
    if evicted_id is not None:
        context["continuity_last_evicted_name"] = _houseguest_name(houseguest_lookup, evicted_id)

    competition_row = _fetch_previous_event_row(
        connection,
        season_id=season_id,
        event_type=EventType.COMPETITION.value,
        before_event_id=before_event_id,
    )
    comp_data = _row_data(competition_row)
    winner_id_raw = comp_data.get("winner_id")
    winner_id = int(winner_id_raw) if winner_id_raw is not None else None
    context["continuity_last_hoh_name"] = _houseguest_name(houseguest_lookup, winner_id)

    if before_event_id is None:
        prior_row = connection.execute(
            """
            SELECT event_type
            FROM events
            WHERE season_id = ?
            ORDER BY id DESC
            LIMIT 1;
            """,
            (season_id,),
        ).fetchone()
    else:
        prior_row = connection.execute(
            """
            SELECT event_type
            FROM events
            WHERE season_id = ?
              AND id < ?
            ORDER BY id DESC
            LIMIT 1;
            """,
            (season_id, before_event_id),
        ).fetchone()
    if prior_row is not None:
        context["continuity_previous_event_type"] = str(prior_row["event_type"])

    if event.week_id is not None:
        week_row = connection.execute(
            """
            SELECT week_number
            FROM weeks
            WHERE id = ?;
            """,
            (event.week_id,),
        ).fetchone()
        if week_row is not None and week_row["week_number"] is not None:
            context["continuity_current_week_number"] = int(week_row["week_number"])

    return context


def resolve_continuity_placeholders(text: str, continuity_context: Mapping[str, Any]) -> str:
    """Resolve `{continuity.key}` placeholders with continuity context values."""
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = continuity_context.get(f"continuity_{key}", "Unknown")
        return str(value if value is not None else "Unknown")

    return _CONTINUITY_PATTERN.sub(_replace, text)


__all__ = ["build_continuity_context", "resolve_continuity_placeholders"]
