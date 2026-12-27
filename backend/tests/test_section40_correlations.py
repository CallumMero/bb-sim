"""BAL-08 regression tests for the approved profile generator."""

from collections import Counter
import random
from unittest.mock import Mock

import pytest

from backend.app.engine.correlation_matrix import CORRELATION_RULES
from backend.app.engine.correlations import BellCurveCorrelation, CoinFlipCorrelation, StandardCorrelation
from backend.app.generation import generator
from backend.app.generation.archetypes import ARCHETYPES, classify, secondary_label
from backend.app.generation.generator import draw_base, generate_attributes, resolve_scores
from backend.app.models.attributes import AttributeName as A


def _fixed_draws(*coins: float) -> Mock:
    rng = Mock(spec=random.Random)
    rng.random.side_effect = [0.5] * 20 + list(coins or (0.99,) * 5)
    return rng


def test_independent_unbounded_draws() -> None:
    rng = Mock(spec=random.Random)
    draws = [-5.7, 105.8, *range(16)]
    rng.normalvariate.side_effect = draws
    scores = draw_base(rng)
    assert scores == dict(zip(A, draws, strict=True))
    assert [call.args for call in rng.normalvariate.call_args_list] == [(50, 20)] * 18


@pytest.mark.parametrize("number,peak,edge,inversion", [(1, 78, 88, 0.04), (2, 75, 83, 0.05)])
def test_curve_preserves_peak_fade_and_inversion(number: int, peak: int, edge: int, inversion: float) -> None:
    rule = CORRELATION_RULES[number - 1]
    assert isinstance(rule, BellCurveCorrelation)

    def effect(value: float) -> float:
        return rule.effect({A.STRENGTH: value}, 0.0)

    assert effect(40) < effect(50) == 0
    assert 0 < effect(60) < effect(peak)
    assert effect(peak) == pytest.approx((peak - 50) * 0.3)
    assert 0 < effect(peak + 1) < effect(peak)
    assert effect(edge) == 0
    assert effect(edge + 5) == pytest.approx(-(edge + 5 - 50) * 0.3 * 5 * inversion)


def test_every_rule_runs_once_including_zero_contributions(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = Counter()

    def observe(method):
        def wrapped(rule, *args):
            calls[rule] += 1
            return method(rule, *args)
        return wrapped

    for kind in (StandardCorrelation, BellCurveCorrelation, CoinFlipCorrelation):
        monkeypatch.setattr(kind, "effect", observe(kind.effect))
    neutral = dict.fromkeys(A, 50.0)
    result = resolve_scores(neutral, _fixed_draws(), age=40)
    assert len(set(CORRELATION_RULES)) == 20
    assert calls == Counter(CORRELATION_RULES)
    assert result.effects == result.applied == dict.fromkeys(range(1, 21), 0.0)
    assert result.raw == result.final == neutral


def test_matrix_cascades_external_scores_and_freezes_cycles() -> None:
    base = dict.fromkeys(A, 70.0)
    result = resolve_scores(base, _fixed_draws(), age=28)
    # Rules 15 and 17 use original 70s. Physical/mental children read 66 and 67.7.
    assert result.raw[A.STRENGTH] == pytest.approx(66.0)
    assert result.raw[A.INTELLIGENCE] == pytest.approx(67.7)
    assert result.effects == pytest.approx({
        1: 16 * 0.5 * 16 / 28, 2: 16 * 0.45 * 16 / 25,
        3: 17.7 * 0.45, 4: 17.7 * 0.35, 5: (20 + 17.7 * 0.45) * 0.30,
        6: 12, 7: 7, 8: 9, 9: 32 * 0.35, 10: -7.5,
        # Deceptiveness receives -12, +11.2 and -9. Composure uses the combined result.
        11: (20 - 12 + 5.6 - 2.25) * 0.35, 12: 17.7 * 0.35, 13: 4, 14: -9,
        15: -2.3, 16: -12, 17: -4, 18: -3.54, 19: -3.54, 20: -3.54,
    })
    assert all(result.effects.values())
    assert result.raw[A.EMPATHY] == pytest.approx(70 - 7.5 + 3.5 + 1)
    assert result.raw[A.LOYALTY] == pytest.approx(79)
    assert result.raw[A.DECEPTIVENESS] == pytest.approx(70 - 12 + 5.6 - 2.25)
    for name in (A.CREATIVITY, A.ADAPTABILITY, A.RISK_TOLERANCE):
        assert result.raw[name] == base[name]


def test_conditional_coin_uses_completed_intelligence_awareness_and_frozen_loyalty() -> None:
    base = dict.fromkeys(A, 50.0)
    base.update({A.STRENGTH: 40, A.INTELLIGENCE: 70, A.GAME_AWARENESS: 60, A.LOYALTY: 70, A.EMPATHY: 80})
    # Adjusted Intelligence >70, awareness >65, original Loyalty ==70. Positive chance is 75%.
    for coin, expected in ((0.749, 13.5), (0.75, -18)):
        result = resolve_scores(base, _fixed_draws(coin, 0, 0, 0, 0), age=30)
        assert result.raw[A.LOYALTY] > 70
        assert result.effects[16] == pytest.approx(expected)
    base[A.LOYALTY] = 71
    assert resolve_scores(base, _fixed_draws(0.56, 0, 0, 0, 0), age=30).effects[16] < 0


@pytest.mark.parametrize("intelligence,change", [(90, -8), (10, 8)])
@pytest.mark.parametrize("age,active", [(27, (0, 0, 0, 1)), (28, (0, 1, 1, 1)), (45, (0, 1, 1, 1))])
def test_physical_draws_are_separate_age_sensitive_and_reversible(intelligence, change, age, active) -> None:
    base = dict.fromkeys(A, 50.0)
    base[A.INTELLIGENCE] = intelligence
    coins = (0.5, 0.49, 0.50, 0.59, 0.60)
    for former, scale in ((False, 1), (True, 2)):
        result = resolve_scores(base, _fixed_draws(*coins), age=age, former_physical=former)
        assert [result.effects[i] for i in range(17, 21)] == pytest.approx([flag * change * scale for flag in active])


def test_diminishing_returns_use_magnitude_then_rule_id() -> None:
    weighted = generator._diminish({1: 20, 2: -12, 3: 8})
    assert sum(weighted.values()) == 16
    assert generator._diminish({16: -10, 9: 10, 14: -10}) == {9: 10, 14: -5, 16: -2.5}


def test_traversal_independence_including_rng(monkeypatch: pytest.MonkeyPatch) -> None:
    base = draw_base(random.Random(3))
    rng = random.Random(42)
    expected = resolve_scores(base, rng, age=25)
    monkeypatch.setattr(generator, "_STAGES", tuple(stage[::-1] for stage in generator._STAGES))
    monkeypatch.setattr(generator, "_INCOMING", {key: ids[::-1] for key, ids in generator._INCOMING.items()})
    reversed_rng = random.Random(42)
    assert resolve_scores(dict(reversed(base.items())), reversed_rng, age=25) == expected
    assert reversed_rng.getstate() == rng.getstate()


def test_precision_survives_until_rounding_then_capping() -> None:
    base = dict.fromkeys(A, 50.0)
    base.update({A.INTELLIGENCE: 125.8, A.MEMORY: 90.1, A.CREATIVITY: -3.9, A.ADAPTABILITY: 100.3})
    result = resolve_scores(base, _fixed_draws(), age=25)
    assert result.raw[A.MEMORY] == pytest.approx(90.1 + 75.8 * 0.45)
    assert result.effects[5] == pytest.approx((result.raw[A.MEMORY] - 50) * 0.30)
    assert result.rounded[A.CREATIVITY] == -4 and result.final[A.CREATIVITY] == 1
    assert result.rounded[A.INTELLIGENCE] == 126 and result.final[A.INTELLIGENCE] == 100
    assert result.raw[A.ADAPTABILITY] == 100.3 and result.rounded[A.ADAPTABILITY] == 100


def test_labels_are_distinct_and_ties_are_alphabetical() -> None:
    assert len(ARCHETYPES) == 9
    assert all(sum(map(abs, weights.values())) == 10 for weights in ARCHETYPES.values())
    scores = dict.fromkeys(A, 50)
    assert classify(scores) == ("COMP_BEAST", "FLOATER")
    assert secondary_label(scores, "COMP_BEAST") == "FLOATER"
    assert secondary_label(scores, "HISTORICAL") == "COMP_BEAST"
    for label, weights in ARCHETYPES.items():
        profile = {name: 50 + 10 * weights.get(name, 0) for name in A}
        primary, secondary = classify(profile)
        assert primary == label and secondary != primary
    del scores[A.LOYALTY]
    with pytest.raises(ValueError):
        classify(scores)


def test_generate_attributes_is_seeded_and_bounded() -> None:
    signatures = set()
    for seed in range(100):
        first = generate_attributes(1, random.Random(seed), age=28)
        assert first == generate_attributes(1, random.Random(seed), age=28)
        signature = tuple(first.get(name).base_value for name in A)
        assert all(1 <= score <= 100 for score in signature)
        signatures.add(signature)
    assert len(signatures) == 100
