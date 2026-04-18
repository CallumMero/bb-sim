"""Tests for Section 18 season manager lifecycle orchestration."""

from __future__ import annotations

from pathlib import Path
import random

from backend.app.database import get_connection
from backend.app.engine.season_manager import (
    create_season,
    create_snapshot,
    run_finale,
    run_full_season,
    run_next_week,
)


def test_create_season_initializes_expected_counts(tmp_path: Path) -> None:
    """create_season should initialize cast, relationships, similarity rows, and attributes."""
    db_path = tmp_path / "season_manager_create.db"
    season = create_season(
        {
            "name": "Section 18 Create",
            "houseguest_count": 14,
            "jury_start": 9,
            "double_eviction_weeks": [],
            "animation_enabled": True,
            "llm_enabled": False,
        },
        db_path=db_path,
        rng=random.Random(11),
    )
    connection = get_connection(db_path=db_path)
    try:
        houseguest_count = connection.execute(
            "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ?;",
            (season.id,),
        ).fetchone()["c"]
        relationship_count = connection.execute(
            "SELECT COUNT(*) AS c FROM relationships WHERE season_id = ?;",
            (season.id,),
        ).fetchone()["c"]
        similarity_count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM similarity_bonuses sb
            INNER JOIN houseguests hga ON hga.id = sb.houseguest_a_id
            INNER JOIN houseguests hgb ON hgb.id = sb.houseguest_b_id
            WHERE hga.season_id = ? AND hgb.season_id = ?;
            """,
            (season.id, season.id),
        ).fetchone()["c"]
        attribute_count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM attributes a
            INNER JOIN houseguests h ON h.id = a.houseguest_id
            WHERE h.season_id = ?;
            """,
            (season.id,),
        ).fetchone()["c"]
    finally:
        connection.close()

    assert houseguest_count == 14
    assert relationship_count == 182
    assert similarity_count == 91
    assert attribute_count == 14 * 18


def test_run_next_week_advances_week_and_creates_completed_week_row(tmp_path: Path) -> None:
    """run_next_week should increment current_week and persist a completed week."""
    db_path = tmp_path / "season_manager_next_week.db"
    season = create_season({"name": "Section 18 Next Week", "houseguest_count": 10}, db_path=db_path, rng=random.Random(21))
    completed_week = run_next_week(season, db_path=db_path, rng=random.Random(22))

    connection = get_connection(db_path=db_path)
    try:
        season_row = connection.execute("SELECT current_week FROM seasons WHERE id = ?;", (season.id,)).fetchone()
        week_row = connection.execute("SELECT * FROM weeks WHERE id = ?;", (completed_week.id,)).fetchone()
    finally:
        connection.close()

    assert season.current_week == 1
    assert season_row["current_week"] == 1
    assert week_row["status"] == "complete"
    assert week_row["hoh_id"] is not None
    assert week_row["nominee_1_id"] is not None
    assert week_row["nominee_2_id"] is not None
    assert week_row["veto_winner_id"] is not None
    assert week_row["evicted_id"] is not None


def test_run_full_season_and_finale_produce_winner_positions_and_jury_votes(tmp_path: Path) -> None:
    """run_full_season should reach finale and assign winner/runner-up positions."""
    db_path = tmp_path / "season_manager_full.db"
    season = create_season(
        {"name": "Section 18 Full", "houseguest_count": 10, "jury_start": 7, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(31),
    )
    finale_result = run_full_season(season, db_path=db_path, rng=random.Random(32))
    assert finale_result["winner_id"] is not None

    connection = get_connection(db_path=db_path)
    try:
        winner_row = connection.execute(
            "SELECT finish_position FROM houseguests WHERE id = ?;",
            (finale_result["winner_id"],),
        ).fetchone()
        runner_row = connection.execute(
            "SELECT finish_position FROM houseguests WHERE id = ?;",
            (finale_result["runner_up_id"],),
        ).fetchone()
        evicted_rows = connection.execute(
            """
            SELECT eviction_week, finish_position
            FROM houseguests
            WHERE season_id = ?
              AND id NOT IN (?, ?);
            """,
            (season.id, finale_result["winner_id"], finale_result["runner_up_id"]),
        ).fetchall()
        jury_vote_count = connection.execute(
            "SELECT COUNT(*) AS c FROM jury_votes WHERE season_id = ?;",
            (season.id,),
        ).fetchone()["c"]
    finally:
        connection.close()

    assert winner_row["finish_position"] == 1
    assert runner_row["finish_position"] == 2
    assert all(row["finish_position"] is not None for row in evicted_rows)
    assert all(row["eviction_week"] is not None for row in evicted_rows)
    assert jury_vote_count >= 1


def test_create_snapshot_writes_retrievable_blob(tmp_path: Path) -> None:
    """create_snapshot should persist snapshot data for the requested week."""
    db_path = tmp_path / "season_manager_snapshot.db"
    season = create_season({"name": "Section 18 Snapshot", "houseguest_count": 8}, db_path=db_path, rng=random.Random(41))
    run_next_week(season, db_path=db_path, rng=random.Random(42))
    create_snapshot(season.id, 1, db_path=db_path)

    connection = get_connection(db_path=db_path)
    try:
        snapshot_row = connection.execute(
            "SELECT snapshot_blob FROM snapshots WHERE season_id = ? AND week_number = 1;",
            (season.id,),
        ).fetchone()
    finally:
        connection.close()

    assert snapshot_row is not None
    assert snapshot_row["snapshot_blob"] is not None
    assert len(snapshot_row["snapshot_blob"]) > 20


def test_create_season_applies_custom_rookie_names(tmp_path: Path) -> None:
    """create_season should apply provided rookie name overrides in creation order."""
    db_path = tmp_path / "season_manager_custom_names.db"
    custom_names = [
        "Avery Stone",
        "Blake Rivera",
        "Casey Knight",
        "Devon Frost",
        "Emerson Vale",
        "Finley Hart",
        "Gray Monroe",
        "Harper Quinn",
        "Indigo Lane",
        "Jordan Wren",
        "Kai Mercer",
        "Logan Pierce",
    ]
    season = create_season(
        {
            "name": "Section 18 Custom Names",
            "houseguest_count": 12,
            "custom_rookie_names": custom_names,
        },
        db_path=db_path,
        rng=random.Random(141),
    )

    created_names = [houseguest.name for houseguest in season.houseguests]
    assert created_names == custom_names


def test_run_finale_direct_call_produces_winner(tmp_path: Path) -> None:
    """run_finale should work independently after reaching final threshold."""
    db_path = tmp_path / "season_manager_finale.db"
    season = create_season(
        {"name": "Section 18 Finale", "houseguest_count": 8, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(51),
    )
    # Advance until two finalists remain, then call run_finale directly.
    while True:
        connection = get_connection(db_path=db_path)
        try:
            active_count = connection.execute(
                "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND status = 'active';",
                (season.id,),
            ).fetchone()["c"]
        finally:
            connection.close()
        if active_count <= 2:
            break
        run_next_week(season, db_path=db_path, rng=random.Random(52 + active_count))

    finale = run_finale(season, db_path=db_path, rng=random.Random(99))
    assert finale["winner_id"] is not None
