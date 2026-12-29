"""Compare two Git revisions in disposable Classic universes. Run from repository root."""

import csv
from dataclasses import replace
import io
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile


def setup(path):
    os.chdir(path)
    sys.path.insert(0, str(path))
    os.environ["DATABASE_PATH"] = ":memory:"


def simulate(seed):
    from backend.app.engine import nominations as engine, weekly_loop
    from backend.tests.season_helpers import create_season, play_out, rows, value

    original = weekly_loop.select_nominees
    nominations = []
    active = []
    shifts = []

    calculate = engine.calculate_nomination_probabilities

    def check(*args, **kwargs):
        result = calculate(*args, **kwargs)
        emotions = kwargs.get("emotions")
        if emotions is not None:
            before = dict(result)

            control = dict(calculate(*args, **{**kwargs, "emotions": replace(emotions, pressure={})}))
            active.append(int(bool(before.keys() & emotions.pressure.keys())))
            shifts.append(max(abs(before[k] - control[k]) for k in before))
        return result

    def record(**kwargs):
        first, second = original(**kwargs)
        nominations.append(first)
        return first, second

    with (
        TemporaryDirectory() as work,
        patch.object(weekly_loop, "select_nominees", record),
        patch.object(engine, "calculate_nomination_probabilities", check),
    ):
        db = Path(work) / "game.db"
        create_season({"houseguest_count": 14, "seed": seed}, db_path=db)
        initial = [
            list(map(tuple, rows(db, query)))
            for query in (
                "SELECT * FROM attributes ORDER BY id",
                "SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust FROM relationships ORDER BY id",
            )
        ]
        winner = play_out(db)["winner_id"]
        formed = value(db, "SELECT COUNT(*) FROM events WHERE event_type='alliance_formed'")
        assert len(nominations) == 11
        return (
            initial,
            nominations[0],
            winner,
            formed,
            len(active),
            sum(active),
            sum(d > 1e-12 for d in shifts),
            max(shifts, default=0.0),
        )


def batch(revision):
    with TemporaryDirectory() as work:
        archive = subprocess.check_output(["git", "archive", "--format=zip", revision, "backend", "data"])
        zipfile.ZipFile(io.BytesIO(archive)).extractall(work)
        with multiprocessing.Pool(6, initializer=setup, initargs=(work,)) as pool:
            return pool.map(simulate, range(100), chunksize=1)


if __name__ == "__main__":
    old, new = batch("f1237ef"), batch("HEAD")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "seed",
            "first_before",
            "winner_before",
            "formations_before",
            "first_after",
            "winner_after",
            "formations_after",
            "pools",
            "eligible_setback",
            "changed_odds",
            "largest_shift",
        ]
    )
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        assert a[0] == b[0], i
        writer.writerow([i, *a[1:4], *b[1:]])
