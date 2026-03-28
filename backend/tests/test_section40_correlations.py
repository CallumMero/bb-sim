"""Section 40 tests: Attribute Correlation Engine."""

from __future__ import annotations

import random

import pytest

from backend.app.engine.correlation_matrix import ARCHETYPE_ANCHORS, CORRELATION_RULES
from backend.app.engine.correlations import (
    BellCurveCorrelation,
    CoinFlipCorrelation,
    StandardCorrelation,
)
from backend.app.generation.archetypes import ARCHETYPES, get_archetype
from backend.app.generation.generator import generate_attributes
from backend.app.models.attributes import AttributeName


# ---------------------------------------------------------------------------
# Unit tests: correlation math
# ---------------------------------------------------------------------------


def test_standard_correlation_positive_nudge() -> None:
    """Positive strength should nudge target upward when source is above midpoint."""
    rule = StandardCorrelation(
        AttributeName.STRENGTH,
        AttributeName.ENDURANCE,
        intensity_min=0.5,
        intensity_max=0.5,
    )
    rng = random.Random(1)
    nudge = rule.compute_nudge(source_value=80.0, rng=rng)
    assert nudge > 0


def test_standard_correlation_negative_nudge() -> None:
    """Negative strength should nudge target downward when source is above midpoint."""
    rule = StandardCorrelation(
        AttributeName.EMPATHY,
        AttributeName.DECEPTIVENESS,
        intensity_min=-0.5,
        intensity_max=-0.5,
    )
    rng = random.Random(1)
    nudge = rule.compute_nudge(source_value=80.0, rng=rng)
    assert nudge < 0


def test_standard_correlation_zero_deviation_no_nudge() -> None:
    """Zero deviation produces zero nudge regardless of strength."""
    rule = StandardCorrelation(
        AttributeName.STRENGTH,
        AttributeName.ENDURANCE,
        intensity_min=0.9,
        intensity_max=0.9,
    )
    rng = random.Random(1)
    assert rule.compute_nudge(source_value=50.0, rng=rng) == 0.0


def test_bell_curve_inverts_at_extremes() -> None:
    """BellCurve should be positive at peak, near-zero at cross, then negative."""
    bell = BellCurveCorrelation(
        AttributeName.INTELLIGENCE,
        AttributeName.GAME_AWARENESS,
        peak_center=78.0,
        peak_width=10.0,
        max_positive_intensity_min=0.55,
        max_positive_intensity_max=0.55,
        inversion_rate=0.04,
    )
    rng = random.Random(1)
    peak_nudge = bell.compute_nudge(source_value=78.0, rng=rng)
    cross_nudge = bell.compute_nudge(source_value=88.0, rng=rng)
    extreme_nudge = bell.compute_nudge(source_value=95.0, rng=rng)

    assert peak_nudge > 0.0
    assert cross_nudge == pytest.approx(0.0, abs=1e-9)
    assert extreme_nudge < 0.0


def test_bell_curve_weaker_at_midrange() -> None:
    """BellCurve nudge at small deviation should be weaker than StandardCorrelation."""
    std = StandardCorrelation(
        AttributeName.INTELLIGENCE,
        AttributeName.GAME_AWARENESS,
        intensity_min=0.55,
        intensity_max=0.55,
    )
    bell = BellCurveCorrelation(
        AttributeName.INTELLIGENCE,
        AttributeName.GAME_AWARENESS,
        peak_center=78.0,
        peak_width=10.0,
        max_positive_intensity_min=0.55,
        max_positive_intensity_max=0.55,
        inversion_rate=0.04,
    )
    rng = random.Random(1)
    assert bell.compute_nudge(source_value=62.0, rng=rng) < std.compute_nudge(source_value=62.0, rng=rng)


def test_coin_flip_below_threshold_no_nudge() -> None:
    """CoinFlip should return 0 when source value is at midpoint (no deviation)."""
    rule = CoinFlipCorrelation(
        AttributeName.STRENGTH,
        AttributeName.COMPOSURE,
        base_positive_probability=1.0,
        positive_intensity_min=0.6,
        positive_intensity_max=0.6,
    )
    rng = random.Random(1)
    assert rule.compute_nudge(source_value=50.0, rng=rng) == 0.0


def test_coin_flip_above_threshold_can_fire() -> None:
    """CoinFlip with positive_prob=1.0 always uses positive intensity branch."""
    rule = CoinFlipCorrelation(
        AttributeName.STRENGTH,
        AttributeName.COMPOSURE,
        base_positive_probability=1.0,
        positive_intensity_min=0.5,
        positive_intensity_max=0.5,
    )
    rng = random.Random(1)
    assert rule.compute_nudge(source_value=80.0, rng=rng) == pytest.approx(15.0)


def test_coin_flip_probability_zero_never_fires() -> None:
    """CoinFlip with positive_prob=0.0 always uses the negative branch."""
    rule = CoinFlipCorrelation(
        AttributeName.STRENGTH,
        AttributeName.COMPOSURE,
        base_positive_probability=0.0,
        positive_intensity_min=0.5,
        positive_intensity_max=0.5,
        negative_intensity_min=-0.4,
        negative_intensity_max=-0.4,
        min_probability=0.0,
        max_probability=1.0,
    )
    rng = random.Random(1)
    assert rule.compute_nudge(source_value=80.0, rng=rng) == pytest.approx(-12.0)


# ---------------------------------------------------------------------------
# Integration tests: generate_attributes with correlations
# ---------------------------------------------------------------------------


def test_all_stats_within_global_bounds() -> None:
    """No generated attribute should escape the global [1, 100] bounds."""
    for archetype_name, archetype in ARCHETYPES.items():
        for seed in range(20):
            attr_set = generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(seed))
            for name, attr in attr_set.attributes.items():
                assert 1 <= attr.base_value <= 100, (
                    f"{archetype_name} seed={seed} {name.value} out of bounds: {attr.base_value}"
                )


def test_seeded_generation_is_deterministic() -> None:
    """Identical seed produces identical AttributeSet."""
    archetype = get_archetype("STRATEGIST")
    result_a = generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(42))
    result_b = generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(42))
    for name in AttributeName:
        assert result_a.get(name).base_value == result_b.get(name).base_value


def test_different_seeds_produce_different_results() -> None:
    """Different seeds should not produce identical AttributeSets."""
    archetype = get_archetype("MANIPULATOR")
    signatures = set()
    for seed in range(10):
        attr_set = generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(seed))
        signatures.add(tuple(attr_set.get(n).base_value for n in AttributeName))
    assert len(signatures) > 1


def test_comp_beast_physical_correlation_directionality() -> None:
    """COMP_BEAST: high Strength samples should on average have above-midpoint Endurance."""
    archetype = get_archetype("COMP_BEAST")
    strength_min, strength_max = archetype.attribute_ranges[AttributeName.STRENGTH]
    strength_mid = (strength_min + strength_max) / 2.0
    endurance_min, endurance_max = archetype.attribute_ranges[AttributeName.ENDURANCE]
    endurance_mid = (endurance_min + endurance_max) / 2.0

    high_strength_endurance: list[int] = []
    for seed in range(200):
        attr_set = generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(seed))
        if attr_set.get(AttributeName.STRENGTH).base_value > strength_mid:
            high_strength_endurance.append(attr_set.get(AttributeName.ENDURANCE).base_value)

    assert len(high_strength_endurance) > 50, "Not enough high-strength samples."
    avg_endurance = sum(high_strength_endurance) / len(high_strength_endurance)
    assert avg_endurance > endurance_mid, (
        f"Expected above-midpoint endurance for high-strength COMP_BEASTs, got avg={avg_endurance:.1f}"
    )


def test_deceptiveness_empathy_negative_correlation() -> None:
    """High Deceptiveness should on average correlate with below-midpoint Empathy."""
    archetype = get_archetype("MANIPULATOR")
    dec_min, dec_max = archetype.attribute_ranges[AttributeName.DECEPTIVENESS]
    dec_mid = (dec_min + dec_max) / 2.0
    emp_min, emp_max = archetype.attribute_ranges[AttributeName.EMPATHY]
    emp_mid = (emp_min + emp_max) / 2.0

    high_dec_empathy: list[int] = []
    for seed in range(200):
        attr_set = generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(seed))
        if attr_set.get(AttributeName.DECEPTIVENESS).base_value > dec_mid:
            high_dec_empathy.append(attr_set.get(AttributeName.EMPATHY).base_value)

    assert len(high_dec_empathy) > 50
    avg_empathy = sum(high_dec_empathy) / len(high_dec_empathy)
    assert avg_empathy < emp_mid, (
        f"Expected below-midpoint empathy for high-deceptiveness MANIPULATORs, got avg={avg_empathy:.1f}"
    )


def test_wildcard_has_higher_variance_than_strategist() -> None:
    """WILDCARD (low correlation scale) should show higher stat variance than STRATEGIST."""
    def variance(archetype_name: str, attr: AttributeName, seeds: int = 150) -> float:
        archetype = get_archetype(archetype_name)
        values = [
            generate_attributes(archetype=archetype, houseguest_id=1, rng=random.Random(s)).get(attr).base_value
            for s in range(seeds)
        ]
        mean = sum(values) / len(values)
        return sum((v - mean) ** 2 for v in values) / len(values)

    wildcard_var = variance("WILDCARD", AttributeName.INTELLIGENCE)
    strategist_var = variance("STRATEGIST", AttributeName.INTELLIGENCE)
    assert wildcard_var > strategist_var, (
        f"WILDCARD variance ({wildcard_var:.1f}) should exceed STRATEGIST ({strategist_var:.1f})"
    )


# ---------------------------------------------------------------------------
# Correlation matrix sanity checks
# ---------------------------------------------------------------------------


def test_all_rule_attributes_exist_in_attribute_name() -> None:
    """Every attribute referenced in CORRELATION_RULES must be a valid AttributeName."""
    valid = set(AttributeName)
    for rule in CORRELATION_RULES:
        assert rule.source in valid, f"Unknown source attribute: {rule.source}"
        assert rule.target in valid, f"Unknown target attribute: {rule.target}"


def test_all_archetype_anchors_have_positive_scale() -> None:
    """Every defined anchor must have a positive correlation_scale."""
    for name, anchor in ARCHETYPE_ANCHORS.items():
        assert anchor.correlation_scale > 0, f"Anchor for {name} has non-positive scale."


def test_all_anchor_archetypes_exist() -> None:
    """Every key in ARCHETYPE_ANCHORS must be a known archetype."""
    for name in ARCHETYPE_ANCHORS:
        assert name in ARCHETYPES, f"Anchor references unknown archetype: {name}"
