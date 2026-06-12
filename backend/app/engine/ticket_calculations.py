"""Shared ticket-based probability utilities."""

from __future__ import annotations

from random import Random
from typing import Mapping, Sequence

from backend.app.engine.probability import weighted_random_select
from backend.app.models.attributes import AttributeName

_EPSILON = 1e-9


def calculate_blended_tickets(
    attributes: Mapping[AttributeName | str, float],
    weights: Mapping[AttributeName | str, float],
) -> float:
    """Return a weighted-average ticket score in the 1..100 range."""
    if not weights:
        raise ValueError("weights must not be empty.")

    total_weight = float(sum(weights.values()))
    if abs(total_weight - 1.0) > 1e-6:
        raise ValueError(f"weights must sum to 1.0 (got {total_weight:.6f}).")

    blended = 0.0
    for key, weight in weights.items():
        if key not in attributes:
            raise KeyError(f"Missing attribute for weight key: {key}")
        blended += float(attributes[key]) * float(weight)

    return max(1.0, min(100.0, blended))


def apply_multiplier(
    base_tickets: float,
    multiplier_min: float,
    multiplier_max: float,
    *,
    rng: Random,
) -> float:
    """Apply one sampled multiplier range to a ticket value."""
    if multiplier_min > multiplier_max:
        raise ValueError("multiplier_min cannot be greater than multiplier_max.")
    multiplier = rng.uniform(multiplier_min, multiplier_max)
    return max(0.0, float(base_tickets) * multiplier)


def apply_multiplier_stack(
    base_tickets: float,
    multipliers: Sequence[tuple[float, float]],
    *,
    rng: Random,
) -> float:
    """Apply a sequence of multiplier ranges multiplicatively."""
    current = float(base_tickets)
    for multiplier_min, multiplier_max in multipliers:
        current = apply_multiplier(current, multiplier_min, multiplier_max, rng=rng)
    return current


def apply_floor(
    ticket_pool: Mapping[int, float],
    floor_percentage: float = 0.02,
    absolute_min: float = 3.0,
) -> dict[int, float]:
    """
    Enforce per-participant ticket floors and rebalance from high-ticket entrants.

    When floor mass exceeds available rebalancing mass, the pool is scaled up to
    maintain non-zero probabilities for everyone.
    """
    if not ticket_pool:
        return {}
    if floor_percentage < 0.0:
        raise ValueError("floor_percentage must be >= 0.")
    if absolute_min < 0.0:
        raise ValueError("absolute_min must be >= 0.")

    adjusted = {participant_id: max(0.0, float(tickets)) for participant_id, tickets in ticket_pool.items()}
    if all(tickets <= _EPSILON for tickets in adjusted.values()):
        adjusted = {participant_id: 1.0 for participant_id in adjusted}

    total = sum(adjusted.values())
    # Tiny relative headroom keeps floored entrants at >= floor_percentage even
    # after floating-point drift in downstream normalization (the rebalance keeps
    # `total` constant, so an exact floor of total * floor_percentage can land a
    # hair below the guarantee, e.g. 0.019999999999999997 < 0.02).
    floor_value = max(total * floor_percentage * (1.0 + 1e-9), absolute_min)
    below_ids = [participant_id for participant_id, tickets in adjusted.items() if tickets + _EPSILON < floor_value]

    if not below_ids:
        return adjusted

    raise_needed = sum(floor_value - adjusted[participant_id] for participant_id in below_ids)
    for participant_id in below_ids:
        adjusted[participant_id] = floor_value

    above_ids = [participant_id for participant_id in adjusted if participant_id not in below_ids]
    available = sum(max(0.0, adjusted[participant_id] - floor_value) for participant_id in above_ids)

    if available <= _EPSILON or raise_needed > available + _EPSILON:
        # Not enough surplus to preserve mass and floors simultaneously.
        return {participant_id: max(floor_value, tickets) for participant_id, tickets in adjusted.items()}

    for participant_id in above_ids:
        reducible = max(0.0, adjusted[participant_id] - floor_value)
        if reducible <= _EPSILON:
            continue
        reduction = raise_needed * (reducible / available)
        adjusted[participant_id] = max(floor_value, adjusted[participant_id] - reduction)

    return adjusted


def tickets_to_probability_distribution(ticket_pool: Mapping[int, float]) -> list[tuple[int, float]]:
    """Convert tickets to sorted probabilities."""
    if not ticket_pool:
        raise ValueError("ticket_pool must include at least one participant.")

    sanitized = {participant_id: max(0.0, float(tickets)) for participant_id, tickets in ticket_pool.items()}
    total = sum(sanitized.values())
    if total <= _EPSILON:
        equal = 1.0 / len(sanitized)
        return sorted(((participant_id, equal) for participant_id in sanitized), key=lambda item: item[1], reverse=True)

    distribution = [(participant_id, tickets / total) for participant_id, tickets in sanitized.items()]
    distribution.sort(key=lambda item: item[1], reverse=True)
    return distribution


def resolve_outcome(
    probability_distribution: Sequence[tuple[int, float]],
    *,
    rng: Random,
) -> tuple[int, float]:
    """Resolve one winner from a ticket-derived probability distribution."""
    return weighted_random_select(probability_distribution, rng=rng)


__all__ = [
    "apply_floor",
    "apply_multiplier",
    "apply_multiplier_stack",
    "calculate_blended_tickets",
    "resolve_outcome",
    "tickets_to_probability_distribution",
]
