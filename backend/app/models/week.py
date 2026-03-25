"""Week model definitions."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from backend.app.models.event import Event


class WeekStatus(str, Enum):
    """Week lifecycle status values."""

    PENDING = "pending"
    ACTIVE = "active"
    COMPLETE = "complete"


class Week(BaseModel):
    """Represents one simulated week of gameplay."""

    id: int = Field(gt=0)
    season_id: int = Field(gt=0)
    week_number: int = Field(ge=1)
    hoh_id: int | None = Field(default=None, gt=0)
    nominee_1_id: int | None = Field(default=None, gt=0)
    nominee_2_id: int | None = Field(default=None, gt=0)
    veto_winner_id: int | None = Field(default=None, gt=0)
    veto_used: bool = False
    replacement_nominee_id: int | None = Field(default=None, gt=0)
    evicted_id: int | None = Field(default=None, gt=0)
    is_double_eviction: bool = False
    status: WeekStatus = WeekStatus.PENDING
    events: list[Event] = Field(default_factory=list)
