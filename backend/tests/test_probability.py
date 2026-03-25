"""Tests for the Section 6 probability engine."""

from __future__ import annotations

from collections import Counter
import random

import pytest

from backend.app.engine.probability import (
    CONTEXT_WEIGHTS,
    calculate_probability_distribution,
    calculate_raw_score,
    resolve_outcome,
    weighted_random_select,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return a complete 18-attribute set for test setup."""
    attributes: dict[AttributeName, Attribute] = {}
    for attribute_name in AttributeName:
        attributes[attribute_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=attribute_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def test_floor_guarantee_lowest_score_gets_minimum_probability() -> None:
    """A very low raw score should still receive the configured probability floor."""
    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, 1), (2, 90), (3, 90)],
        minimum_floor=0.05,
    )
    probabilities = dict(distribution)

    assert probabilities[1] >= 0.05
    assert sum(probabilities.values()) == pytest.approx(1.0, abs=1e-10)


def test_normalization_sum_is_exactly_one_within_tolerance() -> None:
    """Probability distributions should always normalize to one."""
    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, 12), (2, 44), (3, 87), (4, 9)],
        minimum_floor=0.03,
    )

    assert sum(probability for _, probability in distribution) == pytest.approx(1.0, abs=1e-10)


def test_distribution_sanity_twice_raw_score_is_twice_probability() -> None:
    """Without floor pressure, probability ratio should follow raw score ratio."""
    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, 20), (2, 10)],
        minimum_floor=0.01,
    )
    probabilities = dict(distribution)

    assert probabilities[1] / probabilities[2] == pytest.approx(2.0, abs=1e-10)


def test_statistical_distribution_matches_expected_within_two_percent() -> None:
    """10,000 weighted rolls should track expected probabilities within 2%."""
    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, 60), (2, 30), (3, 10)],
        minimum_floor=0.01,
    )
    expected = dict(distribution)
    rng = random.Random(20260325)
    wins: Counter[int] = Counter()

    for _ in range(10_000):
        winner_id, _ = weighted_random_select(distribution, rng=rng)
        wins[winner_id] += 1

    for participant_id, expected_probability in expected.items():
        observed_probability = wins[participant_id] / 10_000
        assert observed_probability == pytest.approx(expected_probability, abs=0.02)


def test_reproducibility_same_seed_same_result_across_hundred_runs() -> None:
    """Using the same seed should produce the same resolved result every time."""
    participant_scores = [(1, 42), (2, 37), (3, 21)]
    baseline = resolve_outcome(participant_scores, minimum_floor=0.03, random_seed=314159)

    for _ in range(100):
        result = resolve_outcome(participant_scores, minimum_floor=0.03, random_seed=314159)
        assert result.winner_id == baseline.winner_id
        assert result.roll_value == baseline.roll_value
        assert result.probability_distribution == baseline.probability_distribution
        assert result.raw_scores == baseline.raw_scores


def test_edge_case_single_participant_is_always_100_percent() -> None:
    """A one-participant roll should always resolve to 100% for that participant."""
    distribution, _ = calculate_probability_distribution(participant_scores=[(7, 99)])
    winner_id, roll_value = weighted_random_select(distribution, rng=random.Random(1))

    assert distribution == [(7, 1.0)]
    assert winner_id == 7
    assert 0.0 <= roll_value <= 1.0


def test_edge_case_two_equal_scores_is_fifty_fifty() -> None:
    """Equal raw scores should produce equal probabilities."""
    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, 100), (2, 100)],
        minimum_floor=0.01,
    )
    probabilities = dict(distribution)

    assert probabilities[1] == pytest.approx(0.5, abs=1e-10)
    assert probabilities[2] == pytest.approx(0.5, abs=1e-10)


def test_edge_case_all_zero_scores_is_equal_distribution() -> None:
    """When all raw scores are zero, probabilities should split evenly."""
    distribution, _ = calculate_probability_distribution(
        participant_scores=[(1, 0), (2, 0), (3, 0), (4, 0)],
        minimum_floor=0.01,
    )
    probabilities = dict(distribution)

    for probability in probabilities.values():
        assert probability == pytest.approx(0.25, abs=1e-10)


def test_calculate_raw_score_endurance_weights_matches_hand_math() -> None:
    """endurance_comp raw score should match a manual weighted sum."""
    attribute_set = _build_attribute_set(houseguest_id=1)
    attribute_set.attributes[AttributeName.ENDURANCE].current_value = 80.0
    attribute_set.attributes[AttributeName.STAMINA].current_value = 60.0
    attribute_set.attributes[AttributeName.COMPOSURE].current_value = 40.0
    attribute_set.attributes[AttributeName.FOCUS].current_value = 20.0

    score = calculate_raw_score(attribute_set, CONTEXT_WEIGHTS["endurance_comp"])
    expected = (80.0 * 0.40) + (60.0 * 0.25) + (40.0 * 0.20) + (20.0 * 0.15)

    assert score == pytest.approx(expected, abs=1e-10)
