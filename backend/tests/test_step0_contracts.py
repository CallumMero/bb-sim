"""Migrations 011-014, the pre-migration backup, and the shared contract seams."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from backend.app.database import get_connection, transaction
from backend.app.engine import season_manager, weekly_narration
from backend.app.engine.rules import RULES_VERSION, rules_for_config
from backend.app.engine.season_manager import advance_season, create_season, restore_snapshot
from backend.app.engine.snapshots import load_snapshot_tables
from backend.app.engine.story import build_story, is_story_beat
from backend.app.viewing.cursor import Cursor, get_cursor, hidden_season_ids, set_cursor
from backend.db import migrations
from backend.db.migrations import MigrationBackupError, init_database

SCHEMA_V10 = Path(__file__).parent / "fixtures" / "schema_v10.sql"


def _write_v10_database(path: Path) -> None:
    """Create a version 10 save holding two seasons, using the schema of that time."""
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(SCHEMA_V10.read_text(encoding="utf-8"))
        connection.executescript(
            """
            INSERT INTO schema_version (id, version) VALUES (1, 10);
            INSERT INTO seasons (id, name, status, houseguest_count, current_week, config_json) VALUES
                (1, 'First', 'active', 14, 2, '{"jury_start": 9}'),
                (2, 'Second', 'active', 12, 1, '{}'),
                (3, 'Untouched', 'active', 12, 0, '{}');
            INSERT INTO weeks (id, season_id, week_number, status) VALUES
                (1, 1, 1, 'complete'), (2, 2, 1, 'complete'), (3, 1, 2, 'complete');
            INSERT INTO events (id, season_id, week_id, day_number, event_type, description) VALUES
                (1, 1, NULL, 1, 'relationship_change', 'pre-season'),
                (2, 1, 1, 1, 'competition', 'hoh week 1'),
                (3, 1, NULL, 1, 'alliance_formed', 'week 1 alliance'),
                (4, 2, 2, 1, 'competition', 'season 2 hoh'),
                (5, 1, NULL, 3, 'betrayal', 'week 1 betrayal, after another season wrote'),
                (6, 1, 3, 1, 'competition', 'hoh week 2'),
                (7, 1, NULL, 1, 'alliance_dissolved', 'week 2 end'),
                (8, 2, NULL, 1, 'alliance_exposed', 'season 2 exposed'),
                (9, 1, NULL, 1, 'producer_attribute_edit', 'not a week event');
            INSERT INTO narrative_log (id, event_id, week_id, narrative_type, content, source)
                VALUES (1, 2, 1, 'commentary', 'an old line', 'template');
            INSERT INTO snapshots (season_id, week_number, snapshot_blob) VALUES (1, 1, '{}');
            """
        )


def _backups(path: Path) -> list[Path]:
    return sorted(path.parent.glob("*.pre-migration-*"))


def _logical_dump(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as connection:
        return list(connection.iterdump())


def test_v10_save_migrates_without_losing_data(tmp_path: Path) -> None:
    db_path = tmp_path / "bb_sim.db"
    _write_v10_database(db_path)
    init_database(str(db_path))

    with closing(get_connection(db_path)) as connection:
        latest = max(version for version, _ in migrations._load_migration_files())
        assert connection.execute("SELECT version FROM schema_version;").fetchone()[0] == latest >= 14
        weeks = {row["id"]: row["week_id"] for row in connection.execute("SELECT id, week_id FROM events;")}
        # Alliance and betrayal events join their own season's week; others are untouched.
        assert weeks == {1: None, 2: 1, 3: 1, 4: 2, 5: 1, 6: 3, 7: 3, 8: 2, 9: None}
        # Everything already saved stays visible; an unplayed season starts at 0.
        assert [get_cursor(connection, season_id).event_id for season_id in (1, 2, 3)] == [9, 8, 0]
        line = connection.execute("SELECT * FROM narrative_log;").fetchone()
        assert (line["content"], line["template_id"], line["template_category"]) == ("an old line", None, None)
        snapshot = connection.execute("SELECT * FROM snapshots;").fetchone()
        assert (snapshot["format_version"], snapshot["last_event_id"]) == (1, None)
        assert connection.execute("SELECT config_json FROM seasons WHERE id = 1;").fetchone()[0] == '{"jury_start": 9}'
        assert connection.execute("PRAGMA foreign_key_check;").fetchall() == []


def test_migrated_and_fresh_databases_have_the_same_columns(tmp_path: Path) -> None:
    old_path, fresh_path = tmp_path / "old.db", tmp_path / "fresh.db"
    _write_v10_database(old_path)

    def columns(path: Path) -> dict[str, set[str]]:
        init_database(str(path))
        with closing(get_connection(path)) as connection:
            tables = [
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%';"
                )
            ]
            return {
                table: {row["name"] for row in connection.execute(f"PRAGMA table_info('{table}');")}
                for table in tables
            }

    assert columns(old_path) == columns(fresh_path)


def test_pending_migration_first_saves_a_complete_copy(tmp_path: Path) -> None:
    db_path = tmp_path / "bb_sim.db"
    _write_v10_database(db_path)
    before = _logical_dump(db_path)

    init_database(str(db_path))

    (backup,) = _backups(db_path)
    assert backup.name.startswith("bb_sim.pre-migration-v10-") and backup.suffix == ".db"
    assert _logical_dump(backup) == before

    init_database(str(db_path))  # Nothing pending now.
    assert _backups(db_path) == [backup]


def test_backup_includes_changes_still_in_the_write_ahead_log(tmp_path: Path) -> None:
    db_path = tmp_path / "bb_sim.db"
    _write_v10_database(db_path)
    with closing(sqlite3.connect(db_path)) as writer:
        writer.execute("PRAGMA journal_mode = WAL;")
        writer.execute("UPDATE seasons SET name = 'Only in the log' WHERE id = 1;")
        writer.commit()
        backup = migrations._backup_before_migration(db_path, 10)
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("SELECT name FROM seasons WHERE id = 1;").fetchone()[0] == "Only in the log"


def test_backup_never_overwrites_an_earlier_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FrozenClock:
        @staticmethod
        def now(_tz: object) -> object:
            from datetime import datetime, timezone

            return datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    db_path = tmp_path / "bb_sim.db"
    _write_v10_database(db_path)
    monkeypatch.setattr(migrations, "datetime", FrozenClock)
    earlier = tmp_path / "bb_sim.pre-migration-v10-20260102T030405Z.db"
    earlier.write_bytes(b"keep me")

    created = migrations._backup_before_migration(db_path, 10)

    assert earlier.read_bytes() == b"keep me"
    assert created.name == "bb_sim.pre-migration-v10-20260102T030405Z-2.db"


def test_failed_backup_aborts_and_leaves_the_save_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "bb_sim.db"
    _write_v10_database(db_path)
    before = _logical_dump(db_path)
    real_connect = sqlite3.connect

    class FailingSource(sqlite3.Connection):
        def backup(self, *args: object, **kwargs: object) -> None:
            raise sqlite3.OperationalError("disk is full")

    monkeypatch.setattr(migrations.sqlite3, "connect", lambda path: real_connect(path, factory=FailingSource))
    with pytest.raises(MigrationBackupError, match="nothing was changed.*disk is full"):
        init_database(str(db_path))
    monkeypatch.undo()

    assert _logical_dump(db_path) == before
    assert _backups(db_path) == []  # No half-written copy left behind.


@pytest.mark.parametrize("existing_empty_file", [False, True])
def test_new_and_empty_databases_need_no_backup(tmp_path: Path, existing_empty_file: bool) -> None:
    db_path = tmp_path / "bb_sim.db"
    if existing_empty_file:
        db_path.touch()
    init_database(str(db_path))
    assert _backups(db_path) == []


def test_rules_follow_the_version_a_season_started_with() -> None:
    legacy = rules_for_config({})
    assert (legacy.version, legacy.jury_start, legacy.final_three_single_hoh) == (1, 9, False)
    classic = rules_for_config({"rules_version": RULES_VERSION})
    assert (classic.version, classic.jury_start, classic.final_three_single_hoh) == (2, 8, True)
    assert rules_for_config({"jury_start": 7}).jury_start == 7
    with pytest.raises(ValueError, match="rules version 99"):
        rules_for_config({"rules_version": 99})


def test_advance_season_reaches_the_finale_and_fills_the_seams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One season exercises stages, rebuild calls, narrator calls, snapshots, cursor and story."""
    calls: list[str] = []
    monkeypatch.setattr(
        season_manager, "rebuild_season_template_state", lambda season_id, *, connection: calls.append("rebuild")
    )
    real_dramatic = weekly_narration.WeekNarrator.dramatic

    def spy(self: weekly_narration.WeekNarrator, *, week_end: bool = False) -> None:
        calls.append("week_end" if week_end else "dramatic")
        real_dramatic(self, week_end=week_end)

    monkeypatch.setattr(weekly_narration.WeekNarrator, "dramatic", spy)

    db_path = tmp_path / "season.db"
    season = create_season({"houseguest_count": 5, "seed": 3}, db_path=db_path)
    results = [advance_season(season, db_path=db_path) for _ in range(4)]

    assert [(result.stage, result.week_number) for result in results] == [
        ("week", 1), ("week", 2), ("week", 3), ("finale", 3)
    ]
    assert results[-1].finale is not None and results[-1].finale["winner_id"]
    with pytest.raises(ValueError, match="already complete"):
        advance_season(season, db_path=db_path)
    assert calls.count("rebuild") == 4
    assert calls.count("week_end") == 3
    # At least: pre-nomination day, mid-week day, campaign day, eviction.
    assert calls.count("dramatic") >= 3 * 4

    with transaction(db_path=db_path) as connection:
        last_id = connection.execute("SELECT MAX(id) FROM events;").fetchone()[0]
        assert get_cursor(connection, season.id) == Cursor(0, 0)
        assert hidden_season_ids(connection) == {season.id}
        assert set_cursor(connection, season.id, last_id) == Cursor(last_id, 1)
        assert hidden_season_ids(connection) == set()

        whole = build_story(connection, season.id, through_event_id=None)
        assert whole[-1]["kind"] == "finale"
        assert {beat["kind"] for beat in whole}.isdisjoint({"relationship_change", "alliance_exposed"})
        cut = whole[2]["event_id"]
        assert build_story(connection, season.id, through_event_id=cut) == whole[:3]
        assert {b["week_number"] for b in build_story(connection, season.id, through_event_id=None, week_number=2)} == {2}


def test_unnarrated_social_events_are_not_beats() -> None:
    assert is_story_beat("bonding", True) and not is_story_beat("bonding", False)
    assert is_story_beat("jury_vote", False)
    assert not is_story_beat("relationship_change", True)


def test_snapshots_carry_raw_tables_and_rewind_moves_the_cursor(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season = create_season({"houseguest_count": 8, "seed": 5}, db_path=db_path)
    with closing(get_connection(db_path)) as connection:
        start = load_snapshot_tables(connection, season.id, 0)
        assert start is not None and start["last_event_id"] == 0
        assert len(start["tables"]["houseguests"]) == 8
        assert load_snapshot_tables(connection, season.id, 1) is None

    advance_season(season, db_path=db_path)
    with closing(get_connection(db_path)) as connection:
        first = load_snapshot_tables(connection, season.id, 1)
        assert first is not None
        assert set(first["tables"]) == {
            "seasons", "houseguests", "attributes", "relationships", "alliances",
            "alliance_members", "modifiers", "jury_respect", "jury_bitterness",
        }
        for table, rows in first["tables"].items():
            live = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY id;")]
            assert json.loads(json.dumps(live)) == rows, table
        boundary = connection.execute("SELECT MAX(id) FROM events;").fetchone()[0]
        assert first["last_event_id"] == boundary

    advance_season(season, db_path=db_path)
    restore_snapshot(season.id, 1, db_path=db_path)
    with closing(get_connection(db_path)) as connection:
        cursor = get_cursor(connection, season.id)
        assert cursor.event_id == connection.execute("SELECT MAX(id) FROM events;").fetchone()[0]
        assert cursor.revision == 1
