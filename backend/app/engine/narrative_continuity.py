"""Continuity context helpers for rule-based narrative templates."""

from __future__ import annotations

from collections.abc import Mapping
import re
import sqlite3
from typing import Any

from backend.app.engine.narrative_facts import SeasonHistory, optional_id
from backend.app.models.event import Event
from backend.app.models.houseguest import Houseguest

_CONTINUITY_PATTERN = re.compile(r"{continuity\.([a-zA-Z0-9_]+)}")


def _houseguest_name(houseguest_lookup: Mapping[int, Houseguest] | None, houseguest_id: int | None) -> str | None:
    """Resolve one houseguest name, or None when there is nobody to name."""
    if houseguest_id is None:
        return None
    houseguest = (houseguest_lookup or {}).get(houseguest_id)
    return houseguest.name if houseguest is not None else f"HG {houseguest_id}"


def build_continuity_context(
    event: Event,
    *,
    connection: sqlite3.Connection | None,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    history: SeasonHistory | None = None,
) -> dict[str, Any]:
    """Return continuity variables for one event render pass.

    Values stay None until the season has really produced them, so week 1 never
    claims that somebody left "last week".
    """
    history = history or SeasonHistory(event, connection)
    context: dict[str, Any] = {
        "continuity_last_evicted_name": None,
        # Weeks since that eviction: 1 means it really was last week.
        "continuity_weeks_since_eviction": None,
        # The latest HoH, which is the reigning one except during an HoH competition.
        "continuity_last_hoh_name": _houseguest_name(houseguest_lookup, history.last_hoh_id()),
        "continuity_previous_event_type": "none",
        "continuity_current_week_number": history.week_number,
    }
    last_eviction = history.last_eviction()
    if last_eviction is not None:
        context["continuity_last_evicted_name"] = _houseguest_name(
            houseguest_lookup, optional_id(last_eviction.data.get("evicted_id"))
        )
        context["continuity_weeks_since_eviction"] = history.week_number - last_eviction.week_number
    if connection is not None:
        prior_row = connection.execute(
            "SELECT event_type FROM events WHERE season_id = ? AND (? IS NULL OR id < ?) ORDER BY id DESC LIMIT 1;",
            (event.season_id, event.id, event.id),
        ).fetchone()
        if prior_row is not None:
            context["continuity_previous_event_type"] = str(prior_row["event_type"])
    return context


def resolve_continuity_placeholders(text: str, continuity_context: Mapping[str, Any]) -> str:
    """Resolve `{continuity.key}` placeholders with continuity context values."""
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = continuity_context.get(f"continuity_{key}", "Unknown")
        return str(value if value is not None else "Unknown")

    return _CONTINUITY_PATTERN.sub(_replace, text)


__all__ = ["build_continuity_context", "resolve_continuity_placeholders"]
