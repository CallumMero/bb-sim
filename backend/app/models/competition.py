"""Competition models and enums."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class CompetitionCategory(str, Enum):
    """Competition categories used by the probability engine."""

    PURE_STRENGTH = "pure_strength"
    ENDURANCE = "endurance"
    PHYSICAL = "physical"
    OBSTACLE = "obstacle"
    MENTAL = "mental"
    SKILL = "skill"
    ENDURANCE_MENTAL = "endurance_mental"
    PHYSICAL_MENTAL = "physical_mental"
    SOCIAL = "social"
    FULL_BLEND = "full_blend"
    CRAPSHOOT = "crapshoot"


class CompetitionType(str, Enum):
    """Competition types represented in weekly flow."""

    HOH = "hoh"
    VETO = "veto"
    SPECIAL = "special"


class CompetitionEntry(BaseModel):
    """One houseguest's entry in a competition."""

    houseguest_id: int = Field(gt=0)
    raw_score: float
    probability: float = Field(ge=0.0, le=1.0)
    final_rank: int | None = Field(default=None, ge=1)


class Competition(BaseModel):
    """Competition result model with full probability context."""

    id: int = Field(gt=0)
    week_id: int = Field(gt=0)
    comp_type: CompetitionType
    category: CompetitionCategory
    entries: list[CompetitionEntry] = Field(default_factory=list)
    winner_id: int | None = Field(default=None, gt=0)
    roll_value: float = Field(ge=0.0, le=1.0)

    def get_entry(self, houseguest_id: int) -> CompetitionEntry | None:
        """Return one entry by houseguest id when present."""
        for entry in self.entries:
            if entry.houseguest_id == houseguest_id:
                return entry
        return None
