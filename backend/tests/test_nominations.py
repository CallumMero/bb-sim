"""Tests for Section 12 nomination and veto logic."""

from __future__ import annotations

import random

from backend.app.engine.nominations import (
    calculate_nomination_probabilities,
    calculate_veto_decision_probability,
    recognized_strategic_threat,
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
    assert 0.95 <= use_1 <= 0.97
    assert use_2 <= 0.03
    assert dont_use <= 0.03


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


def test_recognition_is_bounded_by_available_evidence() -> None:
    # At awareness 50 the missed amount ranges from 0 to 10 points.
    assert recognized_strategic_threat(-5, 50) == 1.25
    assert recognized_strategic_threat(-10, 50) == 5
    assert recognized_strategic_threat(-80, 50) == 75
    assert recognized_strategic_threat(0, 100) == 0
    for evidence in range(101):
        readings = [recognized_strategic_threat(-evidence, ga) for ga in range(1, 101)]
        assert 0 <= readings[0] <= readings[-1] == evidence
        assert readings == sorted(readings)


def _recognition_case(
    awareness: float, assessment: float, target_id: int = 2,
) -> tuple[list[Houseguest], RelationshipNetwork]:
    cast = [_build_houseguest(i, f"HG{i}") for i in (1, 2, 3)]
    # Keep campaigning out of this comparison at every awareness level.
    cast[0].attributes.get(AttributeName.GAME_AWARENESS).current_value = awareness
    cast[0].attributes.get(AttributeName.PERCEPTIVENESS).current_value = 100
    for candidate in cast[1:]:
        candidate.attributes.get(AttributeName.PERSUASION).current_value = 1
    network = _build_relationship_network(
        cast, 1, target_id, target_strategic_assessment=assessment,
        target_trust=0, target_affinity=0,
    )
    return cast, network


def test_recognition_follows_the_threat_across_awareness_and_candidate_swaps() -> None:
    for assessment in (-5, -20, -80):
        previous = 0.5
        for awareness in (1, 39, 40, 50, 64, 65, 66, 85, 100):
            matched = []
            for target_id in (2, 3):
                cast, network = _recognition_case(awareness, assessment, target_id)
                rng = random.Random(31)
                odds = dict(calculate_nomination_probabilities(cast[0], cast, network, rng=rng))
                assert set(odds) == {2, 3}
                assert previous < odds[target_id] <= (80 - assessment) / (160 - assessment) + 1e-12
                assert abs(sum(odds.values()) - 1) < 1e-12
                matched.append(odds[target_id])
                assert rng.getstate() == random.Random(31).getstate()
            assert abs(matched[0] - matched[1]) < 1e-12
            previous = matched[0]
        assert abs(previous - (80 - assessment) / (160 - assessment)) < 1e-12


def test_neutral_or_positive_assessment_never_invents_a_threat() -> None:
    for awareness in (1, 39, 40, 65, 66, 100):
        for assessment in (0, 80):
            cast, network = _recognition_case(awareness, assessment)
            rng = random.Random(31)
            before = rng.getstate()
            assert dict(calculate_nomination_probabilities(cast[0], cast, network, rng=rng)) == {2: 0.5, 3: 0.5}
            assert rng.getstate() == before


def test_aware_hoh_can_still_protect_a_threat_or_target_a_rival() -> None:
    cast, network = _recognition_case(100, -80)
    hoh = cast[0]
    ally = Alliance(id=1, season_id=1, name="Core", formation_week=1, member_ids=[1, 2], strength=60, secrecy=80)
    protected = dict(calculate_nomination_probabilities(hoh, cast, network, [ally], current_week=1))
    assert 0.02 <= protected[2] < protected[3]
    rival = network.get_relationship(1, 3)
    assert rival is not None
    rival.personal_affinity = -80
    disliked = dict(calculate_nomination_probabilities(hoh, cast, network))
    assert disliked[3] > disliked[2]


def test_selection_uses_recognized_evidence_for_first_and_replacement_draws() -> None:
    # The threat is drawn first with probability 0.530 at GA 1 and 0.556 at GA 100.
    seed = 29  # 0.548119
    for awareness, expected in ((1, 2), (100, 3)):
        cast, network = _recognition_case(awareness, -20, target_id=3)
        first, second = select_nominees(cast[0], cast, network, rng=random.Random(seed))
        assert first == expected
        assert {first, second} == {2, 3}
        saved, other = _build_houseguest(4, "Saved"), _build_houseguest(5, "Other")
        assert select_replacement_nominee(
            cast[0], (other, saved), saved, [*cast, saved, other], network,
            veto_winner_id=saved.id, rng=random.Random(seed),
        ) == expected


def test_multiple_threats_gain_evidence_without_guaranteeing_higher_shares() -> None:
    for awareness, strong, weak in [(1, 70.1, 10.1), (100, 80, 20)]:
        cast, network = _recognition_case(awareness, -80)
        other = network.get_relationship(1, 3)
        assert other is not None
        other.strategic_assessment = -20
        odds = dict(calculate_nomination_probabilities(cast[0], cast, network))
        # Both threats gain 9.9 points. The weaker one gains proportionally more.
        assert abs(odds[2] - (80 + strong) / (160 + strong + weak)) < 1e-12
        assert odds[2] > odds[3]


def test_composure_regulates_only_the_disliked_candidates_pressure() -> None:
    for target in (2, 3):
        for affinity in (0, 20, -1, -80):
            chances = []
            for composure in (1, 39, 40, 50, 70, 71, 100):
                cast, network = _recognition_case(100, 0, target)
                hoh = cast[0]
                hoh.attributes.get(AttributeName.COMPOSURE).current_value = composure
                rel = network.get_relationship(1, target)
                assert rel is not None
                rel.personal_affinity = affinity
                rng = random.Random(29)
                state = rng.getstate()
                odds = dict(calculate_nomination_probabilities(hoh, cast, network, rng=rng))
                assert rel.personal_affinity == affinity
                assert rng.getstate() == state
                assert abs(sum(odds.values()) - 1) < 1e-12
                chances.append(odds[target])
            if affinity >= 0:
                assert chances == [0.5] * len(chances)
            else:
                assert all(a > b for a, b in zip(chances, chances[1:]))
                assert chances[-1] > 0.5
                if affinity == -1:
                    assert chances[3] < 0.51
                else:
                    assert abs(chances[3] - 0.75) < 1e-12
                    assert abs(chances[-1] - 1.4 / 2.4) < 1e-12
