"""Section 34 persistent-universe validation tests."""

from __future__ import annotations

from pathlib import Path
import random

from backend.app.database import get_connection
from backend.app.engine.aging import age_all_houseguests, get_current_age, get_effective_attributes
from backend.app.engine.roster import get_available_pool
from backend.app.engine.season_manager import create_season, run_full_season
from backend.db.migrations import init_database


def _table_names(connection) -> set[str]:
    """Return all table names from sqlite_master."""
    return {
        str(row["name"])
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table';
            """
        ).fetchall()
    }


def test_section34_schema_and_migration_tables_exist(tmp_path: Path) -> None:
    """New persistent-universe tables and linkage column should exist after init."""
    db_path = tmp_path / "section34_schema.db"
    init_database(str(db_path))

    connection = get_connection(db_path=db_path)
    try:
        tables = _table_names(connection)
        houseguest_columns = {
            str(row["name"])
            for row in connection.execute("PRAGMA table_info('houseguests');").fetchall()
        }
    finally:
        connection.close()

    assert {"global_houseguests", "global_attributes", "season_appearances", "reputation_scores"}.issubset(tables)
    assert "global_houseguest_id" in houseguest_columns


def test_section34_completed_season_registers_global_roster_and_appearances(tmp_path: Path) -> None:
    """A completed season should populate global identities and season appearances."""
    db_path = tmp_path / "section34_complete.db"
    season = create_season(
        {"name": "Section 34 Complete", "houseguest_count": 10, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(3401),
    )
    run_full_season(season, db_path=db_path, rng=random.Random(3402))

    connection = get_connection(db_path=db_path)
    try:
        cast_count = int(
            connection.execute(
                "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ?;",
                (season.id,),
            ).fetchone()["c"]
        )
        linked_count = int(
            connection.execute(
                """
                SELECT COUNT(*) AS c
                FROM houseguests
                WHERE season_id = ? AND global_houseguest_id IS NOT NULL;
                """,
                (season.id,),
            ).fetchone()["c"]
        )
        global_count = int(
            connection.execute(
                """
                SELECT COUNT(*) AS c
                FROM global_houseguests
                WHERE original_season_id = ?;
                """,
                (season.id,),
            ).fetchone()["c"]
        )
        appearance_count = int(
            connection.execute(
                """
                SELECT COUNT(*) AS c
                FROM season_appearances
                WHERE season_id = ?;
                """,
                (season.id,),
            ).fetchone()["c"]
        )
        available_count = int(
            connection.execute(
                """
                SELECT COUNT(*) AS c
                FROM global_houseguests
                WHERE original_season_id = ? AND status = 'available';
                """,
                (season.id,),
            ).fetchone()["c"]
        )
    finally:
        connection.close()

    assert cast_count == 10
    assert linked_count == cast_count
    assert global_count == cast_count
    assert appearance_count == cast_count
    assert available_count == cast_count


def test_section34_available_pool_returns_only_living_non_active(tmp_path: Path) -> None:
    """Available pool should exclude deceased and active-in-season records."""
    db_path = tmp_path / "section34_pool.db"
    season = create_season(
        {"name": "Section 34 Pool", "houseguest_count": 8, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(3410),
    )
    run_full_season(season, db_path=db_path, rng=random.Random(3411))

    initial_pool = get_available_pool(db_path=db_path)
    initial_pool_ids = {int(item["id"]) for item in initial_pool}
    assert len(initial_pool_ids) == 8

    connection = get_connection(db_path=db_path)
    try:
        rows = connection.execute(
            """
            SELECT id
            FROM global_houseguests
            ORDER BY id ASC
            LIMIT 2;
            """
        ).fetchall()
        deceased_id = int(rows[0]["id"])
        active_id = int(rows[1]["id"])
        connection.execute(
            "UPDATE global_houseguests SET status = 'deceased', deceased_at_season = ?, deceased_at_age = ? WHERE id = ?;",
            (season.id + 1, 40, deceased_id),
        )
        connection.execute(
            "UPDATE global_houseguests SET status = 'active_in_season' WHERE id = ?;",
            (active_id,),
        )
        connection.commit()
    finally:
        connection.close()

    filtered_pool = get_available_pool(db_path=db_path)
    filtered_ids = {int(item["id"]) for item in filtered_pool}
    assert deceased_id not in filtered_ids
    assert active_id not in filtered_ids
    assert all(str(item["status"]) not in {"deceased", "active_in_season"} for item in filtered_pool)


def test_section34_age_progression_after_ten_completed_seasons(tmp_path: Path) -> None:
    """A houseguest from season 1 should be 10 years older by season 11 context."""
    db_path = tmp_path / "section34_age_progression.db"
    season = create_season(
        {"name": "Section 34 Age Progression", "houseguest_count": 6, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(3420),
    )
    run_full_season(season, db_path=db_path, rng=random.Random(3421))

    connection = get_connection(db_path=db_path)
    try:
        target_global_id = int(
            connection.execute(
                "SELECT global_houseguest_id FROM houseguests WHERE season_id = ? ORDER BY id ASC LIMIT 1;",
                (season.id,),
            ).fetchone()["global_houseguest_id"]
        )
        connection.execute(
            "UPDATE global_houseguests SET birth_age = 25, original_season_id = 1 WHERE id = ?;",
            (target_global_id,),
        )

        for idx in range(2, 11):
            connection.execute(
                """
                INSERT INTO seasons (name, status, houseguest_count, current_week, config_json)
                VALUES (?, 'complete', 6, 0, '{}');
                """,
                (f"Synthetic Season {idx}",),
            )
        connection.commit()

        age_all_houseguests(connection=connection, current_season_number=11)
        target_row = connection.execute(
            """
            SELECT id, birth_age, original_season_id
            FROM global_houseguests
            WHERE id = ?;
            """,
            (target_global_id,),
        ).fetchone()
    finally:
        connection.close()

    assert get_current_age(target_row, 11) == 35


def test_section34_45_year_old_has_physical_decline_and_game_awareness_not_lowered(tmp_path: Path) -> None:
    """45-year-old returnee should decline physically while game awareness stays at/above prime."""
    db_path = tmp_path / "section34_age_decline.db"
    season = create_season(
        {"name": "Section 34 Decline", "houseguest_count": 6, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(3430),
    )
    run_full_season(season, db_path=db_path, rng=random.Random(3431))

    connection = get_connection(db_path=db_path)
    try:
        target_global_id = int(
            connection.execute(
                "SELECT global_houseguest_id FROM houseguests WHERE season_id = ? ORDER BY id ASC LIMIT 1;",
                (season.id,),
            ).fetchone()["global_houseguest_id"]
        )
        connection.execute(
            "UPDATE global_houseguests SET birth_age = 25, original_season_id = 1 WHERE id = ?;",
            (target_global_id,),
        )
        connection.execute(
            """
            UPDATE global_attributes
            SET prime_value = 70, current_base = 70
            WHERE global_houseguest_id = ?;
            """,
            (target_global_id,),
        )
        connection.commit()

        age_all_houseguests(connection=connection, current_season_number=21)  # 25 + 20 years => age 45
        physical_rows = connection.execute(
            """
            SELECT stat_name, prime_value, current_base
            FROM global_attributes
            WHERE global_houseguest_id = ?
              AND stat_name IN ('strength', 'endurance', 'agility', 'stamina')
            ORDER BY stat_name ASC;
            """,
            (target_global_id,),
        ).fetchall()
        effective = get_effective_attributes(target_global_id, connection=connection, current_season_number=21)
    finally:
        connection.close()

    assert all(int(row["current_base"]) < int(row["prime_value"]) for row in physical_rows)
    assert int(effective["game_awareness"]) >= 70
