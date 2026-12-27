"""Section 20 full-season integration tests."""

from __future__ import annotations

import json
from pathlib import Path
import random
import time

import pytest

from backend.app.database import get_connection
from backend.app.engine.modifiers import Modifier, tick_modifiers
from backend.app.engine.season_manager import create_season, run_full_season
from backend.app.models.attributes import AttributeName


def _run_full_season(
    *,
    db_path: Path,
    count: int,
    seed: int,
) -> tuple[int, dict[str, object], float]:
    """Create and run a full season, returning season id, finale result, elapsed seconds."""
    season = create_season(
        {
            "name": f"Integration {count}",
            "houseguest_count": count,
            "jury_start": max(7, count - 5),
            "finale_threshold": 2,
        },
        db_path=db_path,
        rng=random.Random(seed),
    )
    start = time.perf_counter()
    finale_result = run_full_season(season, db_path=db_path, rng=random.Random(seed + 1))
    elapsed = time.perf_counter() - start
    return season.id, finale_result, elapsed


def _probability_distribution_from_json(payload: str) -> list[tuple[int, float]]:
    """Decode competition/jury probability payload JSON."""
    decoded = json.loads(payload)
    return [(int(item["houseguest_id"]), float(item["probability"])) for item in decoded]


def test_full_season_14_houseguests(tmp_path: Path) -> None:
    """A full 14-houseguest season should complete with valid placements and weeks."""
    db_path = tmp_path / "season_14.db"
    season_id, finale_result, elapsed = _run_full_season(db_path=db_path, count=14, seed=1200)
    assert elapsed < 30.0

    connection = get_connection(db_path=db_path)
    try:
        winner_count = connection.execute(
            "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND finish_position = 1;",
            (season_id,),
        ).fetchone()["c"]
        runner_up_count = connection.execute(
            "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND finish_position = 2;",
            (season_id,),
        ).fetchone()["c"]
        week_rows = connection.execute(
            "SELECT * FROM weeks WHERE season_id = ? ORDER BY week_number ASC;",
            (season_id,),
        ).fetchall()
        non_finalist_rows = connection.execute(
            """
            SELECT eviction_week, finish_position
            FROM houseguests
            WHERE season_id = ?
              AND id NOT IN (?, ?);
            """,
            (season_id, int(finale_result["winner_id"]), int(finale_result["runner_up_id"])),
        ).fetchall()
    finally:
        connection.close()

    assert winner_count == 1
    assert runner_up_count == 1
    assert len(week_rows) == 12
    assert all(week_row["hoh_id"] is not None for week_row in week_rows)
    assert all(week_row["nominee_1_id"] is not None for week_row in week_rows)
    assert all(week_row["nominee_2_id"] is not None for week_row in week_rows)
    # The final three play no veto (SCOPE-02).
    assert all(week_row["veto_winner_id"] is not None for week_row in week_rows[:-1])
    assert week_rows[-1]["veto_winner_id"] is None
    assert all(week_row["evicted_id"] is not None for week_row in week_rows)
    assert all(row["eviction_week"] is not None for row in non_finalist_rows)
    assert all(row["finish_position"] is not None for row in non_finalist_rows)


def test_probability_distribution_integrity(tmp_path: Path) -> None:
    """All competition distributions should sum to 1.0 and honor 0.03 floor."""
    db_path = tmp_path / "season_probs.db"
    season_id, _, _ = _run_full_season(db_path=db_path, count=12, seed=1300)

    connection = get_connection(db_path=db_path)
    try:
        competition_rows = connection.execute(
            """
            SELECT c.id, c.probability_distribution_json
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?;
            """,
            (season_id,),
        ).fetchall()
        entry_rows = connection.execute(
            """
            SELECT ce.competition_id, ce.probability
            FROM competition_entries ce
            INNER JOIN competitions c ON c.id = ce.competition_id
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?;
            """,
            (season_id,),
        ).fetchall()
    finally:
        connection.close()

    probs_by_comp: dict[int, list[float]] = {}
    for row in entry_rows:
        probs_by_comp.setdefault(int(row["competition_id"]), []).append(float(row["probability"]))

    for row in competition_rows:
        distribution = _probability_distribution_from_json(str(row["probability_distribution_json"]))
        assert sum(probability for _, probability in distribution) == pytest.approx(1.0, abs=1e-9)
        assert all(probability >= 0.03 for _, probability in distribution)
        if int(row["id"]) in probs_by_comp:
            assert sum(probs_by_comp[int(row["id"])]) == pytest.approx(1.0, abs=1e-9)


def test_relationship_evolution_and_alliance_lifecycle(tmp_path: Path) -> None:
    """Full season should evolve relationships and produce alliance activity."""
    db_path = tmp_path / "season_relationships.db"
    season = create_season({"name": "Rel Evo", "houseguest_count": 12}, db_path=db_path, rng=random.Random(1300))

    connection = get_connection(db_path=db_path)
    try:
        # Exercise formation and dissolution without depending on a lucky cast.
        # Only the starting trust is arranged. The engine still has to form,
        # persist and end an alliance through ordinary season play.
        first, second = (guest.id for guest in season.houseguests[:2])
        connection.executemany(
            "UPDATE relationships SET trust = 60 WHERE houseguest_a_id = ? AND houseguest_b_id = ?",
            [(first, second), (second, first)],
        )
        connection.commit()
        initial_relationships = connection.execute(
            """
            SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust
            FROM relationships
            WHERE season_id = ?;
            """,
            (season.id,),
        ).fetchall()
    finally:
        connection.close()
    initial_map = {
        (int(row["houseguest_a_id"]), int(row["houseguest_b_id"])): (
            float(row["personal_affinity"]),
            float(row["strategic_assessment"]),
            float(row["trust"]),
        )
        for row in initial_relationships
    }

    run_full_season(season, db_path=db_path, rng=random.Random(1303))
    connection = get_connection(db_path=db_path)
    try:
        final_relationships = connection.execute(
            """
            SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust
            FROM relationships
            WHERE season_id = ?;
            """,
            (season.id,),
        ).fetchall()
        alliance_formed_count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM events
            WHERE season_id = ? AND event_type = 'alliance_formed';
            """,
            (season.id,),
        ).fetchone()["c"]
        alliance_dissolved_count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM events
            WHERE season_id = ? AND event_type = 'alliance_dissolved';
            """,
            (season.id,),
        ).fetchone()["c"]
    finally:
        connection.close()

    changed_pairs = 0
    has_negative_trust = False
    for row in final_relationships:
        pair = (int(row["houseguest_a_id"]), int(row["houseguest_b_id"]))
        new_values = (
            float(row["personal_affinity"]),
            float(row["strategic_assessment"]),
            float(row["trust"]),
        )
        if pair in initial_map and new_values != initial_map[pair]:
            changed_pairs += 1
        if new_values[2] < 0:
            has_negative_trust = True

    assert changed_pairs > 0
    assert has_negative_trust is True
    assert alliance_formed_count >= 1
    assert alliance_dissolved_count >= 1


def test_modifier_lifecycle_integration(tmp_path: Path) -> None:
    """Season should create modifiers, decay them, and allow cleanup."""
    db_path = tmp_path / "season_modifiers.db"
    season_id, _, _ = _run_full_season(db_path=db_path, count=12, seed=1300)

    connection = get_connection(db_path=db_path)
    try:
        modifier_rows = connection.execute(
            """
            SELECT id, houseguest_id, source_event_id, stat_name, magnitude, duration_days, days_remaining, decay_per_day
            FROM modifiers
            ORDER BY id ASC;
            """
        ).fetchall()
        assert len(modifier_rows) >= 1
        initial_days_by_id = {int(row["id"]): int(row["days_remaining"]) for row in modifier_rows}

        active_modifiers = [
            Modifier(
                id=int(row["id"]),
                houseguest_id=int(row["houseguest_id"]),
                source_event_id=int(row["source_event_id"]) if row["source_event_id"] is not None else None,
                stat_name=AttributeName(str(row["stat_name"])),
                magnitude=float(row["magnitude"]),
                duration_days=int(row["duration_days"]),
                days_remaining=int(row["days_remaining"]),
                decay_per_day=float(row["decay_per_day"]),
            )
            for row in modifier_rows
        ]
        active_modifiers = tick_modifiers(active_modifiers, connection=connection)
        current_rows = connection.execute(
            "SELECT id, days_remaining FROM modifiers ORDER BY id ASC;"
        ).fetchall()
        assert any(
            int(row["days_remaining"]) < initial_days_by_id[int(row["id"])]
            for row in current_rows
            if int(row["id"]) in initial_days_by_id
        ) or len(current_rows) < len(initial_days_by_id)

        for _ in range(10):
            if not active_modifiers:
                break
            active_modifiers = tick_modifiers(active_modifiers, connection=connection)

        remaining_active = connection.execute(
            "SELECT COUNT(*) AS c FROM modifiers WHERE days_remaining > 0;"
        ).fetchone()["c"]
    finally:
        connection.close()

    assert remaining_active == 0


def test_narrative_coverage_and_jury_vote_logging(tmp_path: Path) -> None:
    """Major weekly events should have narrative logs and finale should log jury votes."""
    db_path = tmp_path / "season_narrative.db"
    season_id, _, _ = _run_full_season(db_path=db_path, count=12, seed=1600)

    connection = get_connection(db_path=db_path)
    try:
        major_event_rows = connection.execute(
            """
            SELECT e.id, e.event_type
            FROM events e
            INNER JOIN weeks w ON w.id = e.week_id
            WHERE w.season_id = ?
              AND e.event_type IN ('competition', 'nomination', 'veto_ceremony', 'eviction');
            """,
            (season_id,),
        ).fetchall()
        narrative_event_ids = {
            int(row["event_id"])
            for row in connection.execute(
                """
                SELECT DISTINCT event_id
                FROM narrative_log
                WHERE event_id IS NOT NULL;
                """
            ).fetchall()
        }
        jury_rows = connection.execute(
            "SELECT probability_distribution_json FROM jury_votes WHERE season_id = ?;",
            (season_id,),
        ).fetchall()
    finally:
        connection.close()

    assert len(major_event_rows) > 0
    assert all(int(row["id"]) in narrative_event_ids for row in major_event_rows)
    assert len(jury_rows) > 0
    for row in jury_rows:
        distribution = _probability_distribution_from_json(str(row["probability_distribution_json"]))
        assert sum(probability for _, probability in distribution) == pytest.approx(1.0, abs=1e-9)


def test_configurable_size_seasons_complete_for_10_14_18(tmp_path: Path) -> None:
    """10, 14, and 18-houseguest seasons should all complete successfully."""
    winner_ids: list[int] = []
    for count, seed in ((10, 1700), (14, 1710), (18, 1720)):
        db_path = tmp_path / f"season_size_{count}.db"
        season_id, finale_result, _ = _run_full_season(db_path=db_path, count=count, seed=seed)
        winner_ids.append(int(finale_result["winner_id"]))

        connection = get_connection(db_path=db_path)
        try:
            status = connection.execute("SELECT status FROM seasons WHERE id = ?;", (season_id,)).fetchone()["status"]
            active_count = connection.execute(
                "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND status = 'active';",
                (season_id,),
            ).fetchone()["c"]
        finally:
            connection.close()

        assert status == "complete"
        assert active_count == 2

    assert len(winner_ids) == 3
