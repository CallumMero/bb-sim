"""Compare each actual replacement with zero disruption at the identical decision."""

import os

os.environ["DATABASE_PATH"] = ":memory:"

import inspect
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.app.engine import nominations as nom, weekly_loop
from backend.tests.season_helpers import create_season, play_out

calculate = nom.calculate_nomination_probabilities
rows = []


escape = "none"


def replacement(*args, **kwargs):
    global escape
    bound = inspect.signature(nom.select_replacement_nominee).bind(*args, **kwargs).arguments
    saved = bound["saved_nominee"].id
    plan = bound["plan"]
    winner = bound["veto_winner_id"]
    weight = plan.disruption(bound["hoh"].id, winner, saved)
    if plan.backdoor is not None:
        escape = "blocked" if weight else "backdoor"
    elif len(plan.targets) == 2 and weight:
        escape = "dual"
    elif weight:
        escape = "self" if winner == saved else "third_party"
    else:
        escape = "unaffected"
    try:
        return nom.select_replacement_nominee(*args, **kwargs)
    finally:
        escape = "none"


def trace(*args, **kwargs):
    dist = calculate(*args, **kwargs)
    if escape != "none":
        actual = dict(dist)
        control = dict(calculate(*args, **{**kwargs, "disruption": 0, "preferred_id": None}))
        delta = [abs(actual[k] - control[k]) for k in actual]
        rows.append((escape, len(dist), max(delta), sum(delta) / 2))
    return dist


def run(i):
    rows.clear()
    with (
        TemporaryDirectory() as tmp,
        patch.object(weekly_loop, "select_replacement_nominee", replacement),
        patch.object(nom, "calculate_nomination_probabilities", trace),
    ):
        db = Path(tmp) / "season.db"
        create_season({"houseguest_count": 14, "seed": i}, db_path=db)
        play_out(db)
        return list(rows)


if __name__ == "__main__":
    from multiprocessing import Pool

    with Pool(6) as pool:
        data = sum(pool.map(run, range(100)), [])
    for kind in ("self", "third_party", "dual", "blocked", "backdoor", "unaffected"):
        subset = [r for r in data if r[0] == kind]
        choices = [r for r in subset if r[1] > 1]
        if not choices:
            print(kind, len(subset), 0)
            continue
        print(
            kind,
            len(subset),
            len(choices),
            sum(r[2] > 1e-12 for r in choices),
            100 * sum(r[3] for r in choices) / len(choices),
            100 * max(r[2] for r in choices),
        )
