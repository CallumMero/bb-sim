"""Tests covering enum behavior across core models."""

from __future__ import annotations

from backend.app.models.alliance import Alliance, AllianceStatus
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.competition import (
    Competition,
    CompetitionCategory,
    CompetitionEntry,
    CompetitionType,
)
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.modifier import Modifier
from backend.app.models.season import Season, SeasonStatus
from backend.app.models.week import Week, WeekStatus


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


def test_competition_category_enum_has_6_members() -> None:
    """CompetitionCategory should include exactly six categories."""
    assert len(CompetitionCategory) == 6


def test_all_enums_serialize_to_strings() -> None:
    """All core enums should serialize to string values in JSON mode."""
    attribute = Attribute(
        houseguest_id=1,
        stat_name=AttributeName.STRENGTH,
        base_value=75,
        current_value=80.0,
    )
    houseguest = Houseguest(
        id=1,
        season_id=1,
        name="Enum Tester",
        age=30,
        hometown="Seattle, WA",
        occupation="Teacher",
        archetype="social_butterfly",
        status=HouseguestStatus.ACTIVE,
        attributes=_build_attribute_set(houseguest_id=1),
    )
    competition = Competition(
        id=1,
        week_id=1,
        comp_type=CompetitionType.HOH,
        category=CompetitionCategory.PHYSICAL,
        entries=[CompetitionEntry(houseguest_id=1, raw_score=70.0, probability=1.0, final_rank=1)],
        winner_id=1,
        roll_value=0.42,
    )
    alliance = Alliance(
        id=1,
        season_id=1,
        name="The Core",
        formation_week=1,
        member_ids=[1],
        strength=60.0,
        secrecy=40.0,
        status=AllianceStatus.ACTIVE,
    )
    event = Event(
        id=1,
        season_id=1,
        week_id=1,
        day_number=1,
        event_type=EventType.COMPETITION,
        description="Competition started.",
        involved_houseguests=[1],
        data={},
    )
    modifier = Modifier(
        id=1,
        houseguest_id=1,
        source_event_id=1,
        stat_name=AttributeName.COMPOSURE,
        magnitude=-10.0,
        duration_days=3,
        days_remaining=3,
        decay_per_day=-3.33,
    )
    week = Week(
        id=1,
        season_id=1,
        week_number=1,
        status=WeekStatus.PENDING,
        events=[event],
    )
    season = Season(
        id=1,
        name="Season 1",
        status=SeasonStatus.SETUP,
        houseguest_count=1,
        current_week=0,
        config={},
        houseguests=[houseguest],
    )

    assert attribute.model_dump(mode="json")["stat_name"] == "strength"
    assert houseguest.model_dump(mode="json")["status"] == "active"
    assert competition.model_dump(mode="json")["comp_type"] == "hoh"
    assert competition.model_dump(mode="json")["category"] == "physical"
    assert alliance.model_dump(mode="json")["status"] == "active"
    assert event.model_dump(mode="json")["event_type"] == "competition"
    assert modifier.model_dump(mode="json")["stat_name"] == "composure"
    assert week.model_dump(mode="json")["status"] == "pending"
    assert season.model_dump(mode="json")["status"] == "setup"
