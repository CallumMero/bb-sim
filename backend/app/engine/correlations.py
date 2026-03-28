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
    Non-linear correlation that peaks, fades, and can invert at high positive values.

    Useful for traits where moderate-high values help, but extreme values can
    become a liability. Example: high intelligence can boost game awareness,
    but at the absolute extreme can overfit into analysis paralysis and hurt
    practical reads.

    Behavior:
      1. Positive-side rise: grows smoothly up to `peak_deviation`.
      2. Positive-side fade: declines to zero by `zero_cross_deviation`.
      3. Positive-side inversion: becomes negative past `zero_cross_deviation`.
      4. Negative side: remains monotonic negative (no inversion).

    `source_deviation` is expected in [-1.0, 1.0].
    strength range: -1.0 to 1.0.
    """

    source: AttributeName
    target: AttributeName
    strength: float
    peak_deviation: float = 0.60
    zero_cross_deviation: float = 0.85

    def compute_nudge(self, source_deviation: float, rng: Random) -> float:
        """Return point adjustment with bell-curve rise/fade/inversion shape."""
        _ = rng  # API parity with other correlation types.

        x = max(-1.0, min(1.0, source_deviation))
        peak = max(0.05, min(0.95, self.peak_deviation))
        zero_cross = max(peak + 0.01, min(1.0, self.zero_cross_deviation))

        if x < 0.0:
            normalized = min(1.0, abs(x) / peak)
            response = -(normalized**2)
            return response * self.strength * CORRELATION_NUDGE_SCALE

        if x <= peak:
            normalized = x / peak
            response = normalized**2
            return response * self.strength * CORRELATION_NUDGE_SCALE

        if x <= zero_cross:
            falloff = (x - peak) / (zero_cross - peak)
            response = 1.0 - falloff
            return response * self.strength * CORRELATION_NUDGE_SCALE

        inversion_span = max(1e-6, 1.0 - zero_cross)
        response = -((x - zero_cross) / inversion_span)
        response = max(-1.0, response)
        return response * self.strength * CORRELATION_NUDGE_SCALE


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
