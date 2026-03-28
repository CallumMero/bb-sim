"""Section 44 tests for weekly personality drift and persistence."""

from __future__ import annotations

from pathlib import Path
import random

from backend.app.database import get_connection, transaction
from backend.app.engine.personality_drift import DRIFT_SEASON_CAP_PER_STAT, DRIFT_WEEKLY_CAP_PER_STAT
from backend.app.engine.roster import update_post_season
from backend.app.engine.season_manager import create_season, get_season_state, run_next_week
from backend.db.migrations import init_database


def test_personality_drift_table_exists_after_init(tmp_path: Path) -> None:
    """Migration/schema should provide personality_drift_log table."""
    db_path = tmp_path / "section44_schema.db"
    init_database(str(db_path))
    connection = get_connection(db_path=db_path)
    try:
        tables = {
            str(row["name"])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table';",
            ).fetchall()
        }
    finally:
        connection.close()

    assert "personality_drift_log" in tables


def test_weekly_drift_applies_with_cap_enforcement(tmp_path: Path) -> None:
    """One simulated week should emit drift rows bounded by weekly cap."""
    db_path = tmp_path / "section44_weekly.db"
    season = create_season(
        {"name": "Section 44 Weekly", "houseguest_count": 10},
        db_path=db_path,
        rng=random.Random(4401),
    )
    run_next_week(season, db_path=db_path, rng=random.Random(4402))

    connection = get_connection(db_path=db_path)
    try:
        rows = connection.execute(
            """
            SELECT delta_value
            FROM personality_drift_log
            WHERE season_id = ?;
            """,
            (season.id,),
        ).fetchall()
    finally:
        connection.close()

    assert len(rows) > 0
    assert all(abs(float(row["delta_value"])) <= DRIFT_WEEKLY_CAP_PER_STAT + 1e-6 for row in rows)


def test_season_drift_cap_is_never_exceeded(tmp_path: Path) -> None:
    """Cumulative per-stat drift for a season should remain within seasonal cap."""
    db_path = tmp_path / "section44_season_cap.db"
    season = create_season(
        {"name": "Section 44 Seasonal Cap", "houseguest_count": 12},
        db_path=db_path,
        rng=random.Random(4411),
    )

    # Run enough weeks to meaningfully accumulate drift while still keeping finalists in game.
    for index in range(1, 6):
        run_next_week(season, db_path=db_path, rng=random.Random(4411 + index))

    connection = get_connection(db_path=db_path)
    try:
        totals = connection.execute(
            """
            SELECT houseguest_id, stat_name, COALESCE(SUM(delta_value), 0) AS total_delta
            FROM personality_drift_log
            WHERE season_id = ?
            GROUP BY houseguest_id, stat_name;
            """,
            (season.id,),
        ).fetchall()
    finally:
        connection.close()

    assert len(totals) > 0
    assert all(abs(float(row["total_delta"])) <= DRIFT_SEASON_CAP_PER_STAT + 1e-6 for row in totals)


def test_drift_persists_into_global_attribute_baseline(tmp_path: Path) -> None:
    """Post-season roster sync should copy season base values into global current_base."""
    db_path = tmp_path / "section44_global_sync.db"
    season = create_season(
        {"name": "Section 44 Global Sync", "houseguest_count": 8},
        db_path=db_path,
        rng=random.Random(4421),
    )
    run_next_week(season, db_path=db_path, rng=random.Random(4422))

    with transaction(db_path=db_path) as connection:
        update_post_season(season.id, connection=connection)
        mismatch_count = int(
            connection.execute(
                """
                SELECT COUNT(*) AS c
                FROM houseguests h
                INNER JOIN attributes a ON a.houseguest_id = h.id
                INNER JOIN global_attributes ga
                    ON ga.global_houseguest_id = h.global_houseguest_id
                   AND ga.stat_name = a.stat_name
                WHERE h.season_id = ?
                  AND ga.current_base <> a.base_value;
                """,
                (season.id,),
            ).fetchone()["c"]
        )

    assert mismatch_count == 0


def test_houseguest_payload_exposes_drift_summary_fields(tmp_path: Path) -> None:
    """Season state payload should include drift summary indicators for each houseguest."""
    db_path = tmp_path / "section44_payload.db"
    season = create_season(
        {"name": "Section 44 Payload", "houseguest_count": 8},
        db_path=db_path,
        rng=random.Random(4431),
    )
    run_next_week(season, db_path=db_path, rng=random.Random(4432))
    state = get_season_state(season.id, db_path=db_path)

    first_houseguest = state["houseguests"][0]
    assert "drift_total_delta" in first_houseguest
    assert "drift_total_magnitude" in first_houseguest
    assert "drift_last_week_magnitude" in first_houseguest
    assert "drift_last_week" in first_houseguest
