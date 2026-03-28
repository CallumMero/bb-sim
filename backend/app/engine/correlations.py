"""Attribute correlation types for the houseguest generation pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Union

from backend.app.models.attributes import AttributeName

# Max absolute points of nudge a full-strength (1.0) StandardCorrelation applies.
CORRELATION_NUDGE_SCALE = 12.0


@dataclass(frozen=True)
class StandardCorrelation:
    """
    Linear correlation: source deviation drives a proportional nudge on target.

    strength > 0: positive correlation (source high -> target nudged up).
    strength < 0: negative correlation (source high -> target nudged down).
    strength range: -1.0 to 1.0.
    """

    source: AttributeName
    target: AttributeName
    strength: float

    def compute_nudge(self, source_deviation: float, rng: Random) -> float:
        """Return point adjustment to apply to the target attribute."""
        return source_deviation * self.strength * CORRELATION_NUDGE_SCALE


@dataclass(frozen=True)
class BellCurveCorrelation:
    """
    Extreme-amplified correlation: nudge grows quadratically with source deviation.

    Useful for traits where midrange values have little predictive power but
    extremes strongly predict another attribute (e.g. genius-level intelligence
    reliably boosts game awareness; average intelligence barely moves it).
    strength range: -1.0 to 1.0.
    """

    source: AttributeName
    target: AttributeName
    strength: float

    def compute_nudge(self, source_deviation: float, rng: Random) -> float:
        """Return point adjustment amplified quadratically at extremes."""
        sign = 1.0 if source_deviation >= 0 else -1.0
        amplified = (source_deviation ** 2) * sign
        return amplified * self.strength * CORRELATION_NUDGE_SCALE


@dataclass(frozen=True)
class CoinFlipCorrelation:
    """
    Probabilistic correlation: when source exceeds a threshold deviation a
    biased coin flip decides whether the target receives a fixed bonus.

    Useful for rare talent combinations (e.g. occasionally an elite physical
    athlete also has exceptional composure under pressure).
    """

    source: AttributeName
    target: AttributeName
    threshold: float   # normalised deviation [0..1] that activates the flip
    bonus: float       # flat points added to target when flip succeeds
    probability: float  # probability of bonus applying once threshold exceeded

    def compute_nudge(self, source_deviation: float, rng: Random) -> float:
        """Return bonus points if threshold exceeded and coin flip succeeds."""
        if source_deviation >= self.threshold and rng.random() < self.probability:
            return self.bonus
        return 0.0


CorrelationRule = Union[StandardCorrelation, BellCurveCorrelation, CoinFlipCorrelation]


@dataclass(frozen=True)
class ArchetypeAnchor:
    """
    Per-archetype multiplier applied to all correlation nudge magnitudes.

    Higher values make an archetype's attributes more internally consistent.
    Lower values introduce more chaos between correlated traits (e.g. WILDCARD).
    Default of 1.0 leaves all nudges at their base strength.
    """

    correlation_scale: float = 1.0


__all__ = [
    "ArchetypeAnchor",
    "BellCurveCorrelation",
    "CORRELATION_NUDGE_SCALE",
    "CoinFlipCorrelation",
    "CorrelationRule",
    "StandardCorrelation",
]
