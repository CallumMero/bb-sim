"""Attribute correlation types for the houseguest generation pipeline."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from random import Random
from typing import Callable, Union

from backend.app.models.attributes import AttributeName


ProbabilityAdjuster = Callable[[Mapping[AttributeName, float], str | None, int | None], float]


@dataclass(frozen=True)
class StandardCorrelation:
    """
    Linear correlation using a randomized pull intensity.

    `source_value` should be in the 1..100 stat range.
    """

    source: AttributeName
    target: AttributeName
    intensity_min: float
    intensity_max: float

    def compute_nudge(
        self,
        *,
        source_value: float,
        rng: Random,
        generated_values: Mapping[AttributeName, float] | None = None,
        archetype_name: str | None = None,
        age: int | None = None,
    ) -> float:
        """Return point adjustment to apply to the target attribute."""
        del generated_values, archetype_name, age
        source_deviation = float(source_value) - 50.0
        intensity = rng.uniform(self.intensity_min, self.intensity_max)
        return source_deviation * intensity


@dataclass(frozen=True)
class BellCurveCorrelation:
    """
    Smooth bell-curve-style pull that inverts at extreme source values.

    This follows the spec shape:
    - Rise toward a positive peak.
    - Fade to zero across a transition width.
    - Invert into negative pull beyond the transition edge.
    """

    source: AttributeName
    target: AttributeName
    peak_center: float
    peak_width: float
    max_positive_intensity_min: float
    max_positive_intensity_max: float
    inversion_rate: float

    def compute_nudge(
        self,
        *,
        source_value: float,
        rng: Random,
        generated_values: Mapping[AttributeName, float] | None = None,
        archetype_name: str | None = None,
        age: int | None = None,
    ) -> float:
        """Return point adjustment using bell-curve rise/fade/inversion."""
        del generated_values, archetype_name, age

        anchor = max(1.0, min(100.0, float(source_value)))
        anchor_deviation_abs = abs(anchor - 50.0)
        intensity = rng.uniform(self.max_positive_intensity_min, self.max_positive_intensity_max)

        if anchor <= self.peak_center:
            denominator = max(1e-6, self.peak_center - 50.0)
            pull_factor = (anchor - 50.0) / denominator
        elif anchor <= self.peak_center + self.peak_width:
            transition_progress = (anchor - self.peak_center) / max(1e-6, self.peak_width)
            pull_factor = 1.0 - transition_progress
        else:
            overshoot = anchor - (self.peak_center + self.peak_width)
            pull_factor = -(overshoot * self.inversion_rate)

        pull_factor = max(-1.0, min(1.0, pull_factor))
        return anchor_deviation_abs * intensity * pull_factor


@dataclass(frozen=True)
class CoinFlipCorrelation:
    """
    Character-driven coin flip correlation with bounded probability.

    The coin controls whether we apply a positive or negative intensity range.
    If one range is omitted, that side is treated as a "no-impact" result.
    """

    source: AttributeName
    target: AttributeName
    base_positive_probability: float = 0.5
    positive_intensity_min: float | None = None
    positive_intensity_max: float | None = None
    negative_intensity_min: float | None = None
    negative_intensity_max: float | None = None
    min_probability: float = 0.20
    max_probability: float = 0.80
    probability_adjuster: ProbabilityAdjuster | None = None

    def _pick_intensity(self, *, positive_side: bool, rng: Random) -> float:
        """Return sampled intensity for selected side or 0.0 for no-impact."""
        if positive_side:
            if self.positive_intensity_min is None or self.positive_intensity_max is None:
                return 0.0
            return rng.uniform(self.positive_intensity_min, self.positive_intensity_max)
        if self.negative_intensity_min is None or self.negative_intensity_max is None:
            return 0.0
        return rng.uniform(self.negative_intensity_min, self.negative_intensity_max)

    def compute_nudge(
        self,
        *,
        source_value: float,
        rng: Random,
        generated_values: Mapping[AttributeName, float] | None = None,
        archetype_name: str | None = None,
        age: int | None = None,
    ) -> float:
        """Return point adjustment derived from a weighted coin outcome."""
        source_deviation = float(source_value) - 50.0
        adjusted_probability = self.base_positive_probability
        if self.probability_adjuster is not None:
            adjusted_probability += self.probability_adjuster(
                generated_values or {},
                archetype_name,
                age,
            )
        adjusted_probability = max(
            self.min_probability,
            min(self.max_probability, adjusted_probability),
        )
        positive_side = rng.random() < adjusted_probability
        intensity = self._pick_intensity(positive_side=positive_side, rng=rng)
        return source_deviation * intensity


CorrelationRule = Union[StandardCorrelation, BellCurveCorrelation, CoinFlipCorrelation]


@dataclass(frozen=True)
class ArchetypeAnchor:
    """Per-archetype multiplier applied to correlation nudge magnitudes."""

    correlation_scale: float = 1.0


__all__ = [
    "ArchetypeAnchor",
    "BellCurveCorrelation",
    "CoinFlipCorrelation",
    "CorrelationRule",
    "ProbabilityAdjuster",
    "StandardCorrelation",
]
