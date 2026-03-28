"""Section 41 tests: ticket calculations and integrations."""

from __future__ import annotations

import random

from backend.app.engine.nominations import calculate_nomination_probabilities, calculate_veto_decision_probability
from backend.app.engine.ticket_calculations import (
    apply_floor,
    apply_multiplier_stack,
    calculate_blended_tickets,
    tickets_to_probability_distribution,
)
from backend.app.engine.voting import calculate_campaign_effectiveness, calculate_vote_probability
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork


def _build_attribute_set(
    houseguest_id: int,
    *,
    deceptiveness: float = 50.0,
    game_awareness: float = 50.0,
    composure: float = 50.0,
    risk_tolerance: float = 50.0,
    persuasion: float = 50.0,
    charisma: float = 50.0,
    perceptiveness: float = 50.0,
    intelligence: float = 50.0,
) -> AttributeSet:
    """Return complete AttributeSet with configurable key stats."""
    overrides = {
        AttributeName.DECEPTIVENESS: deceptiveness,
        AttributeName.GAME_AWARENESS: game_awareness,
        AttributeName.COMPOSURE: composure,
        AttributeName.RISK_TOLERANCE: risk_tolerance,
        AttributeName.PERSUASION: persuasion,
        AttributeName.CHARISMA: charisma,
        AttributeName.PERCEPTIVENESS: perceptiveness,
        AttributeName.INTELLIGENCE: intelligence,
    }
    attributes: dict[AttributeName, Attribute] = {}
    for name in AttributeName:
        value = overrides.get(name, 50.0)
        attributes[name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=name,
            base_value=int(round(value)),
            current_value=value,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(
    houseguest_id: int,
    name: str,
    *,
    deceptiveness: float = 50.0,
    game_awareness: float = 50.0,
    composure: float = 50.0,
    risk_tolerance: float = 50.0,
    persuasion: float = 50.0,
    charisma: float = 50.0,
    perceptiveness: float = 50.0,
    intelligence: float = 50.0,
) -> Houseguest:
    """Build one houseguest model."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=29,
        hometown="Seattle, WA",
        occupation="Designer",
        archetype="STRATEGIST",
        attributes=_build_attribute_set(
            houseguest_id,
            deceptiveness=deceptiveness,
            game_awareness=game_awareness,
            composure=composure,
            risk_tolerance=risk_tolerance,
            persuasion=persuasion,
            charisma=charisma,
            perceptiveness=perceptiveness,
            intelligence=intelligence,
        ),
    )


def _relationship_network(houseguests: list[Houseguest], *, hoh_id: int, rival_id: int) -> RelationshipNetwork:
    """Build a mostly-neutral network with one rival pressure target."""
    relationships: list[Relationship] = []
    for source in houseguests:
        for target in houseguests:
            if source.id == target.id:
                continue
            strategic = 0.0
            trust = 0.0
            affinity = 0.0
            if source.id == hoh_id and target.id == rival_id:
                strategic = -70.0
                trust = -45.0
                affinity = -40.0
            relationships.append(
                Relationship(
                    houseguest_a_id=source.id,
                    houseguest_b_id=target.id,
                    personal_affinity=affinity,
                    strategic_assessment=strategic,
                    trust=trust,
                )
            )
    return RelationshipNetwork(season_id=1, relationships=relationships)


def test_calculate_blended_tickets_obstacle_course_example() -> None:
    """Strength 85 + Agility 60 at 50/50 should return 72.5 tickets."""
    tickets = calculate_blended_tickets(
        {AttributeName.STRENGTH: 85.0, AttributeName.AGILITY: 60.0},
        {AttributeName.STRENGTH: 0.5, AttributeName.AGILITY: 0.5},
    )
    assert tickets == 72.5


def test_apply_floor_guarantees_minimum_probability() -> None:
    """Floor pass should guarantee >=2% probability for all participants."""
    pool = {1: 1000.0, 2: 2.0, 3: 1.0, 4: 0.5}
    floored = apply_floor(pool, floor_percentage=0.02, absolute_min=1.0)
    distribution = tickets_to_probability_distribution(floored)
    assert min(probability for _, probability in distribution) >= 0.02


def test_multiplier_stack_is_multiplicative() -> None:
    """Multipliers should stack by multiplication, not addition."""
    result = apply_multiplier_stack(100.0, [(0.90, 0.90), (0.92, 0.92)], rng=random.Random(1))
    assert result == 82.8


def test_alliance_member_has_lower_nomination_probability_than_rival() -> None:
    """Alliance protection should lower nomination pressure."""
    hoh = _build_houseguest(1, "HoH")
    ally = _build_houseguest(2, "Ally")
    rival = _build_houseguest(3, "Rival")
    extra = _build_houseguest(4, "Extra")
    houseguests = [hoh, ally, rival, extra]
    network = _relationship_network(houseguests, hoh_id=hoh.id, rival_id=rival.id)
    alliances = [
        Alliance(
            id=1,
            season_id=1,
            name="Core",
            formation_week=1,
            member_ids=[hoh.id, ally.id],
            strength=65.0,
            secrecy=60.0,
        )
    ]
    distribution = calculate_nomination_probabilities(hoh, houseguests, network, alliances, current_week=4)
    probs = dict(distribution)
    assert probs[ally.id] < probs[rival.id]


def test_deceptive_hoh_weakens_alliance_protection() -> None:
    """High-deceptiveness HoH should nominate allies more readily than low-deceptiveness HoH."""
    hoh_loyal = _build_houseguest(1, "Loyal", deceptiveness=20.0)
    hoh_deceptive = _build_houseguest(1, "Deceptive", deceptiveness=90.0)
    ally = _build_houseguest(2, "Ally")
    rival = _build_houseguest(3, "Rival")
    extra = _build_houseguest(4, "Extra")
    houseguests_loyal = [hoh_loyal, ally, rival, extra]
    houseguests_deceptive = [hoh_deceptive, ally, rival, extra]
    alliances = [
        Alliance(
            id=1,
            season_id=1,
            name="Core",
            formation_week=1,
            member_ids=[1, 2],
            strength=65.0,
            secrecy=60.0,
        )
    ]
    network = _relationship_network(houseguests_loyal, hoh_id=1, rival_id=3)
    loyal_probs = dict(
        calculate_nomination_probabilities(
            hoh_loyal,
            houseguests_loyal,
            network,
            alliances,
            current_week=6,
        )
    )
    deceptive_probs = dict(
        calculate_nomination_probabilities(
            hoh_deceptive,
            houseguests_deceptive,
            network,
            alliances,
            current_week=6,
        )
    )
    assert deceptive_probs[ally.id] > loyal_probs[ally.id]


def test_vote_probabilities_sum_to_one_and_campaign_matters() -> None:
    """Vote bucket probabilities should sum to one and campaigns should reduce eviction pressure."""
    voter = _build_houseguest(1, "Voter", perceptiveness=35.0, intelligence=40.0)
    nominee_a = _build_houseguest(2, "NomA", persuasion=85.0, charisma=80.0)
    nominee_b = _build_houseguest(3, "NomB", persuasion=45.0, charisma=45.0)
    voters = [voter]

    relationships = RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(houseguest_a_id=1, houseguest_b_id=2, personal_affinity=0.0, strategic_assessment=0.0, trust=0.0),
            Relationship(houseguest_a_id=1, houseguest_b_id=3, personal_affinity=0.0, strategic_assessment=0.0, trust=0.0),
        ],
    )

    campaign = {
        nominee_a.id: calculate_campaign_effectiveness(nominee_a, voters, relationships),
        nominee_b.id: calculate_campaign_effectiveness(nominee_b, voters, relationships),
    }
    prob_a, prob_b = calculate_vote_probability(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=None,
        campaign_effectiveness=campaign,
    )
    assert abs((prob_a + prob_b) - 1.0) < 1e-9
    assert campaign[nominee_a.id] > campaign[nominee_b.id]


def test_self_veto_probability_is_in_expected_range() -> None:
    """Self-veto probability should be in the 95-97% range."""
    hoh = _build_houseguest(1, "HoH")
    nominee_1 = _build_houseguest(2, "Nominee 1")
    nominee_2 = _build_houseguest(3, "Nominee 2")
    network = _relationship_network([hoh, nominee_1, nominee_2], hoh_id=1, rival_id=2)
    use_1, use_2, dont_use = calculate_veto_decision_probability(
        veto_winner=nominee_1,
        nominees=(nominee_1, nominee_2),
        hoh=hoh,
        relationships=network,
        alliances=None,
    )
    assert 0.95 <= use_1 <= 0.97
    assert use_2 <= 0.03
    assert dont_use <= 0.03

