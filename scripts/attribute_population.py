"""Generate paired population diagnostics. Run from root with NumPy installed."""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import random
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.generation.demographics import generate_age
from backend.app.generation.generator import apply_correlations, draw_base, final_scores
from backend.app.generation.archetypes import rank_labels
from backend.app.engine.correlation_matrix import CORRELATION_RULES
from backend.app.models.attributes import AttributeName


def sample(count: int, seed: int) -> dict[str, np.ndarray]:
    """Replay identical random draws with the former physical coefficients."""
    former = CORRELATION_RULES[:16] + [
        replace(rule, negative_intensity_min=-0.55, negative_intensity_max=-0.25)
        for rule in CORRELATION_RULES[16:]
    ]
    raw, adjusted, strong = (np.empty((count, 18)) for _ in range(3))
    effects = np.empty((count, 20))
    years = np.empty(count, dtype=int)
    labels = []
    rng = random.Random(seed)
    alternate = random.Random()
    for row in range(count):
        age = generate_age(rng)
        years[row] = age
        base = draw_base(rng)
        alternate.setstate(rng.getstate())
        trace = {}
        scores = apply_correlations(base, rng, age, trace=trace)
        comparison = apply_correlations(base, alternate, age, rules=former)
        raw[row] = list(base.values())
        adjusted[row] = list(scores.values())
        strong[row] = list(comparison.values())
        effects[row] = [trace[i] for i in range(1, 21)]
        labels.append(rank_labels(final_scores(scores))[0])
    return dict(raw=raw, adjusted=adjusted, strong=strong, effects=effects,
                years=years, labels=np.array(labels), names=np.array([n.value for n in AttributeName]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=270126)
    args = parser.parse_args()
    np.savez(args.output, **sample(args.count, args.seed))
