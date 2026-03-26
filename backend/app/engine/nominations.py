"""Nomination and veto decision engine."""

from __future__ import annotations

from random import Random
from typing import Sequence

from backend.app.engine.probability import calculate_probability_distribution, weighted_random_select
from backend.app.models.alliance import Alliance
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork


def _normalize_relationship_scale(value: float) -> float:
    """Map relationship values from -100..100 into 0..100."""
    return max(0.0, min(100.0, (value + 100.0) / 2.0))


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship]) -> RelationshipNetwork:
    """Return relationship input as a RelationshipNetwork."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships))


def _get_relationship(
    network: RelationshipNetwork,
    source_id: int,
    target_id: int,
) -> Relationship | None:
    """Return one directed relationship when present."""
    return network.get_relationship(source_id, target_id)


def _shares_active_alliance(
    first_id: int,
    second_id: int,
    alliances: Sequence[Alliance] | None,
) -> bool:
    """Return True when both ids are in the same active alliance."""
    if not alliances:
        return False
    for alliance in alliances:
        if not alliance.is_active:
            continue
        member_ids = set(alliance.member_ids)
        if first_id in member_ids and second_id in member_ids:
            return True
    return False


def _nomination_pressure_score(
    hoh: Houseguest,
    target: Houseguest,
    network: RelationshipNetwork,
    alliances: Sequence[Alliance] | None,
) -> float:
    """
    Return a weighted nomination pressure score for one HoH->target pairing.

    Higher score means the target is more likely to be nominated.
    """
    relationship = _get_relationship(network, hoh.id, target.id)
    strategic_value = relationship.strategic_assessment if relationship is not None else 0.0
    trust_value = relationship.trust if relationship is not None else 0.0
    affinity_value = relationship.personal_affinity if relationship is not None else 0.0

    strategic_pressure = 100.0 - _normalize_relationship_scale(strategic_value)
    trust_pressure = 100.0 - _normalize_relationship_scale(trust_value)
    affinity_pressure = 100.0 - _normalize_relationship_scale(affinity_value)
    alliance_pressure = 0.0 if _shares_active_alliance(hoh.id, target.id, alliances) else 100.0

    return (
        strategic_pressure * 0.40
        + trust_pressure * 0.30
        + affinity_pressure * 0.20
        + alliance_pressure * 0.10
    )


def calculate_nomination_probabilities(
    hoh: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    excluded_ids: set[int] | None = None,
) -> list[tuple[int, float]]:
    """
    Build HoH nomination probability distribution for eligible targets.

    Excludes inactive houseguests, the HoH themself, and explicitly excluded ids.
    """
    network = _as_network(relationships)
    blocked_ids = set(excluded_ids or set())
    blocked_ids.add(hoh.id)
    candidate_targets = [
        houseguest
        for houseguest in houseguests
        if houseguest.status == HouseguestStatus.ACTIVE and houseguest.id not in blocked_ids
    ]
    if len(candidate_targets) < 1:
        raise ValueError("No eligible nomination targets remain.")

    scores = [
        (target.id, _nomination_pressure_score(hoh, target, network, alliances))
        for target in candidate_targets
    ]
    distribution, _ = calculate_probability_distribution(scores, minimum_floor=0.01)
    return distribution


def select_nominees(
    hoh: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    rng: Random,
) -> tuple[int, int]:
    """Select first and second nominees through probability rolls."""
    first_distribution = calculate_nomination_probabilities(hoh, houseguests, relationships, alliances)
    first_nominee_id, _ = weighted_random_select(first_distribution, rng=rng)

    second_distribution = calculate_nomination_probabilities(
        hoh,
        houseguests,
        relationships,
        alliances,
        excluded_ids={first_nominee_id},
    )
    second_nominee_id, _ = weighted_random_select(second_distribution, rng=rng)
    return first_nominee_id, second_nominee_id


def _veto_use_score(
    veto_winner: Houseguest,
    nominee: Houseguest,
    hoh: Houseguest,
    network: RelationshipNetwork,
    alliances: Sequence[Alliance] | None,
) -> float:
    """Return weighted score for veto winner using veto on one nominee."""
    nominee_relationship = _get_relationship(network, veto_winner.id, nominee.id)
    hoh_relationship = _get_relationship(network, veto_winner.id, hoh.id)

    affinity = _normalize_relationship_scale(
        nominee_relationship.personal_affinity if nominee_relationship is not None else 0.0
    )
    trust = _normalize_relationship_scale(nominee_relationship.trust if nominee_relationship is not None else 0.0)
    hoh_trust = _normalize_relationship_scale(hoh_relationship.trust if hoh_relationship is not None else 0.0)

    alliance_bonus = 30.0 if _shares_active_alliance(veto_winner.id, nominee.id, alliances) else 0.0
    anger_risk_penalty = hoh_trust * 0.30
    return 20.0 + alliance_bonus + (affinity * 0.30) + (trust * 0.40) - anger_risk_penalty


def calculate_veto_decision_probability(
    veto_winner: Houseguest,
    nominees: tuple[Houseguest, Houseguest],
    hoh: Houseguest,
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
) -> tuple[float, float, float]:
    """
    Return probabilities for (use_on_nominee_1, use_on_nominee_2, dont_use).
    """
    nominee_1, nominee_2 = nominees
    if veto_winner.id == nominee_1.id:
        return (0.999, 0.0005, 0.0005)
    if veto_winner.id == nominee_2.id:
        return (0.0005, 0.999, 0.0005)

    network = _as_network(relationships)
    use_score_1 = max(0.1, _veto_use_score(veto_winner, nominee_1, hoh, network, alliances))
    use_score_2 = max(0.1, _veto_use_score(veto_winner, nominee_2, hoh, network, alliances))

    hoh_relationship = _get_relationship(network, veto_winner.id, hoh.id)
    hoh_trust = _normalize_relationship_scale(hoh_relationship.trust if hoh_relationship is not None else 0.0)
    dont_use_score = max(0.1, 30.0 + (hoh_trust * 0.60))

    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, use_score_1), (2, use_score_2), (3, dont_use_score)],
        minimum_floor=0.01,
    )
    probability_lookup = dict(distribution)
    return (probability_lookup[1], probability_lookup[2], probability_lookup[3])


def select_replacement_nominee(
    hoh: Houseguest,
    original_nominees: tuple[Houseguest, Houseguest],
    saved_nominee: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    veto_winner_id: int | None = None,
    rng: Random,
) -> int:
    """Select replacement nominee, excluding invalid replacement candidates."""
    excluded_ids = {hoh.id, saved_nominee.id}
    excluded_ids.update({original_nominees[0].id, original_nominees[1].id})
    if veto_winner_id is not None:
        excluded_ids.add(veto_winner_id)

    distribution = calculate_nomination_probabilities(
        hoh=hoh,
        houseguests=houseguests,
        relationships=relationships,
        alliances=alliances,
        excluded_ids=excluded_ids,
    )
    replacement_id, _ = weighted_random_select(distribution, rng=rng)
    return replacement_id


__all__ = [
    "calculate_nomination_probabilities",
    "calculate_veto_decision_probability",
    "select_nominees",
    "select_replacement_nominee",
]
