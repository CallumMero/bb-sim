"""Tests for Section 15 daily social simulation."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import random

from backend.app.database import transaction
from backend.app.engine.modifiers import apply_modifier, get_active_modifiers
from backend.app.engine.social import (
    check_argument_probability,
    check_bonding_probability,
    generate_daily_interactions,
    resolve_interaction,
    simulate_day,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.db.migrations import init_database
from backend.db.queries import insert_attribute, insert_houseguest, insert_relationship, insert_season


def _build_attribute_set(
    houseguest_id: int,
    *,
    composure: float = 50.0,
    empathy: float = 50.0,
) -> AttributeSet:
    """Return a baseline attribute set with optional composure/empathy overrides."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        value = 50.0
        if stat_name == AttributeName.COMPOSURE:
            value = composure
        elif stat_name == AttributeName.EMPATHY:
            value = empathy
        attributes[stat_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=stat_name,
            base_value=int(round(value)),
            current_value=value,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(
    houseguest_id: int,
    name: str,
    *,
    composure: float = 50.0,
    empathy: float = 50.0,
) -> Houseguest:
    """Build baseline houseguest with optional social-trait overrides."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=30,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
        status=HouseguestStatus.ACTIVE,
        attributes=_build_attribute_set(houseguest_id, composure=composure, empathy=empathy),
    )


def _network_for_pair(hg_a: Houseguest, hg_b: Houseguest, *, affinity: float, trust: float) -> RelationshipNetwork:
    """Return a two-person directed relationship network."""
    return RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(
                houseguest_a_id=hg_a.id,
                houseguest_b_id=hg_b.id,
                personal_affinity=affinity,
                strategic_assessment=0.0,
                trust=trust,
            ),
            Relationship(
                houseguest_a_id=hg_b.id,
                houseguest_b_id=hg_a.id,
                personal_affinity=affinity,
                strategic_assessment=0.0,
                trust=trust,
            ),
        ],
    )


def test_generate_daily_interactions_limits_pair_count_and_frequency() -> None:
    """Daily interactions should produce 2-4 pairs, each HG in at most 2 interactions."""
    houseguests = [_build_houseguest(i, f"HG{i}") for i in range(1, 9)]
    network = RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(
                houseguest_a_id=source.id,
                houseguest_b_id=target.id,
                personal_affinity=0.0,
                strategic_assessment=0.0,
                trust=0.0,
            )
            for source in houseguests
            for target in houseguests
            if source.id != target.id
        ],
    )
    pairs = generate_daily_interactions(
        houseguests=houseguests,
        relationships=network,
        similarity_bonuses={},
        rng=random.Random(42),
    )
    assert 2 <= len(pairs) <= 4

    interaction_counts: Counter[int] = Counter()
    for houseguest_a, houseguest_b in pairs:
        interaction_counts[houseguest_a.id] += 1
        interaction_counts[houseguest_b.id] += 1
    assert all(count <= 2 for count in interaction_counts.values())


def test_interaction_probabilities_and_outcomes_ignore_archetypes() -> None:
    """Hold affinity, trust, similarity and the random draw fixed across different labels."""
    first = _build_houseguest(1, "A")
    second = _build_houseguest(2, "B")
    first.archetype, second.archetype = "STRATEGIST", "WILDCARD"
    control = _network_for_pair(first, second, affinity=0.0, trust=20.0)
    relabelled = control.model_copy(deep=True)
    # The first roll is ~0.381, between the former labels' positive-outcome cutoffs.
    original = resolve_interaction(first, second, control, similarity_bonus=0.0, rng=random.Random(41))
    first.archetype, second.archetype = "SOCIAL_BUTTERFLY", "MANIPULATOR"
    changed = resolve_interaction(first, second, relabelled, similarity_bonus=0.0, rng=random.Random(41))
    assert changed == original
    assert relabelled.relationships == control.relationships


def test_high_affinity_increases_positive_interaction_probability() -> None:
    """Higher personal affinity should raise positive interaction probability."""
    hg_a = _build_houseguest(1, "A")
    hg_b = _build_houseguest(2, "B")
    high_network = _network_for_pair(hg_a, hg_b, affinity=80.0, trust=20.0)
    low_network = _network_for_pair(hg_a, hg_b, affinity=-60.0, trust=20.0)

    high_result = resolve_interaction(
        hg_a=hg_a,
        hg_b=hg_b,
        relationships=high_network,
        similarity_bonus=0.0,
        rng=random.Random(1),
    )
    low_result = resolve_interaction(
        hg_a=hg_a,
        hg_b=hg_b,
        relationships=low_network,
        similarity_bonus=0.0,
        rng=random.Random(1),
    )
    assert high_result.positive_probability > low_result.positive_probability


def test_similarity_bonus_increases_positive_probability() -> None:
    """Similarity bonus should directly raise positive interaction probability."""
    hg_a = _build_houseguest(1, "A")
    hg_b = _build_houseguest(2, "B")
    network = _network_for_pair(hg_a, hg_b, affinity=0.0, trust=0.0)

    without_bonus = resolve_interaction(
        hg_a=hg_a,
        hg_b=hg_b,
        relationships=network,
        similarity_bonus=0.0,
        rng=random.Random(7),
    )
    with_bonus = resolve_interaction(
        hg_a=hg_a,
        hg_b=hg_b,
        relationships=network,
        similarity_bonus=0.15,
        rng=random.Random(7),
    )
    assert with_bonus.positive_probability > without_bonus.positive_probability


def test_argument_can_trigger_for_low_trust_low_composure_pair() -> None:
    """Low trust + low composure should allow argument events."""
    hg_a = _build_houseguest(1, "A", composure=20.0)
    hg_b = _build_houseguest(2, "B", composure=22.0)
    network = _network_for_pair(hg_a, hg_b, affinity=-40.0, trust=-80.0)

    event = check_argument_probability(
        hg_a=hg_a,
        hg_b=hg_b,
        relationships=network,
        rng=random.Random(1),
    )
    assert event is not None
    assert event.event_type.value == "argument"


def test_bonding_can_trigger_for_high_empathy_positive_pair() -> None:
    """High empathy + positive affinity should allow bonding events."""
    hg_a = _build_houseguest(1, "A", empathy=90.0)
    hg_b = _build_houseguest(2, "B", empathy=92.0)
    network = _network_for_pair(hg_a, hg_b, affinity=60.0, trust=45.0)

    event = check_bonding_probability(
        hg_a=hg_a,
        hg_b=hg_b,
        relationships=network,
        rng=random.Random(1),
    )
    assert event is not None
    assert event.event_type.value == "bonding"


def test_simulate_day_returns_events_and_applies_changes(tmp_path: Path) -> None:
    """simulate_day should emit events and apply relationship/modifier updates."""
    db_path = tmp_path / "social_day.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Social Day", "active", 4, "{}", 1)
        week_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'active');",
                (season_id,),
            ).lastrowid
        )

        houseguests: list[Houseguest] = []
        for index in range(4):
            hg_id = insert_houseguest(
                connection=connection,
                season_id=season_id,
                name=f"HG{index+1}",
                age=28,
                hometown="Seattle, WA",
                occupation="Engineer",
                archetype="STRATEGIST",
            )
            for attribute in _build_attribute_set(hg_id).attributes.values():
                insert_attribute(
                    connection=connection,
                    houseguest_id=hg_id,
                    stat_name=attribute.stat_name.value,
                    base_value=attribute.base_value,
                    current_value=attribute.current_value,
                )
            houseguests.append(_build_houseguest(hg_id, f"HG{index+1}"))
            houseguests[-1].season_id = season_id

        relationships = []
        for source in houseguests:
            for target in houseguests:
                if source.id == target.id:
                    continue
                insert_relationship(connection, season_id, source.id, target.id, 0.0, 0.0, 0.0)
                relationships.append(
                    Relationship(
                        houseguest_a_id=source.id,
                        houseguest_b_id=target.id,
                        personal_affinity=0.0,
                        strategic_assessment=0.0,
                        trust=0.0,
                    )
                )
        network = RelationshipNetwork(season_id=season_id, relationships=relationships)

        modifier = apply_modifier(
            houseguest_id=houseguests[0].id,
            stat_name=AttributeName.COMPOSURE,
            magnitude=-8.0,
            duration_days=3,
            source_event_id=None,
            connection=connection,
        )
        pre_days_remaining = modifier.days_remaining
        pre_relationship = network.get_relationship(houseguests[0].id, houseguests[1].id)
        assert pre_relationship is not None
        pre_affinity = pre_relationship.personal_affinity

        events = simulate_day(
            day_number=2,
            houseguests=houseguests,
            relationships=network,
            similarity_bonuses={},
            alliances=[],
            modifiers=[modifier],
            rng=random.Random(9),
            connection=connection,
            season_id=season_id,
            week_id=week_id,
        )
        assert len(events) > 0

        post_relationship = network.get_relationship(houseguests[0].id, houseguests[1].id)
        assert post_relationship is not None
        post_affinity = post_relationship.personal_affinity
        assert post_affinity != pre_affinity

        remaining_modifiers = get_active_modifiers(houseguests[0].id, connection=connection)
        assert remaining_modifiers[0].days_remaining < pre_days_remaining
