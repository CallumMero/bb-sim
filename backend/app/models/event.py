"""Event model definitions."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EventType(str, Enum):
    """Canonical event types emitted by the simulation."""

    COMPETITION = "competition"
    NOMINATION = "nomination"
    VETO_CEREMONY = "veto_ceremony"
    EVICTION = "eviction"
    ARGUMENT = "argument"
    BONDING = "bonding"
    ALLIANCE_FORMED = "alliance_formed"
    ALLIANCE_DISSOLVED = "alliance_dissolved"
    BETRAYAL = "betrayal"
    DIARY_ROOM = "diary_room"
    TWIST = "twist"
    HAVE_NOT_SELECTION = "have_not_selection"
    JURY_VOTE = "jury_vote"
    FINALE = "finale"


class Event(BaseModel):
    """Represents one simulation event."""

    id: int | None = Field(default=None, gt=0)
    season_id: int = Field(gt=0)
    week_id: int | None = Field(default=None, gt=0)
    day_number: int = Field(ge=1)
    event_type: EventType
    description: str = Field(min_length=1)
    involved_houseguests: list[int] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None

    def involves_houseguest(self, houseguest_id: int) -> bool:
        """Return True when a houseguest is involved in the event."""
        return houseguest_id in self.involved_houseguests
