"""Tests for Section 16 weekly loop orchestrator."""

from __future__ import annotations

from pathlib import Path
import random

from backend.app.database import get_connection, transaction
from backend.app.engine.relationships import initialize_relationships
from backend.app.engine.similarity import initialize_similarity_bonuses
from backend.app.engine.weekly_loop import run_week
from backend.app.generation.generator import generate_cast
from backend.app.models.houseguest import HouseguestStatus
from backend.app.models.season import Season, SeasonStatus
from backend.db.migrations import init_database
from backend.db.queries import insert_season


def _setup_weekly_loop_state(tmp_path: Path, houseguest_count: int = 8) -> tuple[Path, Season, object]:
    """Build a season, cast, relationships, and similarity rows for weekly-loop tests."""
    db_path = tmp_path / "weekly_loop.db"
    init_database(str(db_path))
    season_id: int
    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Weekly Loop",
            status=SeasonStatus.ACTIVE.value,
            houseguest_count=houseguest_count,
            config_json="{}",
            current_week=0,
        )

    cast = generate_cast(
        season_id=season_id,
        count=houseguest_count,
        rng=random.Random(101),
        db_path=db_path,
    )
    with transaction(db_path=db_path) as connection:
        relationships = initialize_relationships(
            cast,
            rng=random.Random(202),
            connection=connection,
            season_id=season_id,
        )
        initialize_similarity_bonuses(cast, connection=connection)

    season = Season(
        id=season_id,
        name="Weekly Loop",
        status=SeasonStatus.ACTIVE,
        houseguest_count=houseguest_count,
        current_week=0,
        config={},
        houseguests=cast,
    )
    return db_path, season, relationships


def test_run_week_populates_core_fields_and_persists_votes_competitions(tmp_path: Path) -> None:
    """run_week should complete and persist core week structures."""
    db_path, season, relationships = _setup_weekly_loop_state(tmp_path, houseguest_count=8)
    with transaction(db_path=db_path) as connection:
        week = run_week(
            season=season,
            week_number=1,
            relationships=relationships,
            connection=connection,
            rng=random.Random(303),
            similarity_bonuses={},
        )

        assert week.hoh_id is not None
        assert week.nominee_1_id is not None
        assert week.nominee_2_id is not None
        assert week.veto_winner_id is not None
        assert week.evicted_id is not None
        assert week.status.value == "complete"

        week_row = connection.execute(
            "SELECT * FROM weeks WHERE id = ?;",
            (week.id,),
        ).fetchone()
        assert week_row is not None
        assert week_row["hoh_id"] is not None
        assert week_row["nominee_1_id"] is not None
        assert week_row["nominee_2_id"] is not None
        assert week_row["veto_winner_id"] is not None
        assert week_row["evicted_id"] is not None

        competition_rows = connection.execute(
            "SELECT probability_distribution_json FROM competitions WHERE week_id = ? ORDER BY id ASC;",
            (week.id,),
        ).fetchall()
        assert len(competition_rows) >= 2
        vote_rows = connection.execute(
            "SELECT * FROM votes WHERE week_id = ? ORDER BY id ASC;",
            (week.id,),
        ).fetchall()
        assert len(vote_rows) > 0

        evicted_houseguest = next(houseguest for houseguest in season.houseguests if houseguest.id == week.evicted_id)
        assert evicted_houseguest.status in {HouseguestStatus.EVICTED, HouseguestStatus.JURY}

        relationship_change_count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM events
            WHERE week_id = ?
              AND event_type = 'relationship_change';
            """,
            (week.id,),
        ).fetchone()["c"]
        assert relationship_change_count > 0


def test_running_three_weeks_produces_three_completed_weeks_and_unique_evictees(tmp_path: Path) -> None:
    """Three sequential run_week calls should create three weeks and three evictees."""
    db_path, season, relationships = _setup_weekly_loop_state(tmp_path, houseguest_count=10)
    evicted_ids: list[int] = []
    with transaction(db_path=db_path) as connection:
        for week_number in (1, 2, 3):
            week = run_week(
                season=season,
                week_number=week_number,
                relationships=relationships,
                connection=connection,
                rng=random.Random(400 + week_number),
                similarity_bonuses={},
            )
            season.current_week = week_number
            evicted_ids.append(week.evicted_id)

        completed_week_count = connection.execute(
            "SELECT COUNT(*) AS c FROM weeks WHERE season_id = ? AND status = 'complete';",
            (season.id,),
        ).fetchone()["c"]
        assert completed_week_count == 3
        assert len(set(evicted_ids)) == 3
