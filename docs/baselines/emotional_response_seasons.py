"""Compare the veto baseline and the emotional response engine in isolated databases."""

import csv
import io
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile


def setup(path):
    os.chdir(path)
    sys.path.insert(0, path)
    os.environ["DATABASE_PATH"] = ":memory:"


def simulate(seed):
    from backend.tests.season_helpers import create_season, play_out, value, rows

    with TemporaryDirectory() as work:
        db = Path(work) / "game.db"
        create_season({"houseguest_count": 14, "seed": seed}, db_path=db)
        initial = tuple(tuple(row) for row in rows(db, "SELECT * FROM attributes ORDER BY id"))
        result = play_out(db)
        ballots = result["jury_votes"]
        assert len(ballots) == 7
        assert all(abs(sum(p for _, p in vote["distribution"]) - 1) < 1e-9 for vote in ballots)
        counts = [
            value(db, "SELECT count(*) FROM events WHERE event_type=?", kind)
            for kind in ("argument", "alliance_formed")
        ]
        encounters = value(
            db,
            "SELECT count(*) FROM events WHERE event_type='diary_room' AND json_extract(data_json,'$.outcome') IS NOT NULL",
        )
        bitterness = [100 - f["resentment_inverse"] for vote in ballots for f in vote["factors"].values()]
        return initial, [encounters, *counts, sum(bitterness) / len(bitterness), result["winner_id"]]


def batch(revision):
    with TemporaryDirectory() as work:
        archive = subprocess.check_output(["git", "archive", "--format=zip", revision, "backend", "data"])
        zipfile.ZipFile(io.BytesIO(archive)).extractall(work)
        with multiprocessing.Pool(6, initializer=setup, initargs=(work,)) as pool:
            return pool.map(simulate, range(100), chunksize=1)


if __name__ == "__main__":
    before, after = batch("bcb47c1"), batch(sys.argv[1] if len(sys.argv) > 1 else "HEAD")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    fields = ["encounters", "arguments", "formations", "mean_bitterness", "winner"]
    writer.writerow(["seed", *(f"{f}_{v}" for v in ("before", "after") for f in fields)])
    for seed, (a, b) in enumerate(zip(before, after, strict=True)):
        assert a[0] == b[0], seed
        writer.writerow([seed, *a[1], *b[1]])
