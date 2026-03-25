"""Modifier model definitions."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from backend.app.models.attributes import AttributeName


class Modifier(BaseModel):
    """Represents a temporary stat modifier."""

    id: int | None = Field(default=None, gt=0)
    houseguest_id: int = Field(gt=0)
    source_event_id: int | None = Field(default=None, gt=0)
    stat_name: AttributeName
    magnitude: float
    duration_days: int = Field(gt=0)
    days_remaining: int = Field(ge=0)
    decay_per_day: float

    @model_validator(mode="after")
    def _validate_days_remaining(self) -> "Modifier":
        """Ensure days remaining never exceeds configured duration."""
        if self.days_remaining > self.duration_days:
            raise ValueError("days_remaining cannot exceed duration_days.")
        return self

    @property
    def is_active(self) -> bool:
        """Return True when the modifier still has active duration."""
        return self.days_remaining > 0
