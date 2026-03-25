"""Tests for attribute and houseguest models."""

from __future__ import annotations

from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return a complete 18-attribute set for test setup."""
    attributes: dict[AttributeName, Attribute] = {}
    for attribute_name in AttributeName:
        attributes[attribute_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=attribute_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def test_attribute_name_enum_has_18_members() -> None:
    """AttributeName should include exactly 18 stats."""
    assert len(AttributeName) == 18


def test_houseguest_physical_average_returns_expected_value() -> None:
    """Houseguest.physical_average should proxy AttributeSet physical average."""
    attribute_set = _build_attribute_set(houseguest_id=1)
    attribute_set.attributes[AttributeName.STRENGTH].current_value = 100.0
    attribute_set.attributes[AttributeName.ENDURANCE].current_value = 80.0
    attribute_set.attributes[AttributeName.AGILITY].current_value = 60.0
    attribute_set.attributes[AttributeName.STAMINA].current_value = 40.0

    houseguest = Houseguest(
        id=1,
        season_id=1,
        name="Test Houseguest",
        age=28,
        hometown="Vancouver, BC",
        occupation="Engineer",
        archetype="strategist",
        attributes=attribute_set,
    )

    assert houseguest.physical_average == 70.0
