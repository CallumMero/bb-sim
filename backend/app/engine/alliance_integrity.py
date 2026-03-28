"""Alliance integrity and fracture-outcome utilities."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations
from math import sqrt
from random import Random

from backend.app.engine.probability import weighted_random_select
from backend.app.models.alliance import AllianceFractureOutcome
from backend.app.models.relationship import Relationship, RelationshipNetwork

FRACTURE_OUTCOME_BASE_WEIGHTS: dict[AllianceFractureOutcome, float] = {
    AllianceFractureOutcome.DEPARTURE: 0.40,
    AllianceFractureOutcome.SUBGROUP_SPLIT: 0.35,
    AllianceFractureOutcome.DISSOLUTION: 0.15,
    AllianceFractureOutcome.CONFRONTATION: 0.10,
}


def _clamp(value: float, minimum: float, maximum: float) -> float:
    """Clamp one float value to the provided bounds."""
    return max(minimum, min(maximum, value))


def _normalize_relationship_scale(value: float) -> float:
    """Map relationship values from -100..100 into 0..100."""
    return _clamp((value + 100.0) / 2.0, 0.0, 100.0)


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship]) -> RelationshipNetwork:
    """Coerce relationship input into RelationshipNetwork form."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships))


def _relationship_between(network: RelationshipNetwork, source_id: int, target_id: int) -> Relationship:
    """Return one directed relationship or raise when absent."""
    relationship = network.get_relationship(source_id, target_id)
    if relationship is None:
        raise ValueError(f"Missing relationship {source_id}->{target_id}.")
    return relationship


def _mutual_scores(
    member_ids: Sequence[int],
    network: RelationshipNetwork,
    *,
    field: str,
) -> list[float]:
    """Return one mutual (pair-average) score list for trust or strategic assessment."""
    scores: list[float] = []
    for a_id, b_id in combinations(member_ids, 2):
        rel_a_to_b = _relationship_between(network, a_id, b_id)
        rel_b_to_a = _relationship_between(network, b_id, a_id)
        score_a = float(getattr(rel_a_to_b, field))
        score_b = float(getattr(rel_b_to_a, field))
        scores.append((score_a + score_b) / 2.0)
    return scores


def _average(values: Sequence[float]) -> float:
    """Return arithmetic mean for one non-empty value sequence."""
    if not values:
        raise ValueError("Cannot average an empty sequence.")
    return sum(values) / len(values)


def calculate_alliance_integrity(
    member_ids: Sequence[int],
    relationships: RelationshipNetwork | Sequence[Relationship],
) -> float:
    """Calculate integrity as average trust minus variance pressure."""
    if len(member_ids) < 2:
        return 0.0

    network = _as_network(relationships)
    mutual_trust_raw = _mutual_scores(member_ids, network, field="trust")
    trust_scores = [_normalize_relationship_scale(value) for value in mutual_trust_raw]
    mean_trust = _average(trust_scores)

    variance = _average([(score - mean_trust) ** 2 for score in trust_scores]) if len(trust_scores) > 1 else 0.0
    std_dev = sqrt(variance)
    integrity = mean_trust - (std_dev * 2.0)
    return _clamp(integrity, 0.0, 100.0)


def calculate_fracture_risk(
    *,
    integrity: float,
    secrecy: float,
    member_count: int,
    vote_betrayal: bool = False,
    side_alliance_exposed: bool = False,
    high_threat_member: bool = False,
    alliance_exposed: bool = False,
    major_argument: bool = False,
) -> float:
    """Calculate per-check fracture risk in [0, 1] using spec baseline + triggers."""
    del secrecy, member_count
    normalized_integrity = _clamp(integrity, 0.0, 100.0)
    risk = max(0.0, (50.0 - normalized_integrity) / 100.0)
    if vote_betrayal:
        risk += 0.15
    if side_alliance_exposed:
        risk += 0.20
    if high_threat_member:
        risk += 0.10
    if alliance_exposed:
        risk += 0.10
    if major_argument:
        risk += 0.12
    return _clamp(risk, 0.0, 0.95)


def _integrity_adjusted_outcome_weights(integrity: float) -> dict[AllianceFractureOutcome, float]:
    """Return fracture outcome weights adjusted by current integrity."""
    weights: dict[AllianceFractureOutcome, float] = dict(FRACTURE_OUTCOME_BASE_WEIGHTS)
    normalized_integrity = _clamp(integrity, 0.0, 100.0)

    if normalized_integrity < 35.0:
        weights[AllianceFractureOutcome.DISSOLUTION] += 0.18
        weights[AllianceFractureOutcome.SUBGROUP_SPLIT] += 0.08
        weights[AllianceFractureOutcome.DEPARTURE] -= 0.10
        weights[AllianceFractureOutcome.CONFRONTATION] -= 0.05
    elif normalized_integrity > 65.0:
        weights[AllianceFractureOutcome.DEPARTURE] += 0.10
        weights[AllianceFractureOutcome.CONFRONTATION] += 0.05
        weights[AllianceFractureOutcome.DISSOLUTION] -= 0.10
        weights[AllianceFractureOutcome.SUBGROUP_SPLIT] -= 0.05

    for outcome in list(weights.keys()):
        weights[outcome] = max(0.05, float(weights[outcome]))
    return weights


def choose_fracture_outcome(
    *,
    integrity: float,
    rng: Random,
) -> AllianceFractureOutcome:
    """Sample one fracture outcome from integrity-adjusted weighted distribution."""
    outcome_weights = _integrity_adjusted_outcome_weights(integrity)
    total_weight = sum(outcome_weights.values())
    distribution = [
        (outcome, float(weight) / total_weight)
        for outcome, weight in outcome_weights.items()
    ]
    selected, _ = weighted_random_select(distribution, rng=rng)
    return AllianceFractureOutcome(selected)


def betrayal_bonus_for_outcome(outcome: AllianceFractureOutcome | None) -> float:
    """Return betrayal-probability bonus by fracture outcome."""
    if outcome is None:
        return 0.0
    bonus_map: dict[AllianceFractureOutcome, float] = {
        AllianceFractureOutcome.DEPARTURE: 0.12,
        AllianceFractureOutcome.SUBGROUP_SPLIT: 0.18,
        AllianceFractureOutcome.DISSOLUTION: 0.22,
        AllianceFractureOutcome.CONFRONTATION: 0.08,
    }
    return bonus_map[outcome]


def select_wavering_member_ids(
    member_ids: Sequence[int],
    relationships: RelationshipNetwork | Sequence[Relationship],
    *,
    outcome: AllianceFractureOutcome | None,
) -> tuple[int, ...]:
    """Return wavering-member ids associated with the fracture outcome."""
    if outcome is None or len(member_ids) < 2:
        return ()

    network = _as_network(relationships)
    lowest_pair: tuple[int, int] | None = None
    lowest_mutual_trust = float("inf")
    for a_id, b_id in combinations(member_ids, 2):
        mutual_trust = _average(
            [
                _relationship_between(network, a_id, b_id).trust,
                _relationship_between(network, b_id, a_id).trust,
            ]
        )
        if mutual_trust < lowest_mutual_trust:
            lowest_mutual_trust = mutual_trust
            lowest_pair = (a_id, b_id)

    if lowest_pair is None:
        return ()
    if outcome in {AllianceFractureOutcome.DISSOLUTION, AllianceFractureOutcome.SUBGROUP_SPLIT}:
        return lowest_pair
    return (lowest_pair[0],)


__all__ = [
    "FRACTURE_OUTCOME_BASE_WEIGHTS",
    "betrayal_bonus_for_outcome",
    "calculate_alliance_integrity",
    "calculate_fracture_risk",
    "choose_fracture_outcome",
    "select_wavering_member_ids",
]
