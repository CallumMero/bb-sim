"""Directed effects in the stable, one-based order of attribute-generation-decisions.md."""

from dataclasses import replace

from backend.app.engine.correlations import (
    BellCurveCorrelation,
    CoinFlipCorrelation,
    CorrelationRule,
    Scores,
    StandardCorrelation,
)
from backend.app.models.attributes import AttributeName as A


def _empathy_probability(scores: Scores, age: int | None) -> float:
    # Integer percentage points keep equality at thresholds unambiguous.
    percent = 50
    if scores[A.INTELLIGENCE] > 70:
        percent += 15
    if scores[A.LOYALTY] > 70:
        percent -= 20
    if scores[A.GAME_AWARENESS] > 65:
        percent += 10
    return percent / 100


def _no_physical_effect(scores: Scores, age: int | None) -> float:
    return 0.60 if age is not None and age < 28 else 0.50


_PHYSICAL = tuple(
    CoinFlipCorrelation(A.INTELLIGENCE, target, (0.0, 0.0), (-0.30, -0.10), _no_physical_effect)
    for target in (A.STRENGTH, A.ENDURANCE, A.AGILITY, A.STAMINA)
)

CORRELATION_RULES: tuple[CorrelationRule, ...] = (
    BellCurveCorrelation(A.STRENGTH, A.ENDURANCE, 78, 10, (0.30, 0.70), 0.04),
    BellCurveCorrelation(A.STRENGTH, A.AGILITY, 75, 8, (0.30, 0.60), 0.05),
    StandardCorrelation(A.INTELLIGENCE, A.MEMORY, (0.30, 0.60)),
    StandardCorrelation(A.INTELLIGENCE, A.FOCUS, (0.20, 0.50)),
    StandardCorrelation(A.MEMORY, A.FOCUS, (0.20, 0.40)),
    StandardCorrelation(A.CHARISMA, A.PERSUASION, (0.40, 0.80)),
    StandardCorrelation(A.CHARISMA, A.EMPATHY, (0.20, 0.50)),
    StandardCorrelation(A.EMPATHY, A.LOYALTY, (0.30, 0.60)),
    StandardCorrelation(A.PERSUASION, A.DECEPTIVENESS, (0.20, 0.50)),
    StandardCorrelation(A.DECEPTIVENESS, A.EMPATHY, (-0.50, -0.25)),
    StandardCorrelation(A.DECEPTIVENESS, A.COMPOSURE, (0.20, 0.50)),
    StandardCorrelation(A.INTELLIGENCE, A.GAME_AWARENESS, (0.20, 0.50)),
    StandardCorrelation(A.PERCEPTIVENESS, A.EMPATHY, (0.10, 0.30)),
    StandardCorrelation(A.LOYALTY, A.DECEPTIVENESS, (-0.60, -0.30)),
    StandardCorrelation(A.STRENGTH, A.INTELLIGENCE, (-0.18, -0.05)),
    CoinFlipCorrelation(A.EMPATHY, A.DECEPTIVENESS, (0.30, 0.60), (-0.80, -0.40), _empathy_probability),
    *_PHYSICAL,
)

# For paired diagnostics only. This varies intensity without changing the graph or age effect.
FORMER_PHYSICAL_RULES = CORRELATION_RULES[:-len(_PHYSICAL)] + tuple(
    replace(rule, negative=(-0.55, -0.25)) for rule in _PHYSICAL
)
