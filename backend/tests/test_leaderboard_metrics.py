"""Leaderboard metric tracking tests (HoH wins, PoV wins, days inside)."""

from __future__ import annotations

from pathlib import Path
import random

from backend.app.database import get_connection
from backend.app.engine.season_manager import create_season, run_full_season
from backend.db.migrations import init_database


def _complete_small_season(db_path: Path, *, seed: int = 4901) -> int:
    """Run one small season to completion and return its id."""
    season = create_season(
        {"name": "Leaderboard Metrics", "houseguest_count": 8, "finale_threshold": 2},
        db_path=db_path,
        rng=random.Random(seed),
    )
    run_full_season(season, db_path=db_path, rng=random.Random(seed + 1))
    return season.id


def test_schema_has_leaderboard_metric_columns(tmp_path: Path) -> None:
    """Fresh databases should include the new metric columns."""
    db_path = tmp_path / "metrics_schema.db"
    init_database(str(db_path))
    connection = get_connection(db_path=db_path)
    try:
        appearance_columns = {
            str(row["name"]) for row in connection.execute("PRAGMA table_info('season_appearances');").fetchall()
        }
        global_columns = {
            str(row["name"]) for row in connection.execute("PRAGMA table_info('global_houseguests');").fetchall()
        }
    finally:
        connection.close()

    assert {"hoh_wins", "veto_wins", "days_inside"}.issubset(appearance_columns)
    assert {
        "total_hoh_wins",
        "total_veto_wins",
        "best_season_hoh_wins",
        "best_season_veto_wins",
        "total_days_inside",
        "total_wins",
    }.issubset(global_columns)


def test_appearance_metrics_match_recorded_competitions(tmp_path: Path) -> None:
    """Per-appearance HoH/veto wins must match the competitions table."""
    db_path = tmp_path / "metrics_appearance.db"
    season_id = _complete_small_season(db_path)

    connection = get_connection(db_path=db_path)
    try:
        appearance_rows = connection.execute(
            """
            SELECT sa.*, h.id AS season_houseguest_id, h.eviction_week
            FROM season_appearances sa
            INNER JOIN houseguests h
                ON h.global_houseguest_id = sa.global_houseguest_id
               AND h.season_id = sa.season_id
            WHERE sa.season_id = ?;
            """,
            (season_id,),
        ).fetchall()
        assert appearance_rows, "season_appearances should be populated after a completed season"

        total_weeks = int(
            connection.execute(
                "SELECT COALESCE(MAX(week_number), 0) AS m FROM weeks WHERE season_id = ?;",
                (season_id,),
            ).fetchone()["m"]
        )
        assert total_weeks > 0

        hoh_winner_total = 0
        for row in appearance_rows:
            expected_hoh = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM competitions c
                    INNER JOIN weeks w ON w.id = c.week_id
                    WHERE w.season_id = ? AND c.comp_type = 'hoh' AND c.winner_id = ?;
                    """,
                    (season_id, int(row["season_houseguest_id"])),
                ).fetchone()["c"]
            )
            expected_veto = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM competitions c
                    INNER JOIN weeks w ON w.id = c.week_id
                    WHERE w.season_id = ? AND c.comp_type = 'veto' AND c.winner_id = ?;
                    """,
                    (season_id, int(row["season_houseguest_id"])),
                ).fetchone()["c"]
            )
            assert int(row["hoh_wins"]) == expected_hoh
            assert int(row["veto_wins"]) == expected_veto
            hoh_winner_total += expected_hoh

            weeks_present = (
                int(row["eviction_week"]) if row["eviction_week"] is not None else total_weeks
            )
            assert int(row["days_inside"]) == weeks_present * 7

        # Every played week crowns exactly one HoH.
        assert hoh_winner_total > 0
    finally:
        connection.close()


def test_global_career_totals_aggregate_appearances(tmp_path: Path) -> None:
    """Global roster career totals must equal the sum/max of appearances."""
    db_path = tmp_path / "metrics_global.db"
    _complete_small_season(db_path)

    connection = get_connection(db_path=db_path)
    try:
        rows = connection.execute(
            """
            SELECT g.id,
                   g.total_hoh_wins,
                   g.total_veto_wins,
                   g.best_season_hoh_wins,
                   g.best_season_veto_wins,
                   g.total_days_inside,
                   g.total_wins,
                   COALESCE((SELECT SUM(sa.hoh_wins) FROM season_appearances sa
                             WHERE sa.global_houseguest_id = g.id), 0) AS sum_hoh,
                   COALESCE((SELECT SUM(sa.veto_wins) FROM season_appearances sa
                             WHERE sa.global_houseguest_id = g.id), 0) AS sum_veto,
                   COALESCE((SELECT MAX(sa.hoh_wins) FROM season_appearances sa
                             WHERE sa.global_houseguest_id = g.id), 0) AS max_hoh,
                   COALESCE((SELECT MAX(sa.veto_wins) FROM season_appearances sa
                             WHERE sa.global_houseguest_id = g.id), 0) AS max_veto,
                   COALESCE((SELECT SUM(sa.days_inside) FROM season_appearances sa
                             WHERE sa.global_houseguest_id = g.id), 0) AS sum_days,
                   COALESCE((SELECT COUNT(*) FROM season_appearances sa
                             WHERE sa.global_houseguest_id = g.id AND sa.was_winner = 1), 0) AS win_count
            FROM global_houseguests g;
            """
        ).fetchall()
        assert rows
        for row in rows:
            assert int(row["total_hoh_wins"]) == int(row["sum_hoh"])
            assert int(row["total_veto_wins"]) == int(row["sum_veto"])
            assert int(row["best_season_hoh_wins"]) == int(row["max_hoh"])
            assert int(row["best_season_veto_wins"]) == int(row["max_veto"])
            assert int(row["total_days_inside"]) == int(row["sum_days"])
            assert int(row["total_wins"]) == int(row["win_count"])

        champion_count = sum(int(row["total_wins"]) for row in rows)
        assert champion_count == 1
    finally:
        connection.close()


def test_roster_api_exposes_metric_fields(tmp_path: Path, monkeypatch) -> None:
    """The roster list endpoint should surface the new metric columns."""
    from fastapi.testclient import TestClient

    from backend.app import config as app_config
    from backend.app.main import app

    db_path = tmp_path / "metrics_api.db"
    _complete_small_season(db_path)

    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    app_config.get_settings.cache_clear()
    try:
        client = TestClient(app)
        response = client.get("/api/roster", params={"page_size": 500})
        assert response.status_code == 200, "Leaderboards page requests page_size=500; cap must allow it"
        payload = response.json()
        assert payload["items"], "roster should not be empty after a completed season"
        sample = payload["items"][0]
        for field in (
            "total_hoh_wins",
            "total_veto_wins",
            "best_season_hoh_wins",
            "best_season_veto_wins",
            "total_days_inside",
            "total_wins",
        ):
            assert field in sample, f"missing {field} in roster payload"
    finally:
        app_config.get_settings.cache_clear()
