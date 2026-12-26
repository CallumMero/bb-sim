"""Each migration applies completely, with its version stamp, or not at all."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from backend.db import migrations
from backend.db.migrations import init_database

SCHEMA_V10 = Path(__file__).parent / "fixtures" / "schema_v10.sql"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _write_save(path: Path, *, version: int) -> None:
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(SCHEMA_V10.read_text(encoding="utf-8"))
        connection.executescript(
            f"""
            INSERT INTO schema_version (id, version) VALUES (1, {version});
            INSERT INTO seasons (id, name, status, houseguest_count) VALUES (1, 'Saved', 'active', 12);
            INSERT INTO weeks (id, season_id, week_number) VALUES (1, 1, 1);
            INSERT INTO houseguests (id, season_id, name, age, hometown, occupation, archetype, status)
                VALUES (1, 1, 'Ann', 30, 'x', 'y', 'FLOATER', 'active');
            INSERT INTO competitions (id, week_id, comp_type, category, winner_id, probability_distribution_json,
                roll_value) VALUES (1, 1, 'hoh', 'mental', 1, '[]', 0.5);
            INSERT INTO competition_entries (id, competition_id, houseguest_id, raw_score, probability)
                VALUES (1, 1, 1, 10, 1.0);
            """
        )


def _value(path: Path, query: str) -> object:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(query).fetchone()[0]


def _columns(path: Path, table: str) -> set[str]:
    with closing(sqlite3.connect(path)) as connection:
        return {str(row[1]) for row in connection.execute(f"PRAGMA table_info('{table}');")}


_KILL_AFTER_DROP = """
import os, sqlite3, sys
sys.path.insert(0, sys.argv[2])
from backend.db import migrations

class Dying(sqlite3.Connection):
    def execute(self, sql, *args):
        result = super().execute(sql, *args)
        if sql.lstrip().upper().startswith("DROP TABLE COMPETITIONS"):
            os._exit(42)
        return result

real = sqlite3.connect
sqlite3.connect = lambda *a, **k: real(*a, factory=Dying, **k)
migrations.init_database(sys.argv[1])
"""


def test_process_killed_between_statements_loses_nothing(tmp_path: Path) -> None:
    """The worst moment: the old competitions table is dropped, its copy not yet renamed."""
    db_path = tmp_path / "save.db"
    _write_save(db_path, version=7)

    killed = subprocess.run([sys.executable, "-c", _KILL_AFTER_DROP, str(db_path), str(REPO_ROOT)], timeout=60)

    assert killed.returncode == 42
    assert _value(db_path, "SELECT version FROM schema_version;") == 7
    assert _value(db_path, "SELECT COUNT(*) FROM competitions;") == 1

    init_database(str(db_path))
    assert _value(db_path, "SELECT version FROM schema_version;") >= 14
    assert _value(db_path, "SELECT category FROM competitions;") == "mental"
    # Rebuilding a parent table must not cascade into its children.
    assert _value(db_path, "SELECT COUNT(*) FROM competition_entries;") == 1


@pytest.fixture
def custom_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run against a copy of the real migrations plus one test script."""
    directory = tmp_path / "migrations"
    shutil.copytree(migrations.MIGRATIONS_DIR, directory)
    monkeypatch.setattr(migrations, "MIGRATIONS_DIR", directory)
    return directory / "900_test.sql"


def test_error_part_way_rolls_back_script_and_version(tmp_path: Path, custom_migration: Path) -> None:
    db_path = tmp_path / "save.db"
    _write_save(db_path, version=10)
    custom_migration.write_text(
        "ALTER TABLE seasons ADD COLUMN extra TEXT NULL;\n"
        "UPDATE seasons SET name = 'changed';\n"
        "INSERT INTO seasons (id) VALUES (2);",
        encoding="utf-8",
    )
    with pytest.raises(sqlite3.IntegrityError):
        init_database(str(db_path))

    assert _value(db_path, "SELECT version FROM schema_version;") == 14
    assert "extra" not in _columns(db_path, "seasons")
    assert _value(db_path, "SELECT name FROM seasons;") == "Saved"


def test_half_applied_migration_from_an_older_release_is_completed(tmp_path: Path, custom_migration: Path) -> None:
    db_path = tmp_path / "save.db"
    _write_save(db_path, version=10)
    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("ALTER TABLE seasons ADD COLUMN first TEXT NULL;")
    custom_migration.write_text(
        "ALTER TABLE seasons ADD COLUMN first TEXT NULL;\n"
        "ALTER TABLE seasons ADD COLUMN second TEXT NULL;\n"
        "UPDATE seasons SET second = 'filled; safely'; -- trailing note",
        encoding="utf-8",
    )
    init_database(str(db_path))
    assert _value(db_path, "SELECT second FROM seasons;") == "filled; safely"
    assert _value(db_path, "SELECT version FROM schema_version;") == 900


def test_migration_that_breaks_references_is_refused(tmp_path: Path, custom_migration: Path) -> None:
    db_path = tmp_path / "save.db"
    _write_save(db_path, version=10)
    custom_migration.write_text("DELETE FROM seasons;", encoding="utf-8")
    with pytest.raises(sqlite3.IntegrityError, match="900_test.sql"):
        init_database(str(db_path))
    assert _value(db_path, "SELECT COUNT(*) FROM seasons;") == 1
