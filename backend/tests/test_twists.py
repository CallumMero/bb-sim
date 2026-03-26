"""Tests for Section 30 twist implementations and integration."""

from __future__ import annotations

import json
from pathlib import Path
import random

from backend.app.database import get_connection, transaction
from backend.app.engine.season_manager import create_season, run_next_week
from backend.app.engine.twists.pandoras_box import PandorasBoxTwist
from backend.app.engine.twists.secret_power import SecretPowerTwist
from backend.app.models.attributes import AttributeName
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.week import Week, WeekStatus


def test_double_eviction_week_evicts_two_houseguests(tmp_path: Path) -> None:
    """A scheduled double eviction week should remove exactly two active players."""
    db_path = tmp_path / "double_eviction.db"
    season = create_season(
        {
            "name": "Double Eviction Test",
            "houseguest_count": 10,
            "twist_schedule": [{"type": "double_eviction", "week": 1, "params": {}}],
        },
        db_path=db_path,
        rng=random.Random(1001),
    )
    run_next_week(season, db_path=db_path, rng=random.Random(1002))

    connection = get_connection(db_path=db_path)
    try:
        evicted_count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM houseguests
            WHERE season_id = ? AND status != 'active';
            """,
            (season.id,),
        ).fetchone()["c"]
    finally:
        connection.close()
    assert int(evicted_count) == 2


def test_battle_back_reenters_and_applies_trust_penalty(tmp_path: Path) -> None:
    """Battle Back should produce a re-entry event with trust degradation metadata."""
    db_path = tmp_path / "battle_back.db"
    season = create_season(
        {
            "name": "Battle Back Test",
            "houseguest_count": 10,
            "twist_schedule": [{"type": "battle_back", "week": 2, "params": {}}],
        },
        db_path=db_path,
        rng=random.Random(1101),
    )
    run_next_week(season, db_path=db_path, rng=random.Random(1102))
    run_next_week(season, db_path=db_path, rng=random.Random(1103))

    connection = get_connection(db_path=db_path)
    try:
        row = connection.execute(
            """
            SELECT data_json
            FROM events
            WHERE season_id = ?
              AND event_type = 'twist'
              AND description LIKE 'Battle Back winner%'
            ORDER BY id DESC
            LIMIT 1;
            """,
            (season.id,),
        ).fetchone()
    finally:
        connection.close()

    assert row is not None
    data = json.loads(row["data_json"])
    assert data["winner_id"] is not None
    assert isinstance(data["trust_drop_by_id"], dict)
    assert len(data["trust_drop_by_id"]) > 0


def test_secret_power_discovery_probability_increases_each_check(tmp_path: Path) -> None:
    """Secret power discovery probability should increase as weeks_hidden grows."""
    db_path = tmp_path / "secret_power.db"
    season = create_season(
        {"name": "Secret Power Test", "houseguest_count": 8},
        db_path=db_path,
        rng=random.Random(1201),
    )
    created_week = run_next_week(season, db_path=db_path, rng=random.Random(1202))
    active_holder = next(houseguest.id for houseguest in season.houseguests if houseguest.status.value == "active")

    twist = SecretPowerTwist()

    class StaticRng:
        """RNG that always avoids discovery outcomes for deterministic testing."""

        @staticmethod
        def random() -> float:
            return 0.99

    with transaction(db_path=db_path) as connection:
        twist.activate(
            season,
            created_week,
            connection=connection,
            rng=random.Random(1203),
            params={"holder_id": active_holder},
        )
        probabilities: list[float] = []
        for _ in range(3):
            result = twist.resolve(
                season,
                created_week,
                relationships=RelationshipNetwork(relationships=[]),
                connection=connection,
                rng=StaticRng(),
            )
            probabilities.append(float(result["discovery_probability"]))

    assert probabilities[0] < probabilities[1] < probabilities[2]


def test_pandoras_box_open_probability_tracks_risk_tolerance(tmp_path: Path) -> None:
    """Higher risk tolerance HoH should produce higher Pandora's Box open probability."""
    db_path = tmp_path / "pandoras.db"
    season = create_season(
        {"name": "Pandora Test", "houseguest_count": 8},
        db_path=db_path,
        rng=random.Random(1301),
    )
    created_week = run_next_week(season, db_path=db_path, rng=random.Random(1302))

    active_houseguests = [houseguest for houseguest in season.houseguests if houseguest.status.value == "active"]
    high_risk = active_houseguests[0]
    low_risk = active_houseguests[1]
    high_risk.attributes.get(AttributeName.RISK_TOLERANCE).current_value = 95.0
    low_risk.attributes.get(AttributeName.RISK_TOLERANCE).current_value = 10.0

    pandoras_week = Week(
        id=created_week.id,
        season_id=created_week.season_id,
        week_number=created_week.week_number,
        hoh_id=high_risk.id,
        status=WeekStatus.COMPLETE,
    )
    twist = PandorasBoxTwist()
    with transaction(db_path=db_path) as connection:
        high_result = twist.resolve(
            season,
            pandoras_week,
            relationships=RelationshipNetwork(relationships=[]),
            connection=connection,
            rng=random.Random(1303),
        )
        pandoras_week.hoh_id = low_risk.id
        low_result = twist.resolve(
            season,
            pandoras_week,
            relationships=RelationshipNetwork(relationships=[]),
            connection=connection,
            rng=random.Random(1304),
        )

    assert float(high_result["open_probability"]) > float(low_result["open_probability"])
