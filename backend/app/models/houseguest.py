"""Houseguest model definitions."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, computed_field

from backend.app.models.attributes import AttributeSet


class HouseguestStatus(str, Enum):
    """Lifecycle status values for a houseguest."""

    ACTIVE = "active"
    EVICTED = "evicted"
    JURY = "jury"


class Houseguest(BaseModel):
    """Represents a houseguest in season state."""

    id: int = Field(gt=0)
    season_id: int = Field(gt=0)
    name: str = Field(min_length=1)
    age: int = Field(gt=0)
    hometown: str = Field(min_length=1)
    occupation: str = Field(min_length=1)
    archetype: str = Field(min_length=1)
    status: HouseguestStatus = HouseguestStatus.ACTIVE
    eviction_week: int | None = Field(default=None, ge=1)
    finish_position: int | None = Field(default=None, ge=1)
    threat_heat: float = Field(default=0.0, ge=0.0, le=100.0)
    winning_streak: int = Field(default=0, ge=0)
    streak_last_win_week: int | None = Field(default=None, ge=1)
    drift_total_delta: float = 0.0
    drift_total_magnitude: float = Field(default=0.0, ge=0.0)
    drift_last_week_magnitude: float = Field(default=0.0, ge=0.0)
    drift_last_week: int | None = Field(default=None, ge=1)
    attributes: AttributeSet

    @computed_field
    @property
    def secondary_archetype(self) -> str:
        """Describe the viewed base scores without changing the saved casting label."""
        # Import lazily because the generation package also constructs Houseguests.
        from backend.app.generation.archetypes import secondary_label

        scores = {key: stat.base_value for key, stat in self.attributes.attributes.items()}
        return secondary_label(scores, self.archetype)

    @property
    def is_active(self) -> bool:
        """Return True when the houseguest is active in the game."""
        return self.status == HouseguestStatus.ACTIVE

    @property
    def is_evicted(self) -> bool:
        """Return True when the houseguest has been evicted."""
        return self.status == HouseguestStatus.EVICTED

    @property
    def is_jury(self) -> bool:
        """Return True when the houseguest is in the jury phase."""
        return self.status == HouseguestStatus.JURY

    @property
    def physical_average(self) -> float:
        """Return the average physical attribute score."""
        return self.attributes.get_physical_avg()

    @property
    def mental_average(self) -> float:
        """Return the average mental attribute score."""
        return self.attributes.get_mental_avg()

    @property
    def social_average(self) -> float:
        """Return the average social attribute score."""
        return self.attributes.get_social_avg()

    @property
    def strategic_average(self) -> float:
        """Return the average strategic attribute score."""
        return self.attributes.get_strategic_avg()
