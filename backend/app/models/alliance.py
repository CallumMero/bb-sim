"""Alliance model definitions."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

ALLIANCE_EXPOSED_THRESHOLD: float = 25.0


class AllianceStatus(str, Enum):
    """Lifecycle status values for an alliance."""

    ACTIVE = "active"
    DISSOLVED = "dissolved"


class Alliance(BaseModel):
    """Represents a game alliance."""

    id: int = Field(gt=0)
    season_id: int = Field(gt=0)
    name: str = Field(min_length=1)
    formation_week: int = Field(ge=0)
    member_ids: list[int] = Field(default_factory=list)
    strength: float
    secrecy: float
    status: AllianceStatus = AllianceStatus.ACTIVE
    dissolved_week: int | None = Field(default=None, ge=1)

    @property
    def size(self) -> int:
        """Return the number of alliance members."""
        return len(self.member_ids)

    @property
    def is_active(self) -> bool:
        """Return True when the alliance is active."""
        return self.status == AllianceStatus.ACTIVE

    @property
    def is_dissolved(self) -> bool:
        """Return True when the alliance has been dissolved."""
        return self.status == AllianceStatus.DISSOLVED

    @property
    def is_exposed(self) -> bool:
        """Return True when secrecy drops below the exposure threshold."""
        return self.secrecy < ALLIANCE_EXPOSED_THRESHOLD
