"""Tests for Section 12 nomination and veto logic."""

from __future__ import annotations

import random

import pytest

from backend.app.engine.nominations import (
    calculate_nomination_probabilities,
    calculate_veto_decision_probability,
    select_nominees,
    select_replacement_nominee,
)
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return a complete 18-stat baseline attribute set."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        attributes[stat_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=stat_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int, name: str) -> Houseguest:
    """Build a baseline houseguest model."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=30,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
        attributes=_build_attribute_set(houseguest_id),
    )


def _build_relationship_network(
    houseguests: list[Houseguest],
    hoh_id: int,
    target_id: int,
    *,
    target_strategic_assessment: float = -80.0,
    target_trust: float = -40.0,
    target_affinity: float = -30.0,
) -> RelationshipNetwork:
    """Build directed relationship network with one emphasized HoH target."""
    relationships: list[Relationship] = []
    for source in houseguests:
        for target in houseguests:
            if source.id == target.id:
                continue
            strategic_assessment = 0.0
            trust = 0.0
            personal_affinity = 0.0
            if source.id == hoh_id and target.id == target_id:
                strategic_assessment = target_strategic_assessment
                trust = target_trust
                personal_affinity = target_affinity

            relationships.append(
                Relationship(
                    houseguest_a_id=source.id,
                    houseguest_b_id=target.id,
                    personal_affinity=personal_affinity,
                    strategic_assessment=strategic_assessment,
                    trust=trust,
                )
            )
    return RelationshipNetwork(season_id=1, relationships=relationships)


def test_low_strategic_assessment_target_gets_high_nomination_probability() -> None:
    """A -80 strategic assessment should push nomination probability upward."""
    houseguests = [_build_houseguest(i, f"HG{i}") for i in range(1, 6)]
    hoh = houseguests[0]
    target = houseguests[1]
    relationships = _build_relationship_network(houseguests, hoh.id, target.id)

    distribution = calculate_nomination_probabilities(hoh, houseguests, relationships)
    probabilities = dict(distribution)
    highest_target_id = max(probabilities, key=probabilities.get)
    assert highest_target_id == target.id


def test_hoh_alliance_members_have_reduced_nomination_probability() -> None:
    """Alliance ties should protect members from nomination pressure."""
    houseguests = [_build_houseguest(i, f"HG{i}") for i in range(1, 6)]
    hoh = houseguests[0]
    ally = houseguests[1]
    outsider = houseguests[2]
    relationships = _build_relationship_network(
        houseguests,
        hoh.id,
        outsider.id,
        target_strategic_assessment=-35.0,
        target_trust=-20.0,
        target_affinity=-10.0,
    )
    alliances = [
        Alliance(
            id=1,
            season_id=1,
            name="Core",
            formation_week=1,
            member_ids=[hoh.id, ally.id],
            strength=60.0,
            secrecy=55.0,
        )
    ]

    distribution = calculate_nomination_probabilities(
        hoh=hoh,
        houseguests=houseguests,
        relationships=relationships,
        alliances=alliances,
    )
    probabilities = dict(distribution)
    assert probabilities[ally.id] < probabilities[outsider.id]


def test_self_nominated_veto_winner_has_near_certain_use_probability() -> None:
    """A nominee who wins veto should almost always use veto on self."""
    hoh = _build_houseguest(1, "HoH")
    nominee_1 = _build_houseguest(2, "Nominee 1")
    nominee_2 = _build_houseguest(3, "Nominee 2")
    other = _build_houseguest(4, "Other")
    relationships = _build_relationship_network([hoh, nominee_1, nominee_2, other], hoh.id, nominee_1.id)

    use_1, use_2, dont_use = calculate_veto_decision_probability(
        veto_winner=nominee_1,
        nominees=(nominee_1, nominee_2),
        hoh=hoh,
        relationships=relationships,
        alliances=None,
    )
    assert use_1 >= 0.99
    assert use_2 < 0.01
    assert dont_use < 0.01


def test_select_nominees_never_nominates_hoh() -> None:
    """Nomination selection should always exclude the HoH."""
    houseguests = [_build_houseguest(i, f"HG{i}") for i in range(1, 8)]
    hoh = houseguests[0]
    relationships = _build_relationship_network(houseguests, hoh.id, houseguests[1].id)

    nominee_1_id, nominee_2_id = select_nominees(
        hoh=hoh,
        houseguests=houseguests,
        relationships=relationships,
        alliances=None,
        rng=random.Random(14),
    )
    assert nominee_1_id != hoh.id
    assert nominee_2_id != hoh.id
    assert nominee_1_id != nominee_2_id


def test_replacement_nominee_excludes_saved_nominee_and_veto_winner() -> None:
    """Replacement nominee can never be saved nominee or veto winner."""
    houseguests = [_build_houseguest(i, f"HG{i}") for i in range(1, 9)]
    hoh = houseguests[0]
    nominee_1 = houseguests[1]
    nominee_2 = houseguests[2]
    saved_nominee = nominee_1
    veto_winner = houseguests[3]
    relationships = _build_relationship_network(houseguests, hoh.id, nominee_2.id)

    replacement_id = select_replacement_nominee(
        hoh=hoh,
        original_nominees=(nominee_1, nominee_2),
        saved_nominee=saved_nominee,
        houseguests=houseguests,
        relationships=relationships,
        alliances=None,
        veto_winner_id=veto_winner.id,
        rng=random.Random(42),
    )
    assert replacement_id not in {hoh.id, nominee_1.id, nominee_2.id, veto_winner.id}
