"""Tests for attribute models and Section 7 attribute engine logic."""

from __future__ import annotations

import pytest

from backend.app.engine.attributes import (
    VISIBLE_ATTRIBUTES,
    get_competition_scores,
    get_effective_attributes,
    get_visible_attributes,
    get_vote_scores,
)
from backend.app.engine.probability import calculate_probability_distribution
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.competition import CompetitionCategory
from backend.app.models.houseguest import Houseguest
from backend.app.models.modifier import Modifier
from backend.app.models.relationship import Relationship, RelationshipNetwork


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


def _build_houseguest(houseguest_id: int, name: str) -> Houseguest:
    """Return a baseline houseguest for engine-focused tests."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=28,
        hometown="Vancouver, BC",
        occupation="Engineer",
        archetype="strategist",
        attributes=_build_attribute_set(houseguest_id),
    )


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


def test_get_effective_attributes_applies_strength_modifier() -> None:
    """+10 Strength modifier should produce base + 10 current value."""
    houseguest = _build_houseguest(houseguest_id=1, name="Modifier Test")
    modifier = Modifier(
        id=1,
        houseguest_id=1,
        source_event_id=1,
        stat_name=AttributeName.STRENGTH,
        magnitude=10.0,
        duration_days=3,
        days_remaining=3,
        decay_per_day=0.0,
    )

    effective = get_effective_attributes(houseguest, [modifier])
    assert effective.get(AttributeName.STRENGTH).current_value == 60.0


def test_get_effective_attributes_clamps_to_100() -> None:
    """95 base + 10 modifier should clamp to 100."""
    houseguest = _build_houseguest(houseguest_id=1, name="Clamp Test")
    houseguest.attributes.set_base(AttributeName.STRENGTH, 95)
    modifier = Modifier(
        id=2,
        houseguest_id=1,
        source_event_id=1,
        stat_name=AttributeName.STRENGTH,
        magnitude=10.0,
        duration_days=2,
        days_remaining=2,
        decay_per_day=0.0,
    )

    effective = get_effective_attributes(houseguest, [modifier])
    assert effective.get(AttributeName.STRENGTH).current_value == 100.0


def test_get_competition_scores_endurance_uses_expected_weights() -> None:
    """ENDURANCE category should use pure-endurance weighting."""
    houseguest = _build_houseguest(houseguest_id=1, name="Comp Score Test")
    houseguest.attributes.set_base(AttributeName.ENDURANCE, 80)
    houseguest.attributes.set_base(AttributeName.STAMINA, 60)
    houseguest.attributes.set_base(AttributeName.COMPOSURE, 40)
    houseguest.attributes.set_base(AttributeName.FOCUS, 20)

    scores = get_competition_scores(
        houseguests=[houseguest],
        category=CompetitionCategory.ENDURANCE,
        modifier_map={},
    )

    assert scores[0][0] == houseguest.id
    assert scores[0][1] == pytest.approx(80.0, abs=1e-10)


def test_get_vote_scores_produce_reasonable_eviction_probabilities() -> None:
    """Vote scoring should make an outsider threat more likely to be evicted."""
    voter = _build_houseguest(houseguest_id=1, name="Voter")
    nominee_a = _build_houseguest(houseguest_id=2, name="Nominee A")
    nominee_b = _build_houseguest(houseguest_id=3, name="Nominee B")

    nominee_a.attributes.set_base(AttributeName.STRENGTH, 40)
    nominee_a.attributes.set_base(AttributeName.ENDURANCE, 40)
    nominee_a.attributes.set_base(AttributeName.INTELLIGENCE, 40)
    nominee_a.attributes.set_base(AttributeName.GAME_AWARENESS, 40)
    nominee_a.attributes.set_base(AttributeName.DECEPTIVENESS, 30)
    nominee_a.attributes.set_base(AttributeName.RISK_TOLERANCE, 35)
    nominee_a.attributes.set_base(AttributeName.PERSUASION, 70)
    nominee_a.attributes.set_base(AttributeName.CHARISMA, 70)

    nominee_b.attributes.set_base(AttributeName.STRENGTH, 70)
    nominee_b.attributes.set_base(AttributeName.ENDURANCE, 70)
    nominee_b.attributes.set_base(AttributeName.INTELLIGENCE, 70)
    nominee_b.attributes.set_base(AttributeName.GAME_AWARENESS, 80)
    nominee_b.attributes.set_base(AttributeName.DECEPTIVENESS, 85)
    nominee_b.attributes.set_base(AttributeName.RISK_TOLERANCE, 80)
    nominee_b.attributes.set_base(AttributeName.PERSUASION, 35)
    nominee_b.attributes.set_base(AttributeName.CHARISMA, 35)

    relationships = RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(
                houseguest_a_id=voter.id,
                houseguest_b_id=nominee_a.id,
                personal_affinity=80.0,
                strategic_assessment=40.0,
                trust=70.0,
            ),
            Relationship(
                houseguest_a_id=voter.id,
                houseguest_b_id=nominee_b.id,
                personal_affinity=-60.0,
                strategic_assessment=-20.0,
                trust=-30.0,
            ),
        ],
    )
    alliances = [
        Alliance(
            id=1,
            season_id=1,
            name="The Core",
            formation_week=1,
            member_ids=[voter.id, nominee_a.id],
            strength=70.0,
            secrecy=60.0,
        )
    ]

    score_evict_a, score_evict_b = get_vote_scores(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
    )

    assert score_evict_b > score_evict_a

    distribution, _ = calculate_probability_distribution(
        participant_scores=[(nominee_a.id, score_evict_a), (nominee_b.id, score_evict_b)],
        minimum_floor=0.03,
    )
    probabilities = dict(distribution)
    assert sum(probabilities.values()) == pytest.approx(1.0, abs=1e-10)
    assert probabilities[nominee_b.id] > probabilities[nominee_a.id]


def test_get_visible_attributes_tv_viewer_returns_six_attributes() -> None:
    """TV viewer mode should return exactly the six visible attributes."""
    houseguest = _build_houseguest(houseguest_id=1, name="Visibility TV")
    visible = get_visible_attributes(houseguest, viewer_mode="tv_viewer")

    assert len(visible) == 6
    assert set(visible.keys()) == VISIBLE_ATTRIBUTES


def test_get_visible_attributes_production_returns_all_18_attributes() -> None:
    """Production mode should expose the full 18-attribute set."""
    houseguest = _build_houseguest(houseguest_id=1, name="Visibility Production")
    visible = get_visible_attributes(houseguest, viewer_mode="production")

    assert len(visible) == 18
    assert set(visible.keys()) == set(AttributeName)
