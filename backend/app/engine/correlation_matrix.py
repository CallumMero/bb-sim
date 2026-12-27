"""Attribute correlation rules in stable ID order."""

from __future__ import annotations

from collections.abc import Mapping

from backend.app.engine.correlations import (
    BellCurveCorrelation,
    CoinFlipCorrelation,
    CorrelationRule,
    StandardCorrelation,
)
from backend.app.models.attributes import AttributeName


def _empathy_deceptiveness_adjuster(
    generated_values: Mapping[AttributeName, float],
    archetype_name: str | None,
    age: int | None,
) -> float:
    """Weighted coin shifts for dark-empath vs honest-empath outcomes."""
    del archetype_name, age
    delta = 0.0
    if generated_values.get(AttributeName.INTELLIGENCE, 50.0) > 70.0:
        delta += 0.15
    if generated_values.get(AttributeName.LOYALTY, 50.0) > 70.0:
        delta -= 0.20
    if generated_values.get(AttributeName.GAME_AWARENESS, 50.0) > 65.0:
        delta += 0.10
    return delta


def _intelligence_physical_adjuster(
    generated_values: Mapping[AttributeName, float],
    archetype_name: str | None,
    age: int | None,
) -> float:
    """Weighted coin shifts for smart-athlete vs bookworm outcomes."""
    del generated_values, archetype_name
    return 0.10 if age is not None and age < 28 else 0.0


CORRELATION_FIRST_PASS_RULES: list[CorrelationRule] = [
    # Physical bell curves from strength.
    BellCurveCorrelation(
        source=AttributeName.STRENGTH,
        target=AttributeName.ENDURANCE,
        peak_center=78.0,
        peak_width=10.0,
        max_positive_intensity_min=0.30,
        max_positive_intensity_max=0.70,
        inversion_rate=0.04,
    ),
    BellCurveCorrelation(
        source=AttributeName.STRENGTH,
        target=AttributeName.AGILITY,
        peak_center=75.0,
        peak_width=8.0,
        max_positive_intensity_min=0.30,
        max_positive_intensity_max=0.60,
        inversion_rate=0.05,
    ),
    # Mental intra-cluster.
    StandardCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.MEMORY,
        intensity_min=0.30,
        intensity_max=0.60,
    ),
    StandardCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.FOCUS,
        intensity_min=0.20,
        intensity_max=0.50,
    ),
    StandardCorrelation(
        source=AttributeName.MEMORY,
        target=AttributeName.FOCUS,
        intensity_min=0.20,
        intensity_max=0.40,
    ),
    # Social intra-cluster.
    StandardCorrelation(
        source=AttributeName.CHARISMA,
        target=AttributeName.PERSUASION,
        intensity_min=0.40,
        intensity_max=0.80,
    ),
    StandardCorrelation(
        source=AttributeName.CHARISMA,
        target=AttributeName.EMPATHY,
        intensity_min=0.20,
        intensity_max=0.50,
    ),
    StandardCorrelation(
        source=AttributeName.EMPATHY,
        target=AttributeName.LOYALTY,
        intensity_min=0.30,
        intensity_max=0.60,
    ),
    StandardCorrelation(
        source=AttributeName.PERSUASION,
        target=AttributeName.DECEPTIVENESS,
        intensity_min=0.20,
        intensity_max=0.50,
    ),
    StandardCorrelation(
        source=AttributeName.DECEPTIVENESS,
        target=AttributeName.EMPATHY,
        intensity_min=-0.50,
        intensity_max=-0.25,
    ),
    StandardCorrelation(
        source=AttributeName.DECEPTIVENESS,
        target=AttributeName.COMPOSURE,
        intensity_min=0.20,
        intensity_max=0.50,
    ),
]


CORRELATION_SECOND_PASS_RULES: list[CorrelationRule] = [
    StandardCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.GAME_AWARENESS,
        intensity_min=0.20,
        intensity_max=0.50,
    ),
    StandardCorrelation(
        source=AttributeName.PERCEPTIVENESS,
        target=AttributeName.EMPATHY,
        intensity_min=0.10,
        intensity_max=0.30,
    ),
    StandardCorrelation(
        source=AttributeName.LOYALTY,
        target=AttributeName.DECEPTIVENESS,
        intensity_min=-0.60,
        intensity_max=-0.30,
    ),
    StandardCorrelation(
        source=AttributeName.STRENGTH,
        target=AttributeName.INTELLIGENCE,
        intensity_min=-0.18,
        intensity_max=-0.05,
    ),
]


CORRELATION_THIRD_PASS_RULES: list[CorrelationRule] = [
    CoinFlipCorrelation(
        source=AttributeName.EMPATHY,
        target=AttributeName.DECEPTIVENESS,
        base_positive_probability=0.50,
        positive_intensity_min=0.30,
        positive_intensity_max=0.60,
        negative_intensity_min=-0.80,
        negative_intensity_max=-0.40,
        min_probability=0.20,
        max_probability=0.80,
        probability_adjuster=_empathy_deceptiveness_adjuster,
    ),
    CoinFlipCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.STRENGTH,
        base_positive_probability=0.50,
        positive_intensity_min=None,
        positive_intensity_max=None,
        negative_intensity_min=-0.30,
        negative_intensity_max=-0.10,
        min_probability=0.20,
        max_probability=0.80,
        probability_adjuster=_intelligence_physical_adjuster,
    ),
    CoinFlipCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.ENDURANCE,
        base_positive_probability=0.50,
        positive_intensity_min=None,
        positive_intensity_max=None,
        negative_intensity_min=-0.30,
        negative_intensity_max=-0.10,
        min_probability=0.20,
        max_probability=0.80,
        probability_adjuster=_intelligence_physical_adjuster,
    ),
    CoinFlipCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.AGILITY,
        base_positive_probability=0.50,
        positive_intensity_min=None,
        positive_intensity_max=None,
        negative_intensity_min=-0.30,
        negative_intensity_max=-0.10,
        min_probability=0.20,
        max_probability=0.80,
        probability_adjuster=_intelligence_physical_adjuster,
    ),
    CoinFlipCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.STAMINA,
        base_positive_probability=0.50,
        positive_intensity_min=None,
        positive_intensity_max=None,
        negative_intensity_min=-0.30,
        negative_intensity_max=-0.10,
        min_probability=0.20,
        max_probability=0.80,
        probability_adjuster=_intelligence_physical_adjuster,
    ),
]


CORRELATION_RULES: list[CorrelationRule] = (
    CORRELATION_FIRST_PASS_RULES
    + CORRELATION_SECOND_PASS_RULES
    + CORRELATION_THIRD_PASS_RULES
)
