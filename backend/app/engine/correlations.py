"""Pure point adjustments. Random draws belong to the generator, not traversal order."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from backend.app.models.attributes import AttributeName

Scores = Mapping[AttributeName, float]
Interval = tuple[float, float]


def _sample(interval: Interval, roll: float) -> float:
    low, high = interval
    return low + (high - low) * roll


@dataclass(frozen=True)
class StandardCorrelation:
    source: AttributeName
    target: AttributeName
    intensity: Interval

    def effect(self, scores: Scores, roll: float) -> float:
        return (scores[self.source] - 50.0) * _sample(self.intensity, roll)


@dataclass(frozen=True)
class BellCurveCorrelation:
    source: AttributeName
    target: AttributeName
    peak: float
    width: float
    intensity: Interval
    inversion_rate: float

    def effect(self, scores: Scores, roll: float) -> float:
        # Saturation is local to the original curve. Never bound the stored source here.
        value = max(1.0, min(100.0, scores[self.source]))
        if value <= self.peak:
            factor = (value - 50.0) / (self.peak - 50.0)
        elif value <= self.peak + self.width:
            factor = 1.0 - (value - self.peak) / self.width
        else:
            factor = -(value - (self.peak + self.width)) * self.inversion_rate
        return abs(value - 50.0) * _sample(self.intensity, roll) * max(-1.0, min(1.0, factor))


@dataclass(frozen=True)
class CoinFlipCorrelation:
    source: AttributeName
    target: AttributeName
    positive: Interval
    negative: Interval
    positive_probability: Callable[[Scores, int | None], float]

    def effect(self, scores: Scores, roll: float, coin: float, age: int | None) -> float:
        probability = max(0.2, min(0.8, self.positive_probability(scores, age)))
        interval = self.positive if coin < probability else self.negative
        return (scores[self.source] - 50.0) * _sample(interval, roll)


CorrelationRule = StandardCorrelation | BellCurveCorrelation | CoinFlipCorrelation
