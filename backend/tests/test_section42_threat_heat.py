"""Section 42 tests for threat-heat accumulation, decay, and integrations."""

from __future__ import annotations

from pathlib import Path
import random

import pytest

from backend.app.database import get_connection
from backend.app.engine.season_manager import create_season, run_next_week
from backend.app.engine.threat_heat import (
    alliance_formation_heat_multiplier,
    nomination_heat_multiplier,
    update_threat_heat_for_week,
    voting_heat_multiplier,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest, HouseguestStatus


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Build a neutral 18-attribute baseline set."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        attributes[stat_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=stat_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int, *, threat_heat: float = 0.0) -> Houseguest:
    """Build one active houseguest fixture with configurable heat."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=f"HG{houseguest_id}",
        age=28,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
        status=HouseguestStatus.ACTIVE,
        threat_heat=threat_heat,
        attributes=_build_attribute_set(houseguest_id),
    )


def test_weekly_heat_updates_accumulate_and_reset_streaks() -> None:
    """Wins and visibility should add heat while quiet non-winners decay and reset streaks."""
    houseguests = [_build_houseguest(index) for index in (1, 2, 3, 4)]

    week_1 = update_threat_heat_for_week(
        houseguests,
        week_number=1,
        hoh_id=1,
        veto_winner_id=2,
        nominee_ids=[3, 4],
    )
    assert week_1[1] == 6.0
    assert week_1[2] == 5.0
    assert week_1[3] == 4.0
    assert week_1[4] == 4.0
    assert houseguests[0].winning_streak == 1
    assert houseguests[1].winning_streak == 1

    week_2 = update_threat_heat_for_week(
        houseguests,
        week_number=2,
        hoh_id=1,
        veto_winner_id=2,
        nominee_ids=[3, 4],
    )
    assert week_2[1] == pytest.approx(15.6)
    assert week_2[2] == 13.0
    assert houseguests[0].winning_streak == 2
    assert houseguests[1].winning_streak == 2

    week_3 = update_threat_heat_for_week(
        houseguests,
        week_number=3,
        hoh_id=3,
        veto_winner_id=3,
        nominee_ids=[2, 4],
    )
    assert week_3[1] == pytest.approx(10.6)  # quiet week decay after streak momentum
    assert houseguests[0].winning_streak == 2
    assert houseguests[1].winning_streak == 2


def test_heat_bounds_are_enforced() -> None:
    """Threat heat must remain within [0, 100] even under large positive pressure."""
    houseguests = [_build_houseguest(1, threat_heat=99.0), _build_houseguest(2), _build_houseguest(3), _build_houseguest(4)]
    updated = update_threat_heat_for_week(
        houseguests,
        week_number=1,
        hoh_id=1,
        veto_winner_id=1,
        nominee_ids=[2, 3],
        replacement_nominee_id=4,
        veto_used=True,
    )
    assert 0.0 <= updated[1] <= 100.0
    assert updated[1] == 100.0


def test_threat_multipliers_move_in_expected_direction() -> None:
    """Higher heat should increase nomination/vote pressure and reduce alliance formation odds."""
    low_heat_nom = nomination_heat_multiplier(10.0, hoh_game_awareness=80.0)
    high_heat_nom = nomination_heat_multiplier(90.0, hoh_game_awareness=80.0)
    assert high_heat_nom > low_heat_nom

    low_heat_vote = voting_heat_multiplier(10.0, voter_game_awareness=75.0, voter_perceptiveness=70.0)
    high_heat_vote = voting_heat_multiplier(90.0, voter_game_awareness=75.0, voter_perceptiveness=70.0)
    assert high_heat_vote > low_heat_vote

    low_heat_alliance = alliance_formation_heat_multiplier([10.0, 20.0, 30.0])
    high_heat_alliance = alliance_formation_heat_multiplier([80.0, 85.0, 90.0])
    assert high_heat_alliance < low_heat_alliance


def test_weekly_heat_update_is_deterministic_for_same_inputs() -> None:
    """Same inputs should always produce the same deterministic heat output map."""
    first_pool = [_build_houseguest(index) for index in (1, 2, 3, 4)]
    second_pool = [houseguest.model_copy(deep=True) for houseguest in first_pool]

    first = update_threat_heat_for_week(
        first_pool,
        week_number=7,
        hoh_id=2,
        veto_winner_id=4,
        nominee_ids=[1, 3],
    )
    second = update_threat_heat_for_week(
        second_pool,
        week_number=7,
        hoh_id=2,
        veto_winner_id=4,
        nominee_ids=[1, 3],
    )
    assert first == second


def test_weekly_loop_persists_threat_heat_columns(tmp_path: Path) -> None:
    """Running one week should persist bounded threat heat and streak values in DB."""
    db_path = tmp_path / "section42_threat_heat.db"
    season = create_season({"name": "Section 42 Heat", "houseguest_count": 8}, db_path=db_path, rng=random.Random(901))
    run_next_week(season, db_path=db_path, rng=random.Random(902))

    connection = get_connection(db_path=db_path)
    try:
        rows = connection.execute(
            """
            SELECT threat_heat, winning_streak, streak_last_win_week
            FROM houseguests
            WHERE season_id = ?
            ORDER BY id ASC;
            """,
            (season.id,),
        ).fetchall()
    finally:
        connection.close()

    assert len(rows) == 8
    assert any(float(row["threat_heat"]) > 0.0 for row in rows)
    assert any(int(row["winning_streak"]) >= 1 for row in rows)
    assert all(0.0 <= float(row["threat_heat"]) <= 100.0 for row in rows)
