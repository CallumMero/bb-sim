"""Attribute models and enums used by the simulation."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator

MIN_ATTRIBUTE_VALUE: float = 1.0
MAX_ATTRIBUTE_VALUE: float = 100.0


class AttributeName(str, Enum):
    """All supported attribute names."""

    STRENGTH = "strength"
    ENDURANCE = "endurance"
    AGILITY = "agility"
    STAMINA = "stamina"
    INTELLIGENCE = "intelligence"
    MEMORY = "memory"
    CREATIVITY = "creativity"
    FOCUS = "focus"
    CHARISMA = "charisma"
    PERSUASION = "persuasion"
    DECEPTIVENESS = "deceptiveness"
    PERCEPTIVENESS = "perceptiveness"
    EMPATHY = "empathy"
    GAME_AWARENESS = "game_awareness"
    ADAPTABILITY = "adaptability"
    RISK_TOLERANCE = "risk_tolerance"
    LOYALTY = "loyalty"
    COMPOSURE = "composure"


class AttributeCategory(str, Enum):
    """High-level grouping for attributes."""

    PHYSICAL = "physical"
    MENTAL = "mental"
    SOCIAL = "social"
    STRATEGIC = "strategic"


ATTRIBUTE_CATEGORIES: dict[AttributeName, AttributeCategory] = {
    AttributeName.STRENGTH: AttributeCategory.PHYSICAL,
    AttributeName.ENDURANCE: AttributeCategory.PHYSICAL,
    AttributeName.AGILITY: AttributeCategory.PHYSICAL,
    AttributeName.STAMINA: AttributeCategory.PHYSICAL,
    AttributeName.INTELLIGENCE: AttributeCategory.MENTAL,
    AttributeName.MEMORY: AttributeCategory.MENTAL,
    AttributeName.CREATIVITY: AttributeCategory.MENTAL,
    AttributeName.FOCUS: AttributeCategory.MENTAL,
    AttributeName.CHARISMA: AttributeCategory.SOCIAL,
    AttributeName.PERSUASION: AttributeCategory.SOCIAL,
    AttributeName.DECEPTIVENESS: AttributeCategory.SOCIAL,
    AttributeName.PERCEPTIVENESS: AttributeCategory.SOCIAL,
    AttributeName.EMPATHY: AttributeCategory.STRATEGIC,
    AttributeName.GAME_AWARENESS: AttributeCategory.STRATEGIC,
    AttributeName.ADAPTABILITY: AttributeCategory.STRATEGIC,
    AttributeName.RISK_TOLERANCE: AttributeCategory.STRATEGIC,
    AttributeName.LOYALTY: AttributeCategory.STRATEGIC,
    AttributeName.COMPOSURE: AttributeCategory.STRATEGIC,
}


def _clamp_attribute_value(value: float) -> float:
    """Clamp an attribute value to the allowed range."""
    return max(MIN_ATTRIBUTE_VALUE, min(MAX_ATTRIBUTE_VALUE, value))


class Attribute(BaseModel):
    """One attribute score for a single houseguest."""

    houseguest_id: int = Field(gt=0)
    stat_name: AttributeName
    base_value: int = Field(ge=int(MIN_ATTRIBUTE_VALUE), le=int(MAX_ATTRIBUTE_VALUE))
    current_value: float

    @property
    def effective_value(self) -> float:
        """Return the current value clamped to the valid bounds."""
        return _clamp_attribute_value(self.current_value)


class AttributeSet(BaseModel):
    """Container for all attributes for one houseguest."""

    attributes: dict[AttributeName, Attribute]

    @model_validator(mode="after")
    def _validate_complete_attribute_set(self) -> "AttributeSet":
        """Validate that all 18 attributes exist and belong to one houseguest."""
        expected_names = set(AttributeName)
        actual_names = set(self.attributes.keys())
        if actual_names != expected_names:
            missing = sorted(name.value for name in expected_names - actual_names)
            extra = sorted(name.value for name in actual_names - expected_names)
            raise ValueError(f"AttributeSet must include exactly all 18 attributes. missing={missing}, extra={extra}")

        houseguest_ids = {attribute.houseguest_id for attribute in self.attributes.values()}
        if len(houseguest_ids) != 1:
            raise ValueError("All attributes in an AttributeSet must belong to the same houseguest.")

        return self

    def get(self, stat_name: AttributeName) -> Attribute:
        """Return the attribute object for a stat name."""
        return self.attributes[stat_name]

    def set_base(self, stat_name: AttributeName, value: int) -> None:
        """Update the base value for a stat."""
        if value < int(MIN_ATTRIBUTE_VALUE) or value > int(MAX_ATTRIBUTE_VALUE):
            raise ValueError(
                f"Attribute base value must be between {int(MIN_ATTRIBUTE_VALUE)} and {int(MAX_ATTRIBUTE_VALUE)}."
            )
        self.attributes[stat_name].base_value = value

    def _get_average_for_category(self, category: AttributeCategory) -> float:
        """Return the average effective value for all attributes in a category."""
        category_values = [
            attribute.effective_value
            for stat_name, attribute in self.attributes.items()
            if ATTRIBUTE_CATEGORIES[stat_name] == category
        ]
        return sum(category_values) / len(category_values)

    def get_physical_avg(self) -> float:
        """Return the average effective physical score."""
        return self._get_average_for_category(AttributeCategory.PHYSICAL)

    def get_mental_avg(self) -> float:
        """Return the average effective mental score."""
        return self._get_average_for_category(AttributeCategory.MENTAL)

    def get_social_avg(self) -> float:
        """Return the average effective social score."""
        return self._get_average_for_category(AttributeCategory.SOCIAL)

    def get_strategic_avg(self) -> float:
        """Return the average effective strategic score."""
        return self._get_average_for_category(AttributeCategory.STRATEGIC)
