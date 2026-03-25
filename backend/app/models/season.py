"""Season model definitions."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from backend.app.models.houseguest import Houseguest, HouseguestStatus


class SeasonStatus(str, Enum):
    """Lifecycle status values for a season."""

    SETUP = "setup"
    ACTIVE = "active"
    COMPLETE = "complete"


class Season(BaseModel):
    """Represents one configured season and current in-memory state."""

    id: int = Field(gt=0)
    name: str = Field(min_length=1)
    status: SeasonStatus = SeasonStatus.SETUP
    houseguest_count: int = Field(gt=0)
    current_week: int = Field(default=0, ge=0)
    config: dict[str, Any] = Field(default_factory=dict)
    houseguests: list[Houseguest] = Field(default_factory=list)

    @property
    def is_active(self) -> bool:
        """Return True when the season is currently active."""
        return self.status == SeasonStatus.ACTIVE

    @property
    def is_complete(self) -> bool:
        """Return True when the season is complete."""
        return self.status == SeasonStatus.COMPLETE

    @property
    def active_houseguests(self) -> list[Houseguest]:
        """Return all houseguests currently marked active."""
        return [
            houseguest
            for houseguest in self.houseguests
            if houseguest.status == HouseguestStatus.ACTIVE
        ]
