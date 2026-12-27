"""Section 40 tests: Attribute Correlation Engine."""

from __future__ import annotations

import random

import pytest

from backend.app.engine.correlation_matrix import CORRELATION_RULES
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


def test_all_rule_attributes_exist_in_attribute_name() -> None:
    """Every attribute referenced in CORRELATION_RULES must be a valid AttributeName."""
    valid = set(AttributeName)
    for rule in CORRELATION_RULES:
        assert rule.source in valid, f"Unknown source attribute: {rule.source}"
        assert rule.target in valid, f"Unknown target attribute: {rule.target}"


def test_every_rule_can_change_a_score() -> None:
    from backend.app.generation.generator import apply_correlations, draw_base
    reached = set()
    for seed in range(100):
        rng = random.Random(seed)
        trace = {}
        apply_correlations(draw_base(rng), rng, 30, trace=trace)
        assert set(trace) == set(range(1, 21))
        reached.update(i for i, delta in trace.items() if delta != 0)
    assert len(reached) == 20


def test_cycle_is_frozen_and_downstream_memory_cascades(monkeypatch) -> None:
    from backend.app.generation import generator as g
    a = AttributeName
    base = dict.fromkeys(a, 50.0)
    base.update({a.INTELLIGENCE: 90, a.STRENGTH: 80, a.EMPATHY: 65, a.DECEPTIVENESS: 80, a.LOYALTY: 75})
    changes = {}
    scores = g.apply_correlations(base, random.Random(42), 30, trace=changes)
    assert scores[a.INTELLIGENCE] == pytest.approx(90 + changes[15])
    assert scores[a.STRENGTH] == pytest.approx(80 + changes[17])
    assert scores[a.FOCUS] == pytest.approx(50 + g.combine([(4, changes[4]), (5, changes[5])]))
    assert changes[5] > 0
    assert changes[8] == pytest.approx(scores[a.LOYALTY] - 75)
    monkeypatch.setattr(g, "GROUPS", tuple(tuple(reversed(group)) for group in g.GROUPS))
    assert scores == g.apply_correlations(base, random.Random(42), 30)


def test_weights_bounds_and_label_independence() -> None:
    from backend.app.generation.generator import combine, final_scores
    assert combine([(2, -12), (3, 8), (1, 20)]) == 16
    assert combine([(2, -10), (1, 10)]) == 5
    assert list(final_scores({AttributeName.STRENGTH: -5, AttributeName.FOCUS: 113}).values()) == [1, 100]
    assert generate_attributes(ARCHETYPES["VILLAIN"], 1, random.Random(8)) == generate_attributes(
        ARCHETYPES["UNDERDOG"], 1, random.Random(8)
    )


def test_physical_draw_preserves_age_only() -> None:
    for rule in CORRELATION_RULES[16:]:
        assert isinstance(rule, CoinFlipCorrelation)
        assert (rule.negative_intensity_min, rule.negative_intensity_max) == (-0.30, -0.10)
        assert rule.probability_adjuster is not None
        for label in ARCHETYPES:
            assert rule.probability_adjuster({}, label, 27) == 0.1
            assert rule.probability_adjuster({}, label, 28) == 0.0
            assert rule.probability_adjuster({}, label, 40) == 0.0
