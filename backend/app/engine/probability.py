"""Core probability math utilities used by the simulation engine."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Mapping, Sequence

from backend.app.models.attributes import AttributeName, AttributeSet

DEFAULT_MINIMUM_FLOOR: float = 0.03
_EPSILON: float = 1e-12

ParticipantScore = tuple[int, float]
ParticipantProbability = tuple[int, float]
WeightKey = AttributeName | str


CONTEXT_WEIGHTS: dict[str, Mapping[WeightKey, float]] = {
    "pure_strength_comp": {
        AttributeName.STRENGTH: 1.0,
    },
    "endurance_comp": {
        AttributeName.ENDURANCE: 1.0,
    },
    "physical_comp": {
        AttributeName.STRENGTH: 0.50,
        AttributeName.AGILITY: 0.50,
    },
    "obstacle_comp": {
        AttributeName.STRENGTH: 0.50,
        AttributeName.AGILITY: 0.50,
    },
    "mental_comp": {
        AttributeName.INTELLIGENCE: 0.55,
        AttributeName.MEMORY: 0.45,
    },
    "skill_comp": {
        AttributeName.FOCUS: 0.40,
        AttributeName.AGILITY: 0.35,
        AttributeName.COMPOSURE: 0.25,
    },
    "endurance_mental_comp": {
        AttributeName.ENDURANCE: 0.60,
        AttributeName.INTELLIGENCE: 0.40,
    },
    "physical_mental_comp": {
        AttributeName.STRENGTH: 0.40,
        AttributeName.AGILITY: 0.25,
        AttributeName.INTELLIGENCE: 0.35,
    },
    "social_comp": {
        AttributeName.CHARISMA: 0.45,
        AttributeName.PERSUASION: 0.55,
    },
    "full_blend_comp": {
        AttributeName.STRENGTH: 0.20,
        AttributeName.ENDURANCE: 0.20,
        AttributeName.AGILITY: 0.15,
        AttributeName.INTELLIGENCE: 0.20,
        AttributeName.FOCUS: 0.15,
        AttributeName.COMPOSURE: 0.10,
    },
    "crapshoot_comp": {
        "flat_random": 0.90,
        AttributeName.COMPOSURE: 0.10,
    },
    "vote_decision": {
        "alliance_loyalty": 0.30,
        "threat_perception": 0.25,
        "personal_affinity": 0.20,
        "campaign_persuasion": 0.15,
        "self_preservation": 0.10,
    },
    "alliance_formation": {
        "mutual_trust": 0.30,
        AttributeName.CHARISMA: 0.20,
        AttributeName.GAME_AWARENESS: 0.20,
        AttributeName.EMPATHY: 0.15,
        "similarity_bonus": 0.15,
    },
    "argument_escalation": {
        "composure_inverse": 0.40,
        "resentment_level": 0.30,
        "empathy_inverse": 0.20,
        AttributeName.FOCUS: 0.10,
    },
    "betrayal_decision": {
        "loyalty_inverse": 0.35,
        AttributeName.RISK_TOLERANCE: 0.25,
        AttributeName.GAME_AWARENESS: 0.20,
        "trust_in_ally_inverse": 0.20,
    },
    "jury_vote": {
        "gameplay_respect": 0.30,
        "resentment_inverse": 0.25,
        "emotional_bond": 0.20,
        "comp_record_respect": 0.15,
        "speech_quality": 0.10,
    },
}


@dataclass(frozen=True)
class ProbabilityResult:
    """Resolved probability roll result with full context for logging."""

    winner_id: int
    roll_value: float
    probability_distribution: list[ParticipantProbability]
    raw_scores: list[ParticipantScore]


def _coerce_scores(participant_scores: Sequence[ParticipantScore]) -> list[ParticipantScore]:
    """Validate and coerce input score tuples."""
    if not participant_scores:
        raise ValueError("participant_scores must include at least one participant.")

    seen_ids: set[int] = set()
    coerced: list[ParticipantScore] = []
    for participant_id, raw_score in participant_scores:
        if participant_id in seen_ids:
            raise ValueError(f"Duplicate participant_id detected: {participant_id}")
        seen_ids.add(participant_id)
        coerced.append((participant_id, max(0.0, float(raw_score))))
    return coerced


def calculate_probability_distribution(
    participant_scores: Sequence[ParticipantScore],
    minimum_floor: float = DEFAULT_MINIMUM_FLOOR,
) -> tuple[list[ParticipantProbability], list[ParticipantScore]]:
    """
    Convert raw scores into a normalized probability distribution.

    The floor algorithm guarantees each participant has at least `minimum_floor`
    probability when mathematically feasible.
    """
    scores = _coerce_scores(participant_scores)
    participant_count = len(scores)

    if minimum_floor < 0.0 or minimum_floor > 1.0:
        raise ValueError("minimum_floor must be between 0.0 and 1.0.")
    if participant_count * minimum_floor > 1.0 + _EPSILON:
        raise ValueError("minimum_floor is too large for the participant count.")

    if participant_count == 1:
        only_participant_id, _ = scores[0]
        return [(only_participant_id, 1.0)], scores

    score_map = {participant_id: raw_score for participant_id, raw_score in scores}
    remaining_ids = [participant_id for participant_id, _ in scores]
    remaining_probability = 1.0
    probabilities: dict[int, float] = {}

    while remaining_ids:
        total_score = sum(score_map[participant_id] for participant_id in remaining_ids)
        if total_score <= _EPSILON:
            equal_share = remaining_probability / len(remaining_ids)
            for participant_id in remaining_ids:
                probabilities[participant_id] = equal_share
            break

        # Compute a provisional normalized split for the still-unassigned participants.
        tentative = {
            participant_id: remaining_probability * (score_map[participant_id] / total_score)
            for participant_id in remaining_ids
        }
        below_floor_ids = [
            participant_id
            for participant_id, probability in tentative.items()
            if probability < minimum_floor - _EPSILON
        ]

        if not below_floor_ids:
            probabilities.update(tentative)
            break

        # Any entrant below floor is locked to the floor, then the remaining mass is renormalized.
        floor_mass = minimum_floor * len(below_floor_ids)
        if floor_mass > remaining_probability + _EPSILON:
            raise ValueError("Unable to apply floor with the current distribution.")

        for participant_id in below_floor_ids:
            probabilities[participant_id] = minimum_floor
            remaining_ids.remove(participant_id)

        remaining_probability -= floor_mass

    total_probability = sum(probabilities.values())
    if total_probability <= _EPSILON:
        equal_share = 1.0 / participant_count
        probabilities = {participant_id: equal_share for participant_id, _ in scores}
    elif abs(total_probability - 1.0) > _EPSILON:
        correction_target = max(probabilities, key=probabilities.get)
        probabilities[correction_target] += 1.0 - total_probability

    distribution = sorted(probabilities.items(), key=lambda item: item[1], reverse=True)
    return distribution, scores


def weighted_random_select(
    probability_distribution: Sequence[ParticipantProbability],
    rng: Random | None = None,
) -> tuple[int, float]:
    """Return a winner sampled from a probability distribution."""
    if not probability_distribution:
        raise ValueError("probability_distribution must include at least one participant.")

    random_generator = rng or Random()
    roll_value = random_generator.random()
    cumulative_probability = 0.0
    selected_participant_id = probability_distribution[-1][0]

    # Iterate in distribution order so floating-point drift still yields a deterministic pick.
    for participant_id, probability in probability_distribution:
        if probability < 0.0:
            raise ValueError("Probabilities cannot be negative.")
        cumulative_probability += probability
        if roll_value <= cumulative_probability + _EPSILON:
            selected_participant_id = participant_id
            break

    return selected_participant_id, roll_value


def resolve_outcome(
    participant_scores: Sequence[ParticipantScore],
    minimum_floor: float = DEFAULT_MINIMUM_FLOOR,
    random_seed: int | None = None,
) -> ProbabilityResult:
    """Resolve a full outcome from raw score inputs."""
    probability_distribution, raw_scores = calculate_probability_distribution(
        participant_scores=participant_scores,
        minimum_floor=minimum_floor,
    )
    rng = Random(random_seed) if random_seed is not None else Random()
    winner_id, roll_value = weighted_random_select(probability_distribution, rng=rng)
    return ProbabilityResult(
        winner_id=winner_id,
        roll_value=roll_value,
        probability_distribution=probability_distribution,
        raw_scores=raw_scores,
    )


def calculate_raw_score(attributes: AttributeSet, weights: Mapping[WeightKey, float]) -> float:
    """
    Calculate a weighted raw score from attributes and context weights.

    `flat_random` is treated as a constant baseline of 100 points.
    """
    score = 0.0
    for key, weight in weights.items():
        if isinstance(key, AttributeName):
            score += attributes.get(key).effective_value * float(weight)
            continue

        if key == "flat_random":
            score += 100.0 * float(weight)
            continue

        try:
            attribute_name = AttributeName(key)
        except ValueError as exc:
            raise KeyError(f"Unsupported weight key for AttributeSet scoring: {key}") from exc

        score += attributes.get(attribute_name).effective_value * float(weight)

    return score


__all__ = [
    "CONTEXT_WEIGHTS",
    "DEFAULT_MINIMUM_FLOOR",
    "ParticipantProbability",
    "ParticipantScore",
    "ProbabilityResult",
    "calculate_probability_distribution",
    "calculate_raw_score",
    "resolve_outcome",
    "weighted_random_select",
]
