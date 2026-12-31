"""Rewinding must put a season back exactly, or refuse."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import subprocess
import sys

import pytest

from backend.app.database import get_connection
from backend.app.engine import season_manager
from backend.app.engine.season_manager import (
    CompletedSeasonRewindError,
    IncompatibleSnapshotError,
    advance_season,
    create_season,
    restore_snapshot,
)
from backend.app.viewing.cursor import get_cursor
from backend.tests.season_helpers import (
    copy_save,
    create_legacy_season,
    dump_state,
    load_season,
    play,
    play_out,
    rows,
    value,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("seed", range(1, 21))
def test_rewind_then_continue_equals_never_rewinding(tmp_path: Path, seed: int) -> None:
    """Every simulation and career table, winner included, must match the control."""
    cast = 12 + seed % 7
    control, original = tmp_path / "control.db", tmp_path / "original.db"
    create_season({"houseguest_count": cast, "seed": seed}, db_path=control)
    play(control, cast - 2)
    copy_save(control, original)
    expected_finale = play_out(control)
    expected = dump_state(control)

    # Early, first juror seated, and final four: a different one leads for each seed.
    weeks = [2, cast - 8, cast - 4]
    for week in (weeks[seed % 3], weeks[(seed + 1) % 3]):
        rewound = copy_save(original, tmp_path / f"rewound-{week}.db")
        restore_snapshot(1, week, db_path=rewound)
        assert value(rewound, "SELECT COUNT(*) FROM modifiers;") > 0
        assert (value(rewound, "SELECT COUNT(*) FROM jury_respect;") > 0) == (week >= cast - 8)
        finale = play_out(rewound)
        assert finale["winner_id"] == expected_finale["winner_id"]
        actual = dump_state(rewound)
        assert [table for table in expected if actual[table] != expected[table]] == []


def test_restored_state_is_identical_to_the_moment_it_was_saved(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    # This fixture includes both current and departed alliance members by week eight.
    create_season({"houseguest_count": 14, "seed": 0}, db_path=db_path)
    play(db_path, 8)
    before = dump_state(db_path)
    for table in ("modifiers", "jury_respect", "jury_bitterness", "personality_drift_log"):
        assert before[table], f"{table} must hold rows for this to prove anything"
    assert any(row["left_week"] is not None for row in before["alliance_members"])
    assert {row["role"] for row in before["alliance_members"]} == {"leader", "member"}

    play(db_path, 3)
    restore_snapshot(1, 8, db_path=db_path)

    assert dump_state(db_path) == before
    with closing(get_connection(db_path)) as connection:
        assert get_cursor(connection, 1).event_id == before["events"][-1]["id"]
        assert connection.execute("PRAGMA foreign_key_check;").fetchall() == []
    assert value(db_path, "SELECT MAX(week_number) FROM snapshots;") == 8
    assert value(
        db_path, "SELECT COUNT(*) FROM narrative_log WHERE event_id IS NOT NULL AND event_id NOT IN (SELECT id FROM events);"
    ) == 0


def test_rewind_survives_a_restart(tmp_path: Path) -> None:
    db_path, control = tmp_path / "season.db", tmp_path / "control.db"
    create_season({"houseguest_count": 12, "seed": 21}, db_path=db_path)
    play(db_path, 7)
    copy_save(db_path, control)
    play(control, 2)
    restore_snapshot(1, 4, db_path=db_path)
    script = (
        "import sys; from pathlib import Path; from backend.tests.season_helpers import play; "
        "play(Path(sys.argv[1]), 5)"
    )
    subprocess.run([sys.executable, "-c", script, str(db_path)], cwd=REPO_ROOT, check=True, timeout=60)
    assert dump_state(db_path) == dump_state(control)


def test_rewind_leaves_other_seasons_alone(tmp_path: Path) -> None:
    db_path = tmp_path / "universe.db"
    create_season({"houseguest_count": 12, "seed": 1}, db_path=db_path)
    create_season({"houseguest_count": 12, "seed": 2}, db_path=db_path)
    for season_id in (1, 2, 1, 2, 1):
        play(db_path, 1, season_id)

    def second_season() -> list[list[tuple[object, ...]]]:
        return [
            [tuple(row) for row in rows(db_path, query)]
            for query in (
                "SELECT * FROM events WHERE season_id = 2 ORDER BY id;",
                "SELECT * FROM weeks WHERE season_id = 2;",
                "SELECT * FROM relationships WHERE season_id = 2 ORDER BY id;",
                "SELECT * FROM modifiers WHERE houseguest_id IN (SELECT id FROM houseguests WHERE season_id = 2);",
                "SELECT * FROM alliances WHERE season_id = 2;",
            )
        ]

    before = second_season()
    restore_snapshot(1, 1, db_path=db_path)
    assert second_season() == before


def test_rewind_undoes_later_producer_changes(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 5}, db_path=db_path)
    play(db_path, 2)
    before = dump_state(db_path)
    with closing(get_connection(db_path)) as connection:
        connection.execute("UPDATE seasons SET config_json = json_set(config_json, '$.forced_nominations.x', 1);")
        connection.execute("UPDATE attributes SET base_value = 99, current_value = 99 WHERE stat_name = 'strength';")
        connection.execute(
            "INSERT INTO events (season_id, day_number, event_type, description) VALUES (1, 1, 'producer_edit', 'x');"
        )
        connection.commit()
    restore_snapshot(1, 2, db_path=db_path)
    assert dump_state(db_path) == before


def test_finished_season_cannot_be_rewound(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 3}, db_path=db_path)
    play_out(db_path)
    before = dump_state(db_path)
    with pytest.raises(CompletedSeasonRewindError, match="finished"):
        restore_snapshot(1, 5, db_path=db_path)
    assert dump_state(db_path) == before


def test_old_restore_points_are_refused_and_replaced_as_play_continues(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_legacy_season(db_path, cast=12, seed=3)
    play(db_path, 4)
    with closing(get_connection(db_path)) as connection:
        connection.execute("UPDATE snapshots SET snapshot_blob = '{}', format_version = 1, last_event_id = NULL;")
        connection.commit()
    before = dump_state(db_path)

    with pytest.raises(IncompatibleSnapshotError, match="older version"):
        restore_snapshot(1, 4, db_path=db_path)
    assert dump_state(db_path) == before

    play(db_path, 1)  # Playing on first makes the present week restorable.
    restore_snapshot(1, 4, db_path=db_path)
    assert dump_state(db_path) == before
    with pytest.raises(IncompatibleSnapshotError):
        restore_snapshot(1, 3, db_path=db_path)


def test_missing_restore_point_says_so(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 3}, db_path=db_path)
    with pytest.raises(ValueError, match="week 9 not found"):
        restore_snapshot(1, 9, db_path=db_path)


def test_failed_snapshot_undoes_the_whole_week(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 11}, db_path=db_path)
    play(db_path, 1)
    before = dump_state(db_path)
    season = load_season(db_path)

    def fail(*_: object) -> int:
        raise OSError("disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(season_manager, "write_snapshot", fail)
        with pytest.raises(OSError):
            advance_season(season, db_path=db_path)
    assert dump_state(db_path) == before
    assert season.current_week == 1

    advance_season(season, db_path=db_path)  # The same object can simply try again.
    assert season.current_week == 2
